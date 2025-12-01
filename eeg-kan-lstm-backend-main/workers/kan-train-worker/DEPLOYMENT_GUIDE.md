# Math Calculator Background Service - Deployment Guide

This guide provides step-by-step instructions to build, test, and deploy a simple Docker-based background service to Google Cloud Run.

## 🚀 Service Overview

This is a simple background math calculator that:
- Takes two numbers and an operation (add, subtract, multiply, divide)
- Runs the calculation in the background with a 1-minute delay
- Provides real-time progress updates
- Returns the result when completed

**API Endpoints:**
- `POST /calculate` - Start math calculation
- `GET /status/<job_id>` - Get job status and progress
- `POST /stop/<job_id>` - Stop running job
- `GET /health` - Health check

## 📁 Project Structure

```
functions/kan-train-background/
├── Dockerfile              # Docker configuration
├── main.py                 # Flask application
├── requirements.txt        # Python dependencies
├── DEPLOYMENT_GUIDE.md     # This file
└── README.md              # Service documentation
```

## 🛠️ Prerequisites

1. **Google Cloud SDK installed:**
   ```bash
   # Install gcloud CLI
   curl https://sdk.cloud.google.com | bash
   exec -l $SHELL
   gcloud init
   ```

2. **Docker installed:**
   ```bash
   # On Ubuntu/Debian
   sudo apt-get update
   sudo apt-get install docker.io
   
   # On macOS with Homebrew
   brew install docker
   
   # On Windows - download Docker Desktop
   ```

3. **Google Cloud Project setup:**
   ```bash
   # Set your project ID (replace with your actual project ID)
   export PROJECT_ID="your-project-id"
   
   # Set default project
   gcloud config set project $PROJECT_ID
   
   # Enable required APIs
   gcloud services enable run.googleapis.com
   gcloud services enable cloudbuild.googleapis.com
   gcloud services enable containerregistry.googleapis.com
   ```

## 📋 Step-by-Step Deployment

### Step 1: Navigate to Project Directory

```bash
cd functions/kan-train-background
```

### Step 2: Test Locally (Optional)

```bash
# Install Python dependencies
pip install -r requirements.txt

# Run locally
python main.py

# Test in another terminal
curl http://localhost:8080/health
```

### Step 3: Build and Push Docker Image

#### Option A: Using Cloud Build (Recommended - Easiest)

```bash
# Set your project ID
export PROJECT_ID="your-project-id"

# Build and push in one command
gcloud builds submit --tag gcr.io/$PROJECT_ID/math-calculator .
```

#### Option B: Local Build + Push

```bash
# Set your project ID
export PROJECT_ID="your-project-id"

# Configure Docker to use gcloud credentials
gcloud auth configure-docker

# Build image locally
docker build -t math-calculator .

# Tag for Google Container Registry
docker tag math-calculator gcr.io/$PROJECT_ID/math-calculator

# Push to Container Registry
docker push gcr.io/$PROJECT_ID/math-calculator
```

#### Option C: Using Artifact Registry (Modern Approach)

```bash
# Set variables
export PROJECT_ID="your-project-id"
export REGION="us-central1"
export REPOSITORY="math-services"

# Create Artifact Registry repository (one-time setup)
gcloud artifacts repositories create $REPOSITORY \
    --repository-format=docker \
    --location=$REGION \
    --description="Math calculator services"

# Configure Docker for Artifact Registry
gcloud auth configure-docker $REGION-docker.pkg.dev

# Build and tag
docker build -t $REGION-docker.pkg.dev/$PROJECT_ID/$REPOSITORY/math-calculator .

# Push to Artifact Registry
docker push $REGION-docker.pkg.dev/$PROJECT_ID/$REPOSITORY/math-calculator
```

### Step 4: Deploy to Cloud Run

#### Using Container Registry Image:

```bash
export PROJECT_ID="your-project-id"
export REGION="us-central1"

gcloud run deploy math-calculator \
  --image gcr.io/$PROJECT_ID/math-calculator \
  --platform managed \
  --region $REGION \
  --allow-unauthenticated \
  --memory 512Mi \
  --cpu 1 \
  --timeout 300 \
  --max-instances 5 \
  --concurrency 1
```

#### Using Artifact Registry Image:

```bash
export PROJECT_ID="your-project-id"
export REGION="us-central1"
export REPOSITORY="math-services"

gcloud run deploy math-calculator \
  --image $REGION-docker.pkg.dev/$PROJECT_ID/$REPOSITORY/math-calculator \
  --platform managed \
  --region $REGION \
  --allow-unauthenticated \
  --memory 512Mi \
  --cpu 1 \
  --timeout 300 \
  --max-instances 5 \
  --concurrency 1
```

### Step 5: Get Service URL

```bash
gcloud run services describe math-calculator \
  --platform managed \
  --region $REGION \
  --format 'value(status.url)'
```

## 🧪 Testing the Deployed Service

Once deployed, you'll get a URL like: `https://math-calculator-xxx-uc.a.run.app`

### Test Health Check

```bash
export SERVICE_URL="https://math-calculator-xxx-uc.a.run.app"

curl $SERVICE_URL/health
```

### Start a Calculation

```bash
# Addition example
curl -X POST $SERVICE_URL/calculate \
  -H "Content-Type: application/json" \
  -d '{
    "num1": 15,
    "num2": 25,
    "operation": "add"
  }'
```

**Response:**
```json
{
  "job_id": "math_1700000000",
  "status": "started",
  "message": "Math calculation started: 15.0 add 25.0",
  "estimated_duration": "60 seconds"
}
```

### Check Job Status

```bash
# Replace with your actual job_id
export JOB_ID="math_1700000000"

curl $SERVICE_URL/status/$JOB_ID
```

**Progress Response:**
```json
{
  "job_id": "math_1700000000",
  "status": "running",
  "progress": 50.0
}
```

**Completed Response:**
```json
{
  "job_id": "math_1700000000",
  "status": "completed",
  "progress": 100.0,
  "result": {
    "num1": 15.0,
    "num2": 25.0,
    "operation": "add",
    "result": 40.0,
    "calculation": "15.0 add 25.0 = 40.0"
  }
}
```

### Stop a Job (Optional)

```bash
curl -X POST $SERVICE_URL/stop/$JOB_ID
```

## 🔧 Configuration Options

### Cloud Run Settings Explained

- `--memory 512Mi` - Allocates 512MB RAM (sufficient for simple calculations)
- `--cpu 1` - Allocates 1 CPU core
- `--timeout 300` - 5-minute timeout (longer than our 1-minute calculation)
- `--max-instances 5` - Maximum 5 concurrent instances
- `--concurrency 1` - 1 request per instance (since we run background jobs)
- `--allow-unauthenticated` - Allows public access (remove for private services)

### Supported Operations

- `add` - Addition
- `subtract` - Subtraction  
- `multiply` - Multiplication
- `divide` - Division

## 📊 Monitoring and Logs

### View Logs

```bash
# View recent logs
gcloud run services logs read math-calculator --limit=50

# Follow logs in real-time
gcloud run services logs tail math-calculator
```

### Monitor Service

```bash
# Check service status
gcloud run services describe math-calculator \
  --platform managed \
  --region $REGION
```

## 🔍 Troubleshooting

### Common Issues and Solutions

1. **Permission Denied:**
   ```bash
   gcloud auth login
   gcloud config set project $PROJECT_ID
   ```

2. **Image Not Found:**
   ```bash
   # Verify image exists
   gcloud container images list --repository=gcr.io/$PROJECT_ID
   ```

3. **Service Won't Start:**
   ```bash
   # Check logs for errors
   gcloud run services logs read math-calculator --limit=10
   ```

4. **Build Fails:**
   ```bash
   # Test Docker build locally
   docker build -t test-math .
   docker run -p 8080:8080 test-math
   ```

### Debug Commands

```bash
# List all Cloud Run services
gcloud run services list

# Get detailed service information
gcloud run services describe math-calculator --region=$REGION

# List recent deployments
gcloud run revisions list --service=math-calculator --region=$REGION
```

## 🧹 Cleanup (Optional)

### Delete Cloud Run Service

```bash
gcloud run services delete math-calculator --region=$REGION
```

### Delete Container Images

```bash
# Delete from Container Registry
gcloud container images delete gcr.io/$PROJECT_ID/math-calculator

# Delete from Artifact Registry
gcloud artifacts docker images delete $REGION-docker.pkg.dev/$PROJECT_ID/$REPOSITORY/math-calculator
```

## 📝 Quick Reference Commands

```bash
# Complete deployment in one go
export PROJECT_ID="your-project-id"
export REGION="us-central1"

# Build and deploy
gcloud builds submit --tag gcr.io/$PROJECT_ID/math-calculator .
gcloud run deploy math-calculator \
  --image gcr.io/$PROJECT_ID/math-calculator \
  --platform managed \
  --region $REGION \
  --allow-unauthenticated \
  --memory 512Mi \
  --cpu 1 \
  --timeout 300

# Get service URL
gcloud run services describe math-calculator \
  --region $REGION \
  --format 'value(status.url)'
```

## 📈 Next Steps

Once this simple service works, you can:

1. **Add Authentication:**
   ```bash
   # Deploy with authentication required
   gcloud run deploy math-calculator \
     --image gcr.io/$PROJECT_ID/math-calculator \
     --no-allow-unauthenticated
   ```

2. **Add Custom Domain:**
   ```bash
   gcloud run domain-mappings create \
     --service math-calculator \
     --domain your-domain.com
   ```

3. **Scale Configuration:**
   ```bash
   gcloud run services update math-calculator \
     --max-instances 10 \
     --min-instances 1
   ```

4. **Environment Variables:**
   ```bash
   gcloud run services update math-calculator \
     --set-env-vars "ENV=production,DEBUG=false"
   ```

## 🎯 Success Checklist

- [ ] Google Cloud SDK installed and configured
- [ ] Docker installed and working
- [ ] Project ID set correctly
- [ ] APIs enabled (Cloud Run, Cloud Build, Container Registry)
- [ ] Image built and pushed successfully
- [ ] Service deployed to Cloud Run
- [ ] Health check endpoint working
- [ ] Math calculation working with 1-minute delay
- [ ] Job status tracking working
- [ ] Service accessible via public URL

**🎉 Congratulations! Your background service is now running on Google Cloud Run!**