# LSTM Training Worker - Cloud Run Job

Background job for training LSTM models. Runs as a containerized script that executes training and exits.

## 🚀 Quick Deploy

**Easiest method** (recommended):
```bash
cd workers/lstm-training-worker
./deploy-job.bat
```

This builds the container and deploys it as a Cloud Run Job.

## 📁 Project Structure

```
lstm-training-worker/
├── main.py                 # Job entry point script
├── training.py             # LSTM training logic
├── Dockerfile              # Container configuration
├── requirements.txt        # Python dependencies
├── .env                    # Local environment variables (not in git)
├── .env.yaml              # Cloud Run Job environment variables
├── .env.example           # Template for .env
├── deploy-job.bat         # Windows deployment script
└── shared/
    └── data/
        ├── data_loader.py        # Load data from GCS
        └── preprocessing.py      # Data preprocessing

```

## 🔧 Local Development

### 1. Setup Environment

```bash
# Copy environment template
cp .env.example .env

# Edit .env with your values
nano .env
```

Required variables in `.env`:
```bash
BUCKET_NAME=eeg-config-data
FIREBASE_DATABASE_URL=https://eegkanlstm-default-rtdb.europe-west1.firebasedatabase.app/
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
USE_GCS_STORAGE=true
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Run Locally

```bash
# Set job ID as environment variable and run
export JOB_ID=test-local-123
python main.py
```

The script will:
1. Use the provided job ID
2. Execute training
3. Save results to Firebase and GCS
4. Exit with code 0 (success) or 1 (failure)

## 🐳 Docker Local Testing

### Build and Run

```bash
# Build image
docker build -t lstm-training-worker .

# Run with environment variables including job ID
docker run \
  -v /path/to/service-account.json:/app/credentials/service-account.json:ro \
  -e GOOGLE_APPLICATION_CREDENTIALS=/app/credentials/service-account.json \
  -e JOB_ID=test-docker-123 \
  --env-file .env \
  lstm-training-worker
```

## ☁️ Deployment to Cloud Run Jobs

### Deploy with Windows Script (Recommended) ⭐

```bash
./deploy-job.bat
```

### Manual Deployment

```bash
# Set your project
export PROJECT_ID=your-project-id
gcloud config set project ${PROJECT_ID}

# Build and submit to Cloud Build
gcloud builds submit --tag gcr.io/${PROJECT_ID}/lstm-training-worker

# Create or update Cloud Run Job
gcloud run jobs create lstm-training-job \
    --image gcr.io/${PROJECT_ID}/lstm-training-worker \
    --region us-central1 \
    --memory 8Gi \
    --cpu 4 \
    --max-retries 2 \
    --task-timeout 3600s \
    --set-env-vars BUCKET_NAME=eeg-config-data,FIREBASE_DATABASE_URL=https://eegkanlstm-default-rtdb.europe-west1.firebasedatabase.app/,USE_GCS_STORAGE=true

# Or update existing job
gcloud run jobs update lstm-training-job \
    --image gcr.io/${PROJECT_ID}/lstm-training-worker \
    --region us-central1
```

### Execute Job Manually

```bash
# Execute job with job ID as environment variable
gcloud run jobs execute lstm-training-job \
    --region us-central1 \
    --set-env-vars JOB_ID=test-manual-123
```

## 🔐 Authentication

### Local Development
Set `GOOGLE_APPLICATION_CREDENTIALS` in `.env`:
```bash
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
```

### Cloud Run (Production)
Uses **Application Default Credentials** automatically. No service account file needed!

Ensure Cloud Run service account has these roles:
- `roles/firebase.admin` - Firebase access
- `roles/storage.objectAdmin` - GCS access

```bash
# Grant permissions
PROJECT_ID=$(gcloud config get-value project)
SERVICE_ACCOUNT="${PROJECT_ID}@appspot.gserviceaccount.com"

gcloud projects add-iam-policy-binding ${PROJECT_ID} \
    --member="serviceAccount:${SERVICE_ACCOUNT}" \
    --role="roles/firebase.admin"

gcloud projects add-iam-policy-binding ${PROJECT_ID} \
    --member="serviceAccount:${SERVICE_ACCOUNT}" \
    --role="roles/storage.objectAdmin"
```

## 📊 How It Works

1. **Cloud Function** generates job ID and executes this Cloud Run Job
2. **Job container starts** with `JOB_ID` environment variable and runs `main.py` script
3. **Script** executes training:
   - Receives job ID from environment variable
   - Updates Firebase status to "running"
   - Loads dataset from GCS
   - Trains LSTM model
   - Updates Firebase with progress after each epoch
   - Saves model weights to GCS
   - Updates Firebase with final metrics
4. **Script exits** with code 0 (success) or 1 (failure)
5. **Container is destroyed** by Cloud Run
6. **Client** monitors Firebase for real-time progress using the job ID

## 🔥 Firebase Structure

Each training job creates this structure:
```
/lstm-train/{job_id}/
  ├── status: "pending" → "running" → "completed"
  ├── created_at: timestamp
  ├── started_at: timestamp
  ├── epoch: 15
  ├── total_epochs: 30
  ├── progress_percent: 50
  ├── loss: 0.234
  ├── accuracy: 0.95
  ├── final_metrics/
  │   ├── accuracy: 0.934
  │   ├── precision: 0.928
  │   └── f1_score: 0.931
  └── model_path: "gs://bucket/weights/lstm/lstm.keras"
```

## 📝 Environment Variables

### `.env` (Local Development)
Used for local testing only. Never commit to git.

### `.env.yaml` (Cloud Run)
Used for Cloud Run deployment. Safe to commit (no secrets).

Format:
```yaml
BUCKET_NAME: eeg-config-data
FIREBASE_DATABASE_URL: https://your-project.firebaseio.com
USE_GCS_STORAGE: 'true'
```

## 🛠️ Monitoring

### View Logs
```bash
# List recent executions
gcloud run jobs executions list --job lstm-training-job --region us-central1

# View logs for specific execution
gcloud logging read "resource.type=cloud_run_job AND resource.labels.job_name=lstm-training-job" \
    --limit 100 \
    --format json

# Stream logs in real-time (during execution)
gcloud logging read "resource.type=cloud_run_job AND resource.labels.job_name=lstm-training-job" \
    --limit 50 \
    --format "table(timestamp,jsonPayload.message)"
```

### Check Job Status
```bash
# Describe job
gcloud run jobs describe lstm-training-job --region us-central1

# List executions
gcloud run jobs executions list --job lstm-training-job --region us-central1

# Describe specific execution
gcloud run jobs executions describe EXECUTION_NAME --region us-central1
```

## 🔧 Troubleshooting

### Issue: Firebase connection failed
**Solution**: Check `FIREBASE_DATABASE_URL` in `.env.yaml` and ensure service account has `firebase.admin` role

### Issue: Cannot access GCS bucket
**Solution**: Verify `BUCKET_NAME` and ensure service account has `storage.objectAdmin` role

### Issue: Training timeout
**Solution**: Increase `--timeout` (max 3600s for Cloud Run)

### Issue: Out of memory
**Solution**: Increase `--memory` (e.g., `--memory 16Gi`)

## 📚 Additional Resources

- [Cloud Run Documentation](https://cloud.google.com/run/docs)
- [Firebase Admin SDK](https://firebase.google.com/docs/admin/setup)
- [Background Jobs Implementation Guide](../../BACKGROUND_JOB_IMPLEMENTATION_GUIDE.txt)
