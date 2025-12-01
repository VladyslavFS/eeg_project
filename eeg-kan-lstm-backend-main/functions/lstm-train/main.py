"""
Cloud Function to trigger LSTM training background job.

This function:
1. Generates a unique job ID
2. Creates Firebase entry with "pending" status
3. Triggers Cloud Run Job with job ID
4. Returns immediately with job ID for client tracking
"""
import os
import functions_framework
from datetime import datetime
import uuid
import firebase_admin
from firebase_admin import db
from google.cloud import run_v2

# Global variable to track Firebase initialization
_firebase_initialized = False


def initialize_firebase():
    """
    Initialize Firebase Admin SDK for Realtime Database access.
    Only initializes once per process.
    """
    global _firebase_initialized

    if _firebase_initialized:
        return

    try:
        # Check if app is already initialized
        firebase_admin.get_app()
        _firebase_initialized = True
        return
    except ValueError:
        # App not initialized, proceed with initialization
        pass

    # Get database URL from environment variable
    database_url = os.environ.get('FIREBASE_DATABASE_URL')
    if not database_url:
        raise ValueError("FIREBASE_DATABASE_URL environment variable must be set")

    # Initialize with default credentials (uses Application Default Credentials in GCP)
    firebase_admin.initialize_app(options={
        'databaseURL': database_url
    })

    _firebase_initialized = True
    print(f"Firebase initialized with database URL: {database_url}")


@functions_framework.http
def train_lstm_handler(request):
    """
    Google Cloud Function Gen2 entry point for LSTM training.
    Triggers Cloud Run Job with a unique job ID.

    Args:
        request: HTTP request object (can contain optional JSON with config)

    Returns:
        Tuple of (response_dict, status_code, headers)
    """
    # Set CORS headers
    headers = {
        'Access-Control-Allow-Origin': '*',  # Allow all origins
        'Access-Control-Allow-Methods': 'POST, OPTIONS',
        'Access-Control-Allow-Headers': 'Content-Type',
        'Access-Control-Max-Age': '3600'
    }

    # Handle preflight OPTIONS request
    if request.method == 'OPTIONS':
        return ('', 204, headers)

    try:
        print("Triggering LSTM training background job...")

        # Generate unique job ID
        job_id = f"lstm-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}-{str(uuid.uuid4())[:8]}"
        print(f"Generated job ID: {job_id}")

        # Get environment variables
        project_id = os.environ.get('GCP_PROJECT')
        region = os.environ.get('REGION', 'europe-west1')
        job_name = os.environ.get('CLOUD_RUN_JOB_NAME', 'lstm-training-worker')

        if not project_id:
            raise ValueError("GCP_PROJECT environment variable must be set")

        # Initialize Firebase to create job entry
        initialize_firebase()
        ref = db.reference(f'lstm-train/{job_id}')
        ref.set({
            'status': 'pending',
            'created_at': datetime.utcnow().isoformat(),
            'progress_percent': 0
        })
        print(f"Created Firebase entry for job: {job_id}")

        # Create Cloud Run Jobs client
        client = run_v2.JobsClient()

        # Build the job path
        job_path = f"projects/{project_id}/locations/{region}/jobs/{job_name}"

        # Create execution request with job_id as environment variable
        execution_request = run_v2.RunJobRequest(
            name=job_path,
            overrides=run_v2.RunJobRequest.Overrides(
                container_overrides=[
                    run_v2.RunJobRequest.Overrides.ContainerOverride(
                        env=[
                            run_v2.EnvVar(name="JOB_ID", value=job_id)
                        ]
                    )
                ]
            )
        )

        # Execute the job
        operation = client.run_job(request=execution_request)
        print(f"Cloud Run Job execution started: {operation.metadata.name}")

        # Return job ID immediately (job runs in background)
        return {
            'status': 'success',
            'message': 'LSTM training job started',
            'job_id': job_id,
            'firebase_path': f'lstm-train/{job_id}',
            'execution_name': operation.metadata.name
        }, 200, headers

    except Exception as e:
        import traceback
        error_trace = traceback.format_exc()
        print(f"Error triggering training job: {str(e)}")
        print(error_trace)

        return {
            'status': 'error',
            'message': f"Failed to start training job: {str(e)}",
            'traceback': error_trace
        }, 500, headers
