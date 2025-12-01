import json
import yaml
import os
from pathlib import Path
from typing import Dict, List, Any, Union
import functions_framework
from shared.exceptions import ValidationError


def validate_kan_params(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate KAN hyperparameters according to the schema.

    Expected schema:
    {
        "width": int[] array representing HIDDEN LAYERS ONLY (required, 1-10 elements),
        "grid": int (1-100), default 3,
        "k": int (1-100), default 3,
        "epochs": int (1-1000), default 10,
        "batch_size": int (1-100), default 32,
        "opt": str ("LBFGS", "ADAM"), default "LBFGS"
    }

    Note: Input and output layer sizes are automatically determined from the dataset.
    The 'width' parameter only specifies hidden layer sizes.

    Args:
        params: Dictionary containing KAN hyperparameters

    Returns:
        Validated parameters dictionary with defaults applied

    Raises:
        ValidationError: If validation fails
    """
    validated = {}

    if "width" not in params:
        raise ValidationError("'width' is required")

    width = params["width"]
    if not isinstance(width, list):
        raise ValidationError("'width' must be a list representing hidden layers only")

    num_hidden_layers = len(width)
    if num_hidden_layers < 1:
        raise ValidationError("'width' must contain at least 1 hidden layer")
    if num_hidden_layers > 10:
        raise ValidationError(f"'width' cannot have more than 10 hidden layers, got {num_hidden_layers}")

    for i, neurons in enumerate(width):
        if not isinstance(neurons, int):
            raise ValidationError(f"Hidden layer {i+1} (width[{i}]) must be an integer, got {type(neurons).__name__}")
        
        if neurons < 1:
            raise ValidationError(f"Hidden layer {i+1} must have at least 1 neuron, got {neurons}")
        if neurons > 2048:
            raise ValidationError(f"Hidden layer {i+1} cannot have more than 2048 neurons, got {neurons}")

    validated["width"] = width

    grid = params.get("grid", 3)
    if not isinstance(grid, int):
        raise ValidationError("'grid' must be an integer")

    if grid < 1 or grid > 100:
        raise ValidationError(f"'grid' must be between 1 and 100, got {grid}")

    validated["grid"] = grid

    k = params.get("k", 3)
    if not isinstance(k, int):
        raise ValidationError("'k' must be an integer")

    if k < 1 or k > 100:
        raise ValidationError(f"'k' must be between 1 and 100, got {k}")

    validated["k"] = k

    epochs = params.get("epochs", 10)
    if not isinstance(epochs, int):
        raise ValidationError("'epochs' must be an integer")

    if epochs < 1 or epochs > 1000:
        raise ValidationError(f"'epochs' must be between 1 and 1000, got {epochs}")

    validated["epochs"] = epochs

    batch_size = params.get("batch_size", 32)
    if not isinstance(batch_size, int):
        raise ValidationError("'batch_size' must be an integer")

    if batch_size < 1 or batch_size > 100:
        raise ValidationError(f"'batch_size' must be between 1 and 100, got {batch_size}")

    validated["batch_size"] = batch_size

    opt = params.get("opt", "LBFGS")
    if not isinstance(opt, str):
        raise ValidationError("'opt' must be a string")

    allowed_optimizers = ["LBFGS", "ADAM"]
    if opt not in allowed_optimizers:
        raise ValidationError(
            f"'opt' must be one of {allowed_optimizers}, got '{opt}'"
        )

    validated["opt"] = opt

    return validated


def save_config_to_gcs(config: Dict[str, Any], bucket_name: str, blob_name: str = 'config/kan_model_config.yaml') -> str:
    """
    Save configuration to Google Cloud Storage.

    Args:
        config: Configuration dictionary
        bucket_name: Name of the GCS bucket
        blob_name: Path to save config in bucket

    Returns:
        GCS URI of saved config
    """
    from google.cloud import storage
    import tempfile

    # Save to temporary file
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as tmp_file:
        yaml.dump(config, tmp_file, default_flow_style=False, sort_keys=False)
        temp_path = tmp_file.name

    try:
        # Upload to GCS
        storage_client = storage.Client()
        bucket = storage_client.bucket(bucket_name)
        blob = bucket.blob(blob_name)
        blob.upload_from_filename(temp_path)

        return f"gs://{bucket_name}/{blob_name}"
    finally:
        # Clean up temp file
        os.unlink(temp_path)


def save_config_to_yaml(config: Dict[str, Any], config_path: str = None, use_gcs: bool = False,
                        bucket_name: str = None) -> str:
    """
    Save configuration to local file or Google Cloud Storage.

    Args:
        config: Configuration dictionary
        config_path: Local path to save config (used when use_gcs=False)
        use_gcs: If True, save to GCS; if False, save locally
        bucket_name: GCS bucket name (required if use_gcs=True)

    Returns:
        Path to saved config (local path or GCS URI)
    """
    if use_gcs:
        if bucket_name is None:
            bucket_name = os.environ.get('BUCKET_NAME')
            if not bucket_name:
                raise ValueError("bucket_name must be provided or BUCKET_NAME environment variable must be set")

        return save_config_to_gcs(config, bucket_name, 'config/kan_model_config.yaml')
    else:
        if config_path is None:
            project_root = Path(__file__).parent.parent.parent
            config_path = project_root / "config" / "kan_model_config.yaml"
        else:
            config_path = Path(config_path)

        config_path.parent.mkdir(parents=True, exist_ok=True)

        with open(config_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False, sort_keys=False)

        return str(config_path)


def set_kan_params(params_json: Union[str, Dict[str, Any]], use_gcs: bool = False) -> Dict[str, Any]:
    """
    Validate and save KAN parameters.

    Args:
        params_json: JSON string or dict containing KAN parameters
        use_gcs: If True, save to Google Cloud Storage; if False, save locally

    Returns:
        Dictionary with status and saved config path or error message
    """
    try:
        if isinstance(params_json, str):
            params = json.loads(params_json)
        else:
            params = params_json

        validated_params = validate_kan_params(params)

        # Determine if we're in a cloud environment
        if not use_gcs:
            use_gcs = os.environ.get('USE_GCS_STORAGE', '').lower() == 'true'

        config_path = save_config_to_yaml(validated_params, use_gcs=use_gcs)

        return {
            "status": "success",
            "message": f"Configuration saved to {config_path}",
            "config": validated_params
        }

    except json.JSONDecodeError as e:
        return {
            "status": "error",
            "message": f"Invalid JSON: {str(e)}"
        }

    except ValidationError as e:
        return {
            "status": "error",
            "message": f"Validation error: {str(e)}"
        }

    except Exception as e:
        return {
            "status": "error",
            "message": f"Unexpected error: {str(e)}"
        }


@functions_framework.http
def kan_params_handler(request):
    """
    Google Cloud Function Gen2 entry point for setting KAN parameters.

    Args:
        request: HTTP request object with JSON payload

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
        request_json = request.get_json(silent=True)

        if request_json is None:
            return {"status": "error", "message": "No JSON payload provided"}, 400, headers

        # In Cloud Functions, always use GCS
        result = set_kan_params(request_json, use_gcs=True)

        status_code = 200 if result["status"] == "success" else 400

        return result, status_code, headers

    except Exception as e:
        return {
            "status": "error",
            "message": f"Server error: {str(e)}"
        }, 500, headers