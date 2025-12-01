"""
LSTM Model Training Logic
Adapted for Cloud Run background jobs with job-specific Firebase tracking.
"""
import os
from pathlib import Path
from typing import Dict, Tuple, Any
import time
import psutil

import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import accuracy_score, precision_score, f1_score, classification_report, roc_auc_score
from sklearn.model_selection import train_test_split
from keras.layers import LSTM, Dense, Dropout
from keras.models import Sequential
from keras.utils import to_categorical
from keras.callbacks import Callback
from firebase_admin import db

# Import custom modules
from shared.data.data_loader import load_csv_with_targets
from shared.data.preprocessing import preprocess_data


def load_config_from_gcs(bucket_name: str, blob_name: str = 'config/lstm_model_config.yaml',
                         local_path: str = '/tmp/lstm_model_config.yaml') -> Dict[str, Any]:
    """
    Load LSTM model configuration from Google Cloud Storage.

    Args:
        bucket_name: Name of the GCS bucket
        blob_name: Path to config file in bucket
        local_path: Temporary local path to download the file

    Returns:
        Dictionary containing model configuration
    """
    from google.cloud import storage

    # Download from GCS to temporary file
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(blob_name)

    # Create parent directory if needed
    Path(local_path).parent.mkdir(parents=True, exist_ok=True)

    blob.download_to_filename(local_path)

    # Load the YAML
    with open(local_path, 'r') as f:
        config = yaml.safe_load(f)

    return config


def load_config(config_path: str = None, use_gcs: bool = False, bucket_name: str = None) -> Dict[str, Any]:
    """
    Load LSTM model configuration from local file or Google Cloud Storage.

    Args:
        config_path: Path to config YAML file (used when use_gcs=False)
        use_gcs: If True, load from GCS; if False, load from local filesystem
        bucket_name: GCS bucket name (required if use_gcs=True)

    Returns:
        Dictionary containing model configuration
    """
    if use_gcs:
        if bucket_name is None:
            bucket_name = os.environ.get('BUCKET_NAME')
            if not bucket_name:
                raise ValueError("bucket_name must be provided or BUCKET_NAME environment variable must be set")

        return load_config_from_gcs(bucket_name, 'config/lstm_model_config.yaml')
    else:
        if config_path is None:
            # Default path relative to project root
            project_root = Path(__file__).parent.parent.parent
            config_path = project_root / "config" / "lstm_model_config.yaml"
        else:
            config_path = Path(config_path)

        if not config_path.exists():
            raise FileNotFoundError(f"Config file not found at {config_path}")

        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        return config


class JobProgressCallback(Callback):
    """
    Custom Keras callback that saves training progress to Firebase Realtime Database.
    Updates job-specific path with current epoch information and tracks CPU usage.
    """

    def __init__(self, job_id: str, total_epochs: int):
        """
        Initialize the callback.

        Args:
            job_id: Unique identifier for this training job
            total_epochs: Total number of epochs for training
        """
        super().__init__()
        self.job_id = job_id
        self.total_epochs = total_epochs
        self.ref = db.reference(f'lstm-train/{job_id}')
        self.cpu_usage_samples = []

    def on_train_begin(self, logs=None):
        """Called at the beginning of training."""
        self.ref.update({
            'status': 'training',
            'epoch': 0,
            'total_epochs': self.total_epochs,
            'progress_percent': 0,
            'cpu_usage_percent': 0.0
        })
        print(f"[Job {self.job_id}] Training started - {self.total_epochs} epochs")

    def on_epoch_end(self, epoch, logs=None):
        """
        Called at the end of each epoch.

        Args:
            epoch: Current epoch number (0-indexed)
            logs: Dictionary of metrics from this epoch
        """
        logs = logs or {}
        current_epoch = epoch + 1  # Convert to 1-indexed
        progress_percent = int((current_epoch / self.total_epochs) * 100)

        # Get current CPU usage
        cpu_percent = psutil.cpu_percent(interval=0.1)
        self.cpu_usage_samples.append(cpu_percent)

        # Prepare data to save
        update_data = {
            'epoch': current_epoch,
            'total_epochs': self.total_epochs,
            'progress_percent': progress_percent,
            'loss': float(logs.get('loss', 0)),
            'accuracy': float(logs.get('accuracy', 0)),
            'val_loss': float(logs.get('val_loss', 0)),
            'val_accuracy': float(logs.get('val_accuracy', 0)),
            'cpu_usage_percent': float(cpu_percent),
            'status': 'training'
        }

        # Update Firebase Realtime Database
        self.ref.update(update_data)

        print(f"[Job {self.job_id}] Epoch {current_epoch}/{self.total_epochs} ({progress_percent}%) - "
              f"Loss: {update_data['loss']:.4f}, Acc: {update_data['accuracy']:.4f}, CPU: {cpu_percent:.1f}%")

    def on_train_end(self, logs=None):
        """Called at the end of training."""
        # Calculate average CPU usage
        avg_cpu = sum(self.cpu_usage_samples) / len(self.cpu_usage_samples) if self.cpu_usage_samples else 0.0

        # Note: Don't set status to 'completed' here - let main function handle it
        self.ref.update({
            'progress_percent': 100,
            'avg_cpu_usage_percent': float(avg_cpu)
        })
        print(f"[Job {self.job_id}] Training complete - Avg CPU: {avg_cpu:.1f}%")


def reshape_for_lstm(X: pd.DataFrame) -> np.ndarray:
    """
    Reshape data for LSTM input.
    Each row becomes a single-timestep sequence.

    Args:
        X: Preprocessed features DataFrame of shape (n_samples, n_features)

    Returns:
        X_reshaped: 3D array of shape (n_samples, 1, n_features)
                   where each sample has 1 timestep
    """
    # Convert to numpy array
    X_array = X.values

    # Reshape from (n_samples, n_features) to (n_samples, 1, n_features)
    # Each sample is a single timestep
    X_reshaped = X_array.reshape(X_array.shape[0], 1, X_array.shape[1])

    return X_reshaped.astype(np.float32)


def stratified_split_by_class(X: np.ndarray, y: np.ndarray, test_size: float = 0.2,
                              random_state: int = 42) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Split dataset into train and test sets with stratification by class.
    Ensures the specified ratio is maintained for each class (80/20).

    Args:
        X: Input features (3D sequences)
        y: Target labels
        test_size: Proportion of test set (default 0.2 for 80/20 split)
        random_state: Random seed for reproducibility

    Returns:
        Tuple of (X_train, X_test, y_train, y_test)
    """
    X_train, X_test, y_train, y_test = train_test_split(
        X, y,
        test_size=test_size,
        stratify=y,
        random_state=random_state
    )

    return X_train, X_test, y_train, y_test


def build_lstm_model(config: Dict[str, Any], input_shape: Tuple[int, int], num_classes: int) -> Sequential:
    """
    Build LSTM model based on configuration.

    Args:
        config: Model configuration dictionary
        input_shape: Shape of input data (sequence_length, n_features)
        num_classes: Number of output classes

    Returns:
        Compiled Keras Sequential model
    """
    model = Sequential()

    # Add LSTM layers from config
    for i, layer_config in enumerate(config['layers']):
        units = layer_config['units']
        activation = layer_config['activation']

        # First layer needs input_shape, others need return_sequences=True except the last LSTM
        if i == 0:
            # First LSTM layer
            return_sequences = len(config['layers']) > 1
            model.add(LSTM(units, activation=activation, return_sequences=return_sequences,
                           input_shape=input_shape))
        elif i < len(config['layers']) - 1:
            # Middle LSTM layers
            model.add(LSTM(units, activation=activation, return_sequences=True))
        else:
            # Last LSTM layer
            model.add(LSTM(units, activation=activation, return_sequences=False))

        # Add dropout after each LSTM layer
        model.add(Dropout(config['dropout']))

    # Output layer with softmax for multi-class classification
    model.add(Dense(num_classes, activation='softmax'))

    # Compile model
    model.compile(
        optimizer='adam',
        loss='categorical_crossentropy',
        metrics=['accuracy']
    )

    return model


def calculate_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_pred_probs: np.ndarray,
                      num_classes: int) -> Dict[str, float]:
    """
    Calculate classification metrics including ROC AUC.

    Args:
        y_true: True labels
        y_pred: Predicted labels
        y_pred_probs: Predicted probabilities (for ROC AUC)
        num_classes: Number of classes

    Returns:
        Dictionary containing accuracy, precision, F1 score, and ROC AUC
    """
    # Calculate metrics
    accuracy = accuracy_score(y_true, y_pred)

    # For multi-class, use weighted average
    average_method = 'weighted' if num_classes > 2 else 'binary'
    precision = precision_score(y_true, y_pred, average=average_method, zero_division=0)
    f1 = f1_score(y_true, y_pred, average=average_method, zero_division=0)

    # Calculate ROC AUC score
    try:
        if num_classes == 2:
            # Binary classification - use probability of positive class
            roc_auc = roc_auc_score(y_true, y_pred_probs[:, 1])
        else:
            # Multi-class classification - use one-vs-rest with weighted average
            # Convert y_true to one-hot encoding for ROC AUC
            from keras.utils import to_categorical
            y_true_onehot = to_categorical(y_true, num_classes=num_classes)
            roc_auc = roc_auc_score(y_true_onehot, y_pred_probs,
                                   multi_class='ovr', average='weighted')
    except Exception as e:
        print(f"Warning: Could not calculate ROC AUC: {e}")
        roc_auc = 0.0

    metrics = {
        'accuracy': float(accuracy),
        'precision': float(precision),
        'f1_score': float(f1),
        'roc_auc': float(roc_auc)
    }

    return metrics


def save_model_weights(model: Sequential, save_dir: str = None, use_gcs: bool = False,
                       bucket_name: str = None) -> str:
    """
    Save trained model weights to file (local or Google Cloud Storage).

    Args:
        model: Trained Keras model
        save_dir: Directory to save model (defaults to weights/lstm)
        use_gcs: If True, save to Google Cloud Storage
        bucket_name: GCS bucket name (required if use_gcs=True)

    Returns:
        Path to saved model file (local path or GCS URI)
    """
    import tempfile

    model_filename = "lstm.keras"

    if use_gcs:
        # Save to Google Cloud Storage
        try:
            from google.cloud import storage

            if bucket_name is None:
                bucket_name = os.environ.get('BUCKET_NAME')
                if not bucket_name:
                    raise ValueError("bucket_name must be provided or BUCKET_NAME environment variable must be set")

            # Save model to temporary file first
            with tempfile.NamedTemporaryFile(suffix='.keras', delete=False) as tmp_file:
                temp_path = tmp_file.name
                model.save(temp_path)

            # Upload to GCS
            storage_client = storage.Client()
            bucket = storage_client.bucket(bucket_name)
            blob_path = f"weights/lstm/{model_filename}"
            blob = bucket.blob(blob_path)
            blob.upload_from_filename(temp_path)

            # Clean up temp file
            os.unlink(temp_path)

            gcs_uri = f"gs://{bucket_name}/{blob_path}"
            return gcs_uri

        except ImportError:
            raise ImportError("google-cloud-storage not installed. Install with: pip install google-cloud-storage")
    else:
        # Save locally
        if save_dir is None:
            project_root = Path(__file__).parent.parent.parent
            save_dir = project_root / "weights" / "lstm"
        else:
            save_dir = Path(save_dir)

        # Create directory if it doesn't exist
        save_dir.mkdir(parents=True, exist_ok=True)

        model_path = save_dir / model_filename

        # Save model weights
        model.save(str(model_path))

        return str(model_path)


def train_lstm_model(job_id: str, config_path: str = None, dataset_path: str = None,
                     use_gcs: bool = False) -> Dict[str, Any]:
    """
    Main training function for LSTM model with job-specific Firebase tracking.

    Args:
        job_id: Unique identifier for this training job
        config_path: Path to model config YAML file (for local mode)
        dataset_path: Path to dataset CSV file (for local mode)
        use_gcs: If True, load config and data from GCS; if False, use local filesystem

    Returns:
        Dictionary containing training results and metrics
    """
    try:
        print("=" * 80)
        print(f"LSTM MODEL TRAINING - Job ID: {job_id}")
        print("=" * 80)

        # Auto-detect cloud environment
        if not use_gcs:
            use_gcs = os.environ.get('USE_GCS_STORAGE', '').lower() == 'true'

        print(f"Using GCS: {use_gcs}")

        # Step 1: Load configuration
        print("\n[1/6] Loading configuration...")
        config = load_config(config_path=config_path, use_gcs=use_gcs)
        print(f"Config loaded: {config}")

        # Step 2: Load dataset using data_loader module
        print("\n[2/6] Loading dataset...")
        if use_gcs:
            # Load from GCS
            df = load_csv_with_targets(use_gcs=True)
        else:
            # Load from local filesystem
            if dataset_path is None:
                project_root = Path(__file__).parent.parent.parent
                dataset_path = project_root / "data.csv"
            df = load_csv_with_targets(file_path=str(dataset_path), use_gcs=False)

        print(f"Dataset shape: {df.shape}")
        print(f"Columns: {df.columns.tolist()}")

        # Check class distribution
        class_counts = df['target'].value_counts()
        print(f"Class distribution: {class_counts.to_dict()}")
        num_classes = len(class_counts)

        # Step 3: Preprocess data using preprocessing module
        print("\n[3/6] Preprocessing data (cleaning, balancing, normalizing)...")
        X_preprocessed, y_preprocessed, scaler = preprocess_data(df)
        print(f"Preprocessed shape: X={X_preprocessed.shape}, y={y_preprocessed.shape}")

        # Step 4: Stratified split (80/20 by class)
        print("\n[4/6] Splitting dataset (stratified 80/20 by class)...")
        X_train, X_test, y_train, y_test = stratified_split_by_class(
            X_preprocessed.values, y_preprocessed, test_size=0.2, random_state=42
        )
        print(f"Train shape: X={X_train.shape}, y={y_train.shape}")
        print(f"Test shape: X={X_test.shape}, y={y_test.shape}")

        # Verify stratification
        train_classes, train_counts = np.unique(y_train, return_counts=True)
        test_classes, test_counts = np.unique(y_test, return_counts=True)
        print(f"Train class distribution: {dict(zip(train_classes, train_counts))}")
        print(f"Test class distribution: {dict(zip(test_classes, test_counts))}")

        # Step 5: Reshape for LSTM (add timestep dimension)
        print("\n[5/6] Reshaping data for LSTM (each row = 1 timestep)...")
        # Convert back to DataFrame for reshape function
        X_train_df = pd.DataFrame(X_train)
        X_test_df = pd.DataFrame(X_test)

        X_train_lstm = reshape_for_lstm(X_train_df)
        X_test_lstm = reshape_for_lstm(X_test_df)
        print(f"Reshaped - Train: {X_train_lstm.shape}, Test: {X_test_lstm.shape}")
        print(f"Input shape: (timesteps=1, features={X_train_lstm.shape[2]})")

        # Convert labels to categorical
        print("\nConverting labels to categorical...")
        y_train_cat = to_categorical(y_train, num_classes=num_classes)
        y_test_cat = to_categorical(y_test, num_classes=num_classes)
        print(f"Label shape: train={y_train_cat.shape}, test={y_test_cat.shape}")

        # Step 6: Build LSTM model
        print("\nBuilding LSTM model...")
        input_shape = (X_train_lstm.shape[1], X_train_lstm.shape[2])  # (1, n_features)
        model = build_lstm_model(config, input_shape, num_classes)

        print("\nModel summary:")
        model.summary()

        # Step 7: Train model
        print(f"\n[6/6] Training model...")
        print(f"Epochs: {config['epochs']}, Batch size: {config['batch_size']}")
        print("-" * 80)

        # Create Firebase callback with job_id for progress tracking
        progress_callback = JobProgressCallback(job_id=job_id, total_epochs=config['epochs'])

        # Record training start time
        training_start_time = time.time()

        history = model.fit(
            X_train_lstm, y_train_cat,
            validation_data=(X_test_lstm, y_test_cat),
            epochs=config['epochs'],
            batch_size=config['batch_size'],
            verbose=1,
            callbacks=[progress_callback]
        )

        # Record training end time and calculate duration
        training_end_time = time.time()
        training_time_seconds = training_end_time - training_start_time

        print("-" * 80)
        print("\nTraining complete!")
        print(f"Training time: {training_time_seconds:.2f} seconds ({training_time_seconds/60:.2f} minutes)")

        # Evaluate model
        print("\nEvaluating model...")
        y_pred_probs = model.predict(X_test_lstm)
        y_pred = np.argmax(y_pred_probs, axis=1)

        # Calculate metrics including ROC AUC
        metrics = calculate_metrics(y_test, y_pred, y_pred_probs, num_classes)

        print("\n" + "=" * 80)
        print("FINAL RESULTS")
        print("=" * 80)
        print(f"Accuracy:  {metrics['accuracy']:.4f}")
        print(f"Precision: {metrics['precision']:.4f}")
        print(f"F1 Score:  {metrics['f1_score']:.4f}")
        print(f"ROC AUC:   {metrics['roc_auc']:.4f}")
        print("=" * 80)

        # Get detailed classification report
        report = classification_report(y_test, y_pred)
        print("\nClassification Report:")
        print(report)

        # Save model weights
        print("\nSaving model weights...")
        if use_gcs:
            print("Cloud environment detected - saving to Google Cloud Storage...")
        else:
            print("Local environment - saving to local filesystem...")
        model_path = save_model_weights(model, use_gcs=use_gcs)
        print(f"Model saved to: {model_path}")

        # Prepare results
        results = {
            'status': 'success',
            'metrics': metrics,
            'config': config,
            'model_path': model_path,
            'training_time_seconds': float(training_time_seconds),
            'training_time_minutes': float(training_time_seconds / 60),
            'dataset_info': {
                'total_samples': len(df),
                'preprocessed_samples': len(X_preprocessed),
                'train_samples': len(X_train_lstm),
                'test_samples': len(X_test_lstm),
                'num_classes': int(num_classes),
                'class_distribution': {int(k): int(v) for k, v in class_counts.items()},
                'input_shape': list(input_shape),
                'timesteps': 1,
                'n_features': X_train_lstm.shape[2]
            },
            'training_history': {
                'train_loss': [float(x) for x in history.history['loss']],
                'train_accuracy': [float(x) for x in history.history['accuracy']],
                'val_loss': [float(x) for x in history.history['val_loss']],
                'val_accuracy': [float(x) for x in history.history['val_accuracy']]
            },
            'classification_report': report
        }

        # Save final results to Firebase Realtime Database
        print(f"\n[Job {job_id}] Saving final results to Firebase...")
        try:
            from datetime import datetime
            ref = db.reference(f'lstm-train/{job_id}')

            # Get average CPU usage from callback
            avg_cpu = progress_callback.cpu_usage_samples
            avg_cpu_usage = sum(avg_cpu) / len(avg_cpu) if avg_cpu else 0.0

            ref.update({
                'status': 'completed',
                'completed_at': datetime.utcnow().isoformat(),
                'progress_percent': 100,
                'final_metrics': {
                    'accuracy': metrics['accuracy'],
                    'precision': metrics['precision'],
                    'f1_score': metrics['f1_score'],
                    'roc_auc': metrics['roc_auc']
                },
                'model_path': model_path,
                'training_time_seconds': float(training_time_seconds),
                'training_time_minutes': float(training_time_seconds / 60),
                'avg_cpu_usage_percent': float(avg_cpu_usage),
                'dataset_info': results['dataset_info'],
                'config': config
            })
            print(f"[Job {job_id}] Final results saved to Firebase successfully")
        except Exception as firebase_error:
            print(f"[Job {job_id}] Warning: Failed to save final results to Firebase: {firebase_error}")
            # Don't fail the training if Firebase update fails

        return results

    except Exception as e:
        import traceback
        error_trace = traceback.format_exc()
        print(f"\nError during training: {str(e)}")
        print(f"Traceback:\n{error_trace}")

        # Update Firebase to indicate failure
        try:
            ref = db.reference(f'lstm-train/{job_id}')
            ref.update({
                'status': 'failed',
                'error': str(e)
            })
            print(f"[Job {job_id}] Updated Firebase: Training failed")
        except Exception as firebase_error:
            print(f"Failed to update Firebase with error status: {firebase_error}")

        return {
            'status': 'error',
            'message': f"Training failed: {str(e)}",
            'traceback': error_trace
        }
