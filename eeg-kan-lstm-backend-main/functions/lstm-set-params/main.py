import json
import yaml
import os
from pathlib import Path
from typing import Dict, List, Any, Union
import functions_framework
from shared.exceptions import ValidationError


def validate_lstm_params(params: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate LSTM hyperparameters according to the schema.

    Expected schema:
    {
        "layers": [
            {"units": int (1-1000), "activation": str ("sigmoid", "relu", "tanh")}
        ],
        "dropout": float (0-1), default 0.1
        "epochs": int (1-1000), default 30
        "batch_size": int (1-100), default 32
    }

    Args:
        params: Dictionary containing LSTM hyperparameters

    Returns:
        Validated parameters dictionary with defaults applied

    Raises:
        ValidationError: If validation fails
    """
    validated = {}

    # Validate layers (required)
    if "layers" not in params:
        raise ValidationError("'layers' is required")

    layers = params["layers"]
    if not isinstance(layers, list):
        raise ValidationError("'layers' must be a list")

    if len(layers) == 0:
        raise ValidationError("'layers' must contain at least one layer")

    validated_layers = []
    allowed_activations = ["sigmoid", "relu", "tanh"]

    for i, layer in enumerate(layers):
        if not isinstance(layer, dict):
            raise ValidationError(f"Layer {i} must be a dictionary")

        # Validate units
        if "units" not in layer:
            raise ValidationError(f"Layer {i} is missing 'units'")

        units = layer["units"]
        if not isinstance(units, int):
            raise ValidationError(f"Layer {i} 'units' must be an integer")

        if units < 1 or units > 1000:
            raise ValidationError(f"Layer {i} 'units' must be between 1 and 1000, got {units}")

        # Validate activation
        if "activation" not in layer:
            raise ValidationError(f"Layer {i} is missing 'activation'")

        activation = layer["activation"]
        if not isinstance(activation, str):
            raise ValidationError(f"Layer {i} 'activation' must be a string")

        if activation not in allowed_activations:
            raise ValidationError(
                f"Layer {i} 'activation' must be one of {allowed_activations}, got '{activation}'"
            )

        validated_layers.append({"units": units, "activation": activation})

    validated["layers"] = validated_layers

    # Validate dropout (optional, default 0.1)
    dropout = params.get("dropout", 0.1)
    if not isinstance(dropout, (int, float)):
        raise ValidationError("'dropout' must be a number")

    if dropout < 0 or dropout > 1:
        raise ValidationError(f"'dropout' must be between 0 and 1, got {dropout}")

    validated["dropout"] = float(dropout)

    # Validate epochs (optional, default 30)
    epochs = params.get("epochs", 30)
    if not isinstance(epochs, int):
        raise ValidationError("'epochs' must be an integer")

    if epochs < 1 or epochs > 1000:
        raise ValidationError(f"'epochs' must be between 1 and 1000, got {epochs}")

    validated["epochs"] = epochs

    # Validate batch_size (optional, default 32)
    batch_size = params.get("batch_size", 32)
    if not isinstance(batch_size, int):
        raise ValidationError("'batch_size' must be an integer")

    if batch_size < 1 or batch_size > 100:
        raise ValidationError(f"'batch_size' must be between 1 and 100, got {batch_size}")

    validated["batch_size"] = batch_size

    return validated


def save_config_to_gcs(config: Dict[str, Any], bucket_name: str, blob_name: str = 'config/lstm_model_config.yaml') -> str:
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
    Save validated configuration to local file or Google Cloud Storage.

    Args:
        config: Validated configuration dictionary
        config_path: Path to save the YAML file (default: config/lstm_model_config.yaml)
        use_gcs: If True, save to GCS; if False, save locally
        bucket_name: GCS bucket name (required if use_gcs=True)

    Returns:
        Path to the saved config file (local path or GCS URI)
    """
    if use_gcs:
        if bucket_name is None:
            bucket_name = os.environ.get('BUCKET_NAME')
            if not bucket_name:
                raise ValueError("bucket_name must be provided or BUCKET_NAME environment variable must be set")

        return save_config_to_gcs(config, bucket_name, 'config/lstm_model_config.yaml')
    else:
        if config_path is None:
            # Default path relative to project root
            project_root = Path(__file__).parent.parent.parent
            config_path = project_root / "config" / "lstm_model_config.yaml"
        else:
            config_path = Path(config_path)

        # Create directory if it doesn't exist
        config_path.parent.mkdir(parents=True, exist_ok=True)

        # Save to YAML
        with open(config_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False, sort_keys=False)

        return str(config_path)


def set_lstm_params(params_json: Union[str, Dict[str, Any]], use_gcs: bool = False) -> Dict[str, Any]:
    """
    Main function to validate and save LSTM parameters.

    Args:
        params_json: JSON string or dictionary containing LSTM parameters
        use_gcs: If True, save to Google Cloud Storage; if False, save locally

    Returns:
        Dictionary with status and saved config path or error message

    Example:
        >>> params = {
        ...     "layers": [
        ...         {"units": 128, "activation": "relu"},
        ...         {"units": 64, "activation": "tanh"}
        ...     ],
        ...     "dropout": 0.2,
        ...     "epochs": 50,
        ...     "batch_size": 32
        ... }
        >>> result = set_lstm_params(params)
    """
    try:
        # Parse JSON if string
        if isinstance(params_json, str):
            params = json.loads(params_json)
        else:
            params = params_json

        # Validate parameters
        validated_params = validate_lstm_params(params)

        # Determine if we're in a cloud environment
        if not use_gcs:
            use_gcs = os.environ.get('USE_GCS_STORAGE', '').lower() == 'true'

        # Save to YAML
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


# Google Cloud Function Gen2 entry point
@functions_framework.http
def lstm_params_handler(request):
    """
    Google Cloud Function Gen2 entry point for setting LSTM parameters.

    Expects JSON payload with LSTM hyperparameters.

    Args:
        request: HTTP request object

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
        # Get JSON from request
        request_json = request.get_json(silent=True)

        if request_json is None:
            return {"status": "error", "message": "No JSON payload provided"}, 400, headers

        # In Cloud Functions, always use GCS
        result = set_lstm_params(request_json, use_gcs=True)

        # Return appropriate HTTP status code
        status_code = 200 if result["status"] == "success" else 400

        return result, status_code, headers

    except Exception as e:
        return {
            "status": "error",
            "message": f"Server error: {str(e)}"
        }, 500, headers