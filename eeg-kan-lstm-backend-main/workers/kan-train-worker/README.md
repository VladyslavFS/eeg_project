# KAN Training Background Worker

A standalone Python script for training KAN (Kolmogorov-Arnold Networks) models in background/batch job environments.

## Overview

This worker is designed for training KAN models as background jobs or batch processes. It:

- Loads configuration and data from Google Cloud Storage
- Trains KAN models using PyTorch backend
- Saves trained models to Google Cloud Storage  
- Returns structured training results as JSON
- Optimized for cloud batch job environments

## Project Structure

```
workers/kan-train-worker/
├── Dockerfile              # Docker configuration
├── main.py                 # KAN training script
├── requirements.txt        # Python dependencies
├── shared/                 # Shared utilities
│   ├── __init__.py
│   └── data/
│       ├── __init__.py
│       ├── data_loader.py  # Data loading utilities
│       └── preprocessing.py # Data preprocessing utilities
├── DEPLOYMENT_GUIDE.md     # Deployment instructions
└── README.md              # This file
```

## Functionality

The worker performs the following operations:

1. **Load Configuration** - Fetches KAN model config from `gs://bucket/config/kan_model_config.yaml`
2. **Load Dataset** - Loads EEG dataset from Google Cloud Storage
3. **Data Preprocessing** - Cleans, balances, and normalizes data using StandardScaler
4. **Train/Test Split** - 75/25 stratified split by class  
5. **Model Training** - Trains KAN model using PyTorch backend
6. **Model Evaluation** - Calculates accuracy, precision, and F1 score
7. **Model Storage** - Saves trained model to `gs://bucket/scripts/kan/kan_classifier`
8. **Results Output** - Returns comprehensive training metrics and metadata

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `BUCKET_NAME` | Yes | Google Cloud Storage bucket name |

## Dependencies

### Core ML Stack
- **PyTorch** - Deep learning framework backend
- **PyKAN** - Kolmogorov-Arnold Networks implementation 
- **scikit-learn** - Preprocessing, metrics, train/test splitting
- **numpy/pandas** - Data manipulation and numerical computation

### Cloud Integration  
- **google-cloud-storage** - GCS operations for data and model storage
- **PyYAML** - Configuration file parsing

## Usage

### Local Development

1. **Install dependencies:**
```bash
pip install -r requirements.txt
```

2. **Set environment:**
```bash
export BUCKET_NAME="your-gcs-bucket"
```

3. **Run training:**
```bash
python main.py
```

### Docker Usage

1. **Build image:**
```bash
docker build -t kan-train-worker .
```

2. **Run container:**
```bash
docker run -e BUCKET_NAME=your-gcs-bucket kan-train-worker
```

## Model Configuration

The worker loads model configuration from `config/kan_model_config.yaml`:

```yaml
# KAN Model Architecture
width: [input_features, 64, 32, num_classes]  # Layer widths
grid: 5                                       # Grid size for KAN layers
k: 3                                         # Spline order

# Training Parameters  
epochs: 20                                   # Training epochs
opt: "Adam"                                  # Optimizer (Adam/LBFGS)
```

## Output Format

The worker outputs comprehensive training results:

```json
{
  "status": "success",
  "metrics": {
    "accuracy": 0.95,
    "precision": 0.94,
    "f1_score": 0.93
  },
  "config": {
    "width": [14, 64, 32, 5],
    "grid": 5,
    "k": 3,
    "epochs": 20,
    "opt": "Adam"
  },
  "dataset_info": {
    "total_samples": 11500,
    "preprocessed_samples": 10000,
    "train_samples": 7500,
    "test_samples": 2500,
    "num_classes": 5,
    "class_distribution": {"0": 2000, "1": 2000, "2": 2000, "3": 2000, "4": 2000},
    "n_features": 14,
    "architecture": [14, 64, 32, 5]
  },
  "training_time": 245.7,
  "model_path": "gs://bucket/scripts/kan/kan_classifier"
}
```

## Cloud Deployment

### Google Cloud Run Jobs (Recommended)

#### 1. Build and Push Image:
```bash
# Set your project ID
export PROJECT_ID="your-actual-project-id"
export REGION="europe-west1"

# Navigate to worker directory
cd workers/kan-train-worker

# Build and push to Container Registry
gcloud builds submit --tag gcr.io/$PROJECT_ID/kan-train-worker .
```

#### 2. Deploy Cloud Run Job:
```bash
gcloud run jobs deploy kan-train-job ^
    --image gcr.io/%PROJECT_ID%/kan-train-worker ^
    --region europe-west1 ^
    --memory 4Gi ^
    --cpu 2 ^
    --task-timeout 7200s ^
    --max-retries 0 ^
    --set-env-vars BUCKET_NAME=eeg-config-data
```

#### 3. Execute the Job:
```bash
gcloud run jobs execute kan-train-job --region europe-west1
```

**Note**: The worker will save the trained model to `gs://eeg-config-data/weights/kan/kan_classifier`

### Google Cloud Batch Jobs

```bash
# Create batch job
gcloud batch jobs submit kan-training-job \
  --location=europe-west1 \
  --config=job-config.yaml
```

### Kubernetes Jobs

```yaml
apiVersion: batch/v1
kind: Job
metadata:
  name: kan-training-job
spec:
  template:
    spec:
      containers:
      - name: kan-train-worker
        image: kan-train-worker:latest
        env:
        - name: BUCKET_NAME
          value: "your-gcs-bucket"
        resources:
          requests:
            memory: "4Gi"
            cpu: "2"
      restartPolicy: Never
```

## Resource Requirements

### Minimum Requirements
- **Memory:** 2GB (for small datasets)
- **CPU:** 1 core
- **Storage:** 1GB temporary space

### Recommended Requirements  
- **Memory:** 4GB+ (for large datasets)
- **CPU:** 2+ cores (for faster training)
- **Storage:** 2GB+ temporary space
- **GPU:** Optional (PyTorch CUDA support)

## Data Pipeline

1. **Raw Data** → EEG sensor readings in CSV format
2. **Preprocessing** → Cleaning, balancing, StandardScaler normalization  
3. **Train/Test Split** → 75/25 stratified by class labels
4. **Model Training** → KAN architecture with configurable width/grid/k parameters
5. **Evaluation** → Accuracy, precision, F1 score on test set
6. **Model Storage** → Saved PyTorch checkpoint to GCS

## Error Handling

The worker returns structured error information:

```json
{
  "status": "error", 
  "message": "Training failed: CUDA out of memory",
  "traceback": "Traceback (most recent call last):\n  ..."
}
```

## Security Considerations

1. **Service Account** - Ensure proper GCS permissions for data access
2. **Environment Variables** - Use secure methods for bucket name configuration
3. **Resource Limits** - Set appropriate memory/CPU limits to prevent resource exhaustion
4. **Network Security** - Use private networks for sensitive data processing

## Monitoring and Debugging

### Logging
- All training progress logged to stdout/stderr
- Structured JSON output for easy parsing
- Error tracebacks included in failure cases

### Metrics Tracking
- Training time measurement
- Model performance metrics
- Dataset statistics
- Memory and resource usage

## Troubleshooting

### Common Issues

1. **CUDA Out of Memory**
   ```bash
   # Reduce batch size or use CPU
   export CUDA_VISIBLE_DEVICES=""
   ```

2. **GCS Permission Denied**
   ```bash
   # Check service account permissions
   gcloud auth application-default login
   ```

3. **Module Import Errors**
   ```bash
   # Ensure all dependencies installed
   pip install -r requirements.txt
   ```

### Debug Mode

```bash
# Enable verbose logging
python main.py 2>&1 | tee training.log
```

## Performance Optimization

- **PyTorch Optimizations** - Automatic mixed precision training
- **Data Loading** - Efficient tensor operations
- **Memory Management** - Optimized for large dataset processing
- **Model Checkpointing** - Efficient model serialization

## License

This project uses the same license as the parent project.