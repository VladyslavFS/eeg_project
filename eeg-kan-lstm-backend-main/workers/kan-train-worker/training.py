"""
KAN Model Training Logic
Adapted for Cloud Run background jobs with job-specific Firebase tracking.
"""
import os
from pathlib import Path
from typing import Dict, Tuple, Any
import time
import threading
import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F
import yaml
from kan import KAN
from sklearn.metrics import f1_score, accuracy_score, precision_score, roc_auc_score
from sklearn.preprocessing import label_binarize
from sklearn.model_selection import train_test_split
from google.cloud import storage
import psutil
import tempfile
from firebase_admin import db
from datetime import datetime

from shared.data.data_loader import load_csv_with_targets
from shared.data.preprocessing import preprocess_data


class KANProgressTracker:
    """
    Custom progress tracker for KAN training that mimics Keras callback functionality.
    Updates Firebase Realtime Database with job-specific training progress.
    """

    def __init__(self, job_id: str, total_epochs: int):
        """
        Initialize the progress tracker.

        Args:
            job_id: Unique identifier for this training job
            total_epochs: Total number of epochs for training
        """
        self.job_id = job_id
        self.total_epochs = total_epochs
        self.ref = db.reference(f'kan-train/{job_id}')
        self.cpu_usage_samples = []
        self.current_epoch = 0

    def on_train_begin(self):
        """Called at the beginning of training."""
        self.ref.update({
            'status': 'training',
            'epoch': 0,
            'total_epochs': self.total_epochs,
            'progress_percent': 0,
            'cpu_usage_percent': 0.0
        })
        print(f"[Job {self.job_id}] Training started - {self.total_epochs} epochs")

    def update_progress(self, epoch: int, loss: float, train_acc: float = None, test_acc: float = None):
        """
        Update progress during training.

        Args:
            epoch: Current epoch number (1-indexed)
            loss: Current loss value
            train_acc: Training accuracy (optional)
            test_acc: Test accuracy (optional)
        """
        self.current_epoch = epoch
        progress_percent = int((epoch / self.total_epochs) * 100)

        # Get current CPU usage
        cpu_percent = psutil.cpu_percent(interval=0.1)
        self.cpu_usage_samples.append(cpu_percent)

        # Prepare data to save
        update_data = {
            'epoch': epoch,
            'total_epochs': self.total_epochs,
            'progress_percent': progress_percent,
            'loss': float(loss),
            'cpu_usage_percent': float(cpu_percent),
            'status': 'training'
        }

        if train_acc is not None:
            update_data['train_accuracy'] = float(train_acc)
        if test_acc is not None:
            update_data['test_accuracy'] = float(test_acc)

        # Update Firebase Realtime Database
        self.ref.update(update_data)

        acc_str = f"Train Acc: {train_acc:.4f}" if train_acc is not None else ""
        test_str = f"Test Acc: {test_acc:.4f}" if test_acc is not None else ""
        print(f"[Job {self.job_id}] Epoch {epoch}/{self.total_epochs} ({progress_percent}%) - "
              f"Loss: {loss:.4f}, {acc_str}, {test_str}, CPU: {cpu_percent:.1f}%")

    def on_train_end(self):
        """Called at the end of training."""
        # Calculate average CPU usage
        avg_cpu = sum(self.cpu_usage_samples) / len(self.cpu_usage_samples) if self.cpu_usage_samples else 0.0

        # Note: Don't set status to 'completed' here - let main function handle it
        self.ref.update({
            'progress_percent': 100,
            'avg_cpu_usage_percent': float(avg_cpu)
        })
        print(f"[Job {self.job_id}] Training complete - Avg CPU: {avg_cpu:.1f}%")

        return float(avg_cpu)


class CPUMonitor:
    """Monitor CPU and memory usage during training."""
    
    def __init__(self):
        self.process = psutil.Process()
        self.monitoring = False
        self.cpu_samples = []
        self.memory_samples = []
        self.thread = None
        
    def start_monitoring(self, interval: float = 1.0):
        """Start monitoring CPU and memory usage."""
        if self.monitoring:
            return
            
        self.monitoring = True
        self.cpu_samples = []
        self.memory_samples = []
        
        def monitor():
            while self.monitoring:
                try:
                    # CPU percentage for this process
                    cpu_percent = self.process.cpu_percent()
                    # Memory usage in MB
                    memory_mb = self.process.memory_info().rss / 1024 / 1024
                    
                    self.cpu_samples.append(cpu_percent)
                    self.memory_samples.append(memory_mb)
                    
                    time.sleep(interval)
                except Exception as e:
                    print(f"CPU monitoring error: {e}")
                    break
        
        self.thread = threading.Thread(target=monitor, daemon=True)
        self.thread.start()
        print("Started CPU and memory monitoring")
    
    def stop_monitoring(self):
        """Stop monitoring and return statistics."""
        if not self.monitoring:
            return {}
            
        self.monitoring = False
        if self.thread:
            self.thread.join(timeout=2)
        
        if not self.cpu_samples or not self.memory_samples:
            return {}
        
        cpu_stats = {
            'cpu_avg_percent': float(np.mean(self.cpu_samples)),
            'cpu_max_percent': float(np.max(self.cpu_samples)),
            'cpu_min_percent': float(np.min(self.cpu_samples)),
            'cpu_std_percent': float(np.std(self.cpu_samples))
        }
        
        memory_stats = {
            'memory_avg_mb': float(np.mean(self.memory_samples)),
            'memory_max_mb': float(np.max(self.memory_samples)),
            'memory_min_mb': float(np.min(self.memory_samples)),
            'memory_std_mb': float(np.std(self.memory_samples))
        }
        
        print(f"CPU monitoring stopped. Avg CPU: {cpu_stats['cpu_avg_percent']:.1f}%, "
              f"Max CPU: {cpu_stats['cpu_max_percent']:.1f}%, "
              f"Avg Memory: {memory_stats['memory_avg_mb']:.1f}MB")
        
        return {**cpu_stats, **memory_stats}


def load_config_from_gcs(bucket_name: str, blob_name: str = 'config/kan_model_config.yaml',
                         local_path: str = '/tmp/kan_model_config.yaml') -> Dict[str, Any]:
    """Load KAN model configuration from Google Cloud Storage."""
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(blob_name)

    Path(local_path).parent.mkdir(parents=True, exist_ok=True)
    blob.download_to_filename(local_path)

    with open(local_path, 'r') as f:
        config = yaml.safe_load(f)

    return config


def load_config(config_path: str = None, use_gcs: bool = False, bucket_name: str = None) -> Dict[str, Any]:
    """
    Load KAN model configuration from local file or Google Cloud Storage.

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

        return load_config_from_gcs(bucket_name, 'config/kan_model_config.yaml')
    else:
        if config_path is None:
            # Default path relative to project root
            project_root = Path(__file__).parent.parent.parent
            config_path = project_root / "config" / "kan_model_config.yaml"
        else:
            config_path = Path(config_path)

        if not config_path.exists():
            raise FileNotFoundError(f"Config file not found at {config_path}")

        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)

        return config


def stratified_split_by_class(X: pd.DataFrame, y: np.ndarray, test_size: float = 0.25,
                              random_state: int = 42) -> Tuple[pd.DataFrame, pd.DataFrame, np.ndarray, np.ndarray]:
    """Split dataset into train and test sets with stratification by class."""
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_state, stratify=y
    )
    return X_train, X_test, y_train, y_test


def build_kan_model(config: Dict[str, Any], n_features: int, num_classes: int) -> KAN:
    """Build KAN model based on configuration."""
    # config['width'] now contains only hidden layers
    # Construct full architecture: [input] + hidden_layers + [output]
    width = [n_features] + config['width'] + [num_classes]
    
    model = KAN(
        width=width,
        grid=config['grid'],
        k=config['k'],
        seed=42
    )
    
    return model


def calculate_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_pred_proba: np.ndarray = None, num_classes: int = None) -> Dict[str, float]:
    """Calculate classification metrics including AUC ROC score."""
    accuracy = accuracy_score(y_true, y_pred)
    precision = precision_score(y_true, y_pred, average='weighted', zero_division=0)
    f1 = f1_score(y_true, y_pred, average='weighted', zero_division=0)

    metrics = {
        'accuracy': float(accuracy),
        'precision': float(precision),
        'f1_score': float(f1)
    }

    # Calculate AUC ROC score
    if y_pred_proba is not None and num_classes is not None:
        try:
            if num_classes == 2:
                # Binary classification
                auc_score = roc_auc_score(y_true, y_pred_proba[:, 1])
            else:
                # Multi-class classification - use one-vs-rest approach
                # Binarize the output labels for multi-class ROC AUC
                y_true_binarized = label_binarize(y_true, classes=list(range(num_classes)))
                auc_score = roc_auc_score(y_true_binarized, y_pred_proba, average='weighted', multi_class='ovr')
            
            metrics['auc_roc'] = float(auc_score)
        except Exception as e:
            print(f"Warning: Could not calculate AUC ROC score: {e}")
            metrics['auc_roc'] = 0.0
    else:
        metrics['auc_roc'] = 0.0

    return metrics


def save_model_to_gcs(model: KAN, bucket_name: str) -> str:
    """Save trained model weights to Google Cloud Storage."""
    if bucket_name is None:
        bucket_name = os.environ.get('BUCKET_NAME')
        if not bucket_name:
            raise ValueError("bucket_name must be provided or BUCKET_NAME environment variable must be set")

    model_filename = "kan_classifier"

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir) / model_filename
        model.saveckpt(str(temp_path))

        storage_client = storage.Client()
        bucket = storage_client.bucket(bucket_name)
        
        # Upload all files created by saveckpt
        for file_path in temp_path.parent.glob(f"{model_filename}*"):
            blob_path = f"weights/kan/{file_path.name}"
            blob = bucket.blob(blob_path)
            blob.upload_from_filename(str(file_path))

    gcs_uri = f"gs://{bucket_name}/weights/kan/{model_filename}"
    return gcs_uri


def train_kan_model(job_id: str, config_path: str = None, dataset_path: str = None, use_gcs: bool = False) -> Dict[str, Any]:
    """
    Main training function for KAN model with job-specific Firebase tracking.

    Args:
        job_id: Unique identifier for this training job
        config_path: Path to model config YAML file (for local mode)
        dataset_path: Path to dataset CSV file (for local mode)
        use_gcs: If True, load config and data from GCS; if False, use local filesystem

    Returns:
        Dictionary containing training results and metrics
    """
    try:
        bucket_name = os.environ.get('BUCKET_NAME')
        if not bucket_name:
            raise ValueError("BUCKET_NAME environment variable must be set")

        device = torch.device('cpu')
        
        print("=" * 80)
        print("KAN TRAINING - Multi-Class Classification")
        print("=" * 80)
        print(f"Job ID: {job_id}")
        print(f"Device: {device}")
        print(f"Using GCS: {use_gcs}")

        print("[1/6] Loading configuration...")
        config = load_config(config_path=config_path, use_gcs=use_gcs, bucket_name=bucket_name)
        print(f"Config loaded: {config}")

        print("[2/6] Loading dataset...")
        if use_gcs:
            df = load_csv_with_targets(use_gcs=True)
        else:
            if dataset_path is None:
                project_root = Path(__file__).parent.parent.parent
                dataset_path = project_root / "data.csv"
            df = load_csv_with_targets(file_path=str(dataset_path), use_gcs=False)

        print(f"Dataset shape: {df.shape}")
        print(f"Columns: {df.columns.tolist()}")
        
        # Validate that target column exists
        if 'target' not in df.columns:
            raise ValueError("Dataset must contain a 'target' column. All other columns will be used as input features.")
        
        print(f"Raw class distribution before preprocessing:")
        raw_class_counts = df['target'].value_counts().sort_index()
        print(f"{raw_class_counts}")
        
        print("[3/6] Preprocessing data (cleaning, balancing, normalizing)...")
        X, y, scaler = preprocess_data(df)
        print(f"Preprocessed shape: X={X.shape}, y={y.shape}")
        
        # Automatically determine network architecture from preprocessed data
        n_features = X.shape[1]  # Number of input features (all columns except 'target')
        unique_classes = np.unique(y)
        num_classes = len(unique_classes)
        
        print(f"Network architecture auto-detection:")
        print(f"  - Input features: {n_features} (all columns except 'target')")
        print(f"  - Output classes: {num_classes} (unique values in 'target' column)")
        print(f"  - Class labels: {unique_classes}")
        
        print("[4/6] Splitting dataset (stratified 75/25 by class)...")
        X_train, X_test, y_train, y_test = stratified_split_by_class(X, y, test_size=0.25, random_state=42)
        print(f"Train shape: X={X_train.shape}, y={y_train.shape}")
        print(f"Test shape: X={X_test.shape}, y={y_test.shape}")
        
        train_classes, train_counts = np.unique(y_train, return_counts=True)
        test_classes, test_counts = np.unique(y_test, return_counts=True)
        print(f"Train class distribution: {dict(zip(train_classes, train_counts))}")
        print(f"Test class distribution: {dict(zip(test_classes, test_counts))}")
        
        dataset = {
            'train_input': torch.from_numpy(X_train.values).float(),
            'train_label': torch.from_numpy(y_train).long(),
            'test_input': torch.from_numpy(X_test.values).float(),
            'test_label': torch.from_numpy(y_test).long()
        }
        
        print("[5/6] Building KAN model...")
        model = build_kan_model(config, n_features, num_classes)
        
        # Full architecture: input + hidden layers + output
        width = [n_features] + config['width'] + [num_classes]
        print(f"Full architecture: {width}")
        print(f"  - Input layer: {n_features} features")
        print(f"  - Hidden layers: {config['width']} (from config)")
        print(f"  - Output layer: {num_classes} classes")
        
        def loss_fn(y_pred, y_true):
            return F.cross_entropy(y_pred, y_true)
        
        def train_acc():
            with torch.no_grad():
                pred = torch.argmax(model(dataset['train_input']), dim=1)
                return torch.mean((pred == dataset['train_label']).float())
        
        def test_acc():
            with torch.no_grad():
                pred = torch.argmax(model(dataset['test_input']), dim=1)
                return torch.mean((pred == dataset['test_label']).float())
        
        print(f"[6/6] Training model...")
        print(f"Epochs: {config['epochs']}, Optimizer: {config['opt']}")
        print("-" * 80)
        
        # Initialize progress tracker
        progress_tracker = KANProgressTracker(job_id, config['epochs'])
        
        # Initialize CPU monitoring
        cpu_monitor = CPUMonitor()
        cpu_monitor.start_monitoring(interval=1.0)
        
        # Write initial training information to Firebase using progress tracker reference
        progress_tracker.ref.update({
            'status': 'training',
            'started_at': datetime.utcnow().isoformat(),
            'total_epochs': config['epochs'],
            'progress_percent': 0,
            'optimizer': config['opt'],
            'learning_rate': 0.001 if config['opt'] == 'Adam' else 1.0,
            'device': str(device),
            'architecture': width,
            'dataset_info': {
                'total_samples': len(df),
                'train_samples': len(X_train),
                'test_samples': len(X_test),
                'num_classes': int(num_classes),
                'n_features': n_features
            }
        })
        
        progress_tracker.on_train_begin()
        
        start_time = time.time()
        
        # Custom training loop with progress updates
        learning_rate = 0.001 if config['opt'] == 'Adam' else 1.0
        
        training_results = model.fit(
            dataset,
            opt=config['opt'],
            steps=config['epochs'],
            loss_fn=loss_fn,
            metrics=[train_acc, test_acc],
            lr=learning_rate
        )
        
        # Stop CPU monitoring after training
        cpu_stats = cpu_monitor.stop_monitoring()
        progress_tracker.on_train_end()
        avg_cpu_usage = progress_tracker.cpu_usage_samples
        avg_cpu = sum(avg_cpu_usage) / len(avg_cpu_usage) if avg_cpu_usage else 0.0
        
        training_time = time.time() - start_time
        
        print("-" * 80)
        print(f"Training completed in {training_time:.2f}s")
        
        print("Evaluating model...")
        with torch.no_grad():
            # Get prediction probabilities for AUC calculation
            y_pred_proba = torch.softmax(model(dataset['test_input']), dim=1).numpy()
            y_pred = torch.argmax(model(dataset['test_input']), dim=1).numpy()
        
        y_true = dataset['test_label'].numpy()
        metrics = calculate_metrics(y_true, y_pred, y_pred_proba, num_classes)
        
        print("\n" + "=" * 80)
        print("FINAL RESULTS")
        print("=" * 80)
        print(f"Accuracy:  {metrics['accuracy']:.4f}")
        print(f"Precision: {metrics['precision']:.4f}")
        print(f"F1 Score:  {metrics['f1_score']:.4f}")
        print(f"AUC ROC:   {metrics['auc_roc']:.4f}")
        print(f"Time:      {training_time:.2f}s")
        print("=" * 80)
        
        print("Saving model weights...")
        model_path = save_model_to_gcs(model, bucket_name)
        print(f"Model saved to: {model_path}")
        
        # Update Firebase with final results including CPU metrics
        firebase_update = {
            'status': 'completed',
            'completed_at': datetime.utcnow().isoformat(),
            'progress_percent': 100,
            'training_time_seconds': float(training_time),
            'training_time_minutes': float(training_time / 60),
            'final_metrics': {
                'accuracy': float(metrics['accuracy']),
                'precision': float(metrics['precision']),
                'f1_score': float(metrics['f1_score']),
                'auc_roc': float(metrics['auc_roc'])
            },
            'model_path': model_path,
            'avg_cpu_usage_percent': float(avg_cpu)
        }
        
        # Add CPU and memory metrics if available
        if cpu_stats:
            firebase_update['resource_usage'] = {
                'cpu_average_percent': cpu_stats.get('cpu_avg_percent', 0),
                'cpu_maximum_percent': cpu_stats.get('cpu_max_percent', 0),
                'cpu_minimum_percent': cpu_stats.get('cpu_min_percent', 0),
                'cpu_std_deviation_percent': cpu_stats.get('cpu_std_percent', 0),
                'memory_average_mb': cpu_stats.get('memory_avg_mb', 0),
                'memory_maximum_mb': cpu_stats.get('memory_max_mb', 0),
                'memory_minimum_mb': cpu_stats.get('memory_min_mb', 0),
                'memory_std_deviation_mb': cpu_stats.get('memory_std_mb', 0)
            }
            print(f"CPU usage during training: avg {cpu_stats.get('cpu_avg_percent', 0):.1f}%, max {cpu_stats.get('cpu_max_percent', 0):.1f}%")
            print(f"Memory usage during training: avg {cpu_stats.get('memory_avg_mb', 0):.1f}MB, max {cpu_stats.get('memory_max_mb', 0):.1f}MB")
        
        progress_tracker.ref.update(firebase_update)
        print("Updated Firebase with final training results and resource usage")
        
        results = {
            'status': 'success',
            'metrics': metrics,
            'config': config,
            'dataset_info': {
                'total_samples': len(df),
                'preprocessed_samples': len(X),
                'train_samples': len(X_train),
                'test_samples': len(X_test),
                'num_classes': int(num_classes),
                'class_distribution': {int(k): int(v) for k, v in zip(*np.unique(y, return_counts=True))},
                'n_features': n_features,
                'architecture': width
            },
            'training_time_seconds': float(training_time),
            'training_time_minutes': float(training_time / 60),
            'model_path': model_path
        }
        
        # Add CPU and memory statistics to results if available
        if cpu_stats:
            results['resource_usage'] = cpu_stats
        
        return results
        
    except Exception as e:
        import traceback
        error_trace = traceback.format_exc()
        print(f"Error during training: {str(e)}")
        print(f"Traceback:\n{error_trace}")

        # Update Firebase to indicate failure
        try:
            ref = db.reference(f'kan-train/{job_id}')
            ref.update({
                'status': 'failed',
                'error': str(e),
                'failed_at': datetime.utcnow().isoformat(),
                'traceback': error_trace[:1000]  # Limit traceback length
            })
            print("Updated Firebase: Training failed")
        except Exception as firebase_error:
            print(f"Failed to update Firebase with error status: {firebase_error}")

        return {
            'status': 'error',
            'message': f"Training failed: {str(e)}",
            'traceback': error_trace
        }