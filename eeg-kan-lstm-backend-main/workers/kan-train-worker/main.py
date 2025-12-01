"""
Cloud Run Job for KAN Training
This script runs as a background job that executes training and exits.
Accepts job ID via JOB_ID environment variable.
"""
import os
import sys
from pathlib import Path
import firebase_admin
from firebase_admin import db
from datetime import datetime
import traceback
import logging

# Load environment variables from .env file (for local development)
# In Cloud Run, environment variables are set via gcloud and will override .env
from dotenv import load_dotenv

# Load .env file if it exists (local development)
env_path = Path(__file__).parent / '.env'
if env_path.exists():
    load_dotenv(env_path)
    logging.info(f"Loaded environment variables from {env_path}")

# Import training logic
from training import train_kan_model

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def initialize_firebase():
    """Initialize Firebase Admin SDK"""
    try:
        firebase_admin.get_app()
        logger.info("Firebase already initialized")
        return
    except ValueError:
        pass

    database_url = os.environ.get('FIREBASE_DATABASE_URL')
    if not database_url:
        raise ValueError("FIREBASE_DATABASE_URL environment variable must be set")

    firebase_admin.initialize_app(options={
        'databaseURL': database_url
    })

    logger.info(f"Firebase initialized with database URL: {database_url}")


def main():
    """
    Main entry point for KAN training job.

    Required environment variables:
        JOB_ID: Unique job identifier (passed from Cloud Function)
        FIREBASE_DATABASE_URL: Firebase Realtime Database URL
        BUCKET_NAME: Google Cloud Storage bucket name
        USE_GCS_STORAGE: Set to 'true' to use GCS (optional, defaults to true)

    The training process will:
    1. Load dataset from GCS
    2. Train KAN model
    3. Save progress to Firebase Realtime Database in real-time
    4. Save final metrics to Firebase
    5. Save model weights to GCS
    """
    job_id = None

    try:
        # Get job ID from environment variable
        job_id = os.environ.get('JOB_ID')

        if not job_id:
            raise ValueError("JOB_ID environment variable is required")

        logger.info("=" * 80)
        logger.info(f"KAN Training Job Starting")
        logger.info(f"Job ID: {job_id}")
        logger.info("=" * 80)

        # Initialize Firebase
        initialize_firebase()

        # Update status to 'running' in Firebase
        ref = db.reference(f'kan-train/{job_id}')
        ref.update({
            'status': 'running',
            'started_at': datetime.utcnow().isoformat()
        })

        # Execute training (always use GCS in Cloud Run Jobs)
        logger.info(f"Starting training for job: {job_id}")
        results = train_kan_model(job_id=job_id, use_gcs=True)

        # Check if training was successful
        if results['status'] == 'success':
            # Training function already saved final results to Firebase
            logger.info("=" * 80)
            logger.info(f"Training completed successfully!")
            logger.info(f"Job ID: {job_id}")
            logger.info(f"Accuracy: {results['metrics']['accuracy']:.4f}")
            logger.info(f"Precision: {results['metrics']['precision']:.4f}")
            logger.info(f"F1 Score: {results['metrics']['f1_score']:.4f}")
            logger.info(f"AUC ROC: {results['metrics']['auc_roc']:.4f}")
            logger.info(f"Training time: {results['training_time_seconds']:.2f}s")
            logger.info(f"Model saved to: {results['model_path']}")
            logger.info("=" * 80)

            # Exit successfully
            sys.exit(0)
        else:
            # Training failed
            error_message = results.get('message', 'Unknown error')
            ref.update({
                'status': 'failed',
                'completed_at': datetime.utcnow().isoformat(),
                'error': error_message
            })

            logger.error(f"Training failed for job: {job_id}")
            logger.error(f"Error: {error_message}")

            # Exit with error code
            sys.exit(1)

    except Exception as e:
        error_trace = traceback.format_exc()
        logger.error("=" * 80)
        logger.error(f"FATAL ERROR in training job")
        logger.error(f"Job ID: {job_id}")
        logger.error(f"Error: {str(e)}")
        logger.error("=" * 80)
        logger.error(error_trace)

        # Update Firebase with error status
        try:
            if job_id:
                initialize_firebase()  # Ensure Firebase is initialized
                ref = db.reference(f'kan-train/{job_id}')
                ref.update({
                    'status': 'failed',
                    'completed_at': datetime.utcnow().isoformat(),
                    'error': str(e),
                    'traceback': error_trace[:1000]  # Limit traceback length
                })
        except Exception as fb_error:
            logger.error(f"Failed to update Firebase with error status: {fb_error}")

        # Exit with error code
        sys.exit(1)


if __name__ == '__main__':
    main()