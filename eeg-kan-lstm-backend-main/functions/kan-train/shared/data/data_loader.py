import os
import pandas as pd
from pathlib import Path


def load_csv_from_gcs(bucket_name: str, blob_name: str, local_path: str = '/tmp/dataset.csv') -> pd.DataFrame:
    """
    Load CSV file from Google Cloud Storage.

    Args:
        bucket_name: Name of the GCS bucket
        blob_name: Path to the CSV file in the bucket (e.g., 'datasets/full_eeg_dataset.csv')
        local_path: Temporary local path to download the file

    Returns:
        DataFrame loaded from GCS
    """
    from google.cloud import storage

    # Download from GCS to temporary file
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(blob_name)

    # Create parent directory if needed
    Path(local_path).parent.mkdir(parents=True, exist_ok=True)

    blob.download_to_filename(local_path)

    # Load the CSV
    df = pd.read_csv(local_path, delimiter=",", decimal=",", header=0)

    # Remove timestamp column if it exists
    if 'hh:mm:ss.mmm' in df.columns:
        df.drop(columns=['hh:mm:ss.mmm'], inplace=True)

    return df


def load_csv_with_targets(file_path: str = None, use_gcs: bool = False,
                          bucket_name: str = None, blob_name: str = None) -> pd.DataFrame:
    """
    Load CSV file with targets from local filesystem or Google Cloud Storage.

    Args:
        file_path: Local file path (used when use_gcs=False)
        use_gcs: If True, load from GCS; if False, load from local filesystem
        bucket_name: GCS bucket name (required if use_gcs=True, or read from BUCKET_NAME env var)
        blob_name: Path to file in GCS bucket (required if use_gcs=True)

    Returns:
        DataFrame with EEG data and targets
    """
    if use_gcs:
        # Load from Google Cloud Storage
        if bucket_name is None:
            bucket_name = os.environ.get('BUCKET_NAME')
            if not bucket_name:
                raise ValueError("bucket_name must be provided or BUCKET_NAME environment variable must be set")

        if blob_name is None:
            blob_name = os.environ.get('DATASET_PATH', 'datasets/full_eeg_dataset.csv')

        return load_csv_from_gcs(bucket_name, blob_name)
    else:
        # Load from local filesystem
        if file_path is None:
            raise ValueError("file_path must be provided when use_gcs=False")

        df = pd.read_csv(file_path, delimiter=",", decimal=",", header=0)

        # Remove timestamp column if it exists
        if 'hh:mm:ss.mmm' in df.columns:
            df.drop(columns=['hh:mm:ss.mmm'], inplace=True)

        return df

def load_single_file(file_path, target_label=None):
    df = pd.read_csv(file_path, delimiter=",", decimal=",", header=0)

    # Remove timestamp column if it exists
    if 'hh:mm:ss.mmm' in df.columns:
        df.drop(columns=['hh:mm:ss.mmm'], inplace=True)

    # Add target label if provided
    if target_label is not None:
        df['target'] = target_label

    return df

def load_multiple_files(file_paths):
    dfs = []
    for i, file_path in enumerate(file_paths):
        df = load_single_file(file_path, target_label=i)
        dfs.append(df)

    return pd.concat(dfs, ignore_index=True)