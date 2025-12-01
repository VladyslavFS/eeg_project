import os
from datetime import timedelta
from typing import Dict, Any
import functions_framework
from google.cloud import storage


@functions_framework.http
def generate_model_download_url(request):
    """
    Google Cloud Function entry point.
    Generates a presigned URL for downloading the KAN model weights.

    The function expects the following environment variables:
    - BUCKET_NAME: Name of the Google Cloud Storage bucket
    - MODEL_FILE_PATH: Path to the model file in the bucket (default: scripts/kan/kan_classifier)

    Args:
        request: Flask request object (unused but required by Cloud Functions)

    Returns:
        Tuple of (response, status_code)
    """
    try:
        # Get bucket name from environment variable
        bucket_name = os.environ.get('BUCKET_NAME')
        if not bucket_name:
            return {
                'status': 'error',
                'message': 'BUCKET_NAME environment variable not set'
            }, 500

        # Get model file path from environment variable or use default
        model_file_path = os.environ.get('MODEL_FILE_PATH', 'scripts/kan/kan_classifier')

        # Generate presigned URL
        download_url = generate_signed_url(
            bucket_name=bucket_name,
            blob_name=model_file_path,
            expiration_minutes=30
        )

        return {
            'status': 'success',
            'download_url': download_url,
            'expires_in_minutes': 30,
            'model_file': model_file_path
        }, 200

    except Exception as e:
        return {
            'status': 'error',
            'message': f'Failed to generate download URL: {str(e)}'
        }, 500


def generate_signed_url(bucket_name: str, blob_name: str, expiration_minutes: int = 30) -> str:
    """
    Generate a signed URL for downloading a file from Google Cloud Storage.

    Args:
        bucket_name: Name of the GCS bucket
        blob_name: Name/path of the blob in the bucket
        expiration_minutes: URL expiration time in minutes (default: 30)

    Returns:
        Signed URL string valid for the specified duration

    Raises:
        Exception: If blob doesn't exist or there's an error generating the URL
    """
    # Initialize storage client
    storage_client = storage.Client()

    # Get bucket and blob
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(blob_name)

    # Check if blob exists
    if not blob.exists():
        raise FileNotFoundError(f'Model file not found: {blob_name}')

    # Generate signed URL valid for specified duration
    url = blob.generate_signed_url(
        version="v4",
        expiration=timedelta(minutes=expiration_minutes),
        method="GET"
    )

    return url


def get_model_download_url_local(bucket_name: str, model_file_path: str = 'scripts/kan/kan_classifier') -> Dict[str, Any]:
    """
    Helper function for local testing/development.
    Generates presigned URL without the Flask request context.

    Args:
        bucket_name: Name of the GCS bucket
        model_file_path: Path to model file in bucket (default: scripts/kan/kan_classifier)

    Returns:
        Dictionary containing download URL and metadata
    """
    try:
        download_url = generate_signed_url(
            bucket_name=bucket_name,
            blob_name=model_file_path,
            expiration_minutes=30
        )

        return {
            'status': 'success',
            'download_url': download_url,
            'expires_in_minutes': 30,
            'model_file': model_file_path
        }
    except Exception as e:
        return {
            'status': 'error',
            'message': f'Failed to generate download URL: {str(e)}'
        }


if __name__ == "__main__":
    # Example usage for local testing
    import sys

    if len(sys.argv) < 2:
        print("Usage: python download_kan_model.py <bucket_name>")
        print("Example: python download_kan_model.py my-eeg-scripts-bucket")
        sys.exit(1)

    bucket_name = sys.argv[1]

    print("Generating presigned URL for KAN model...")
    print(f"Bucket: {bucket_name}")
    print(f"Model file: scripts/kan/kan_classifier")
    print("-" * 60)

    result = get_model_download_url_local(bucket_name)

    if result['status'] == 'success':
        print(f"\nSuccess!")
        print(f"Download URL: {result['download_url']}")
        print(f"\nURL is valid for {result['expires_in_minutes']} minutes")
    else:
        print(f"\nError: {result['message']}")