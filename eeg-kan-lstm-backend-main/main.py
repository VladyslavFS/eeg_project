"""
Google Cloud Functions Entry Points
This file contains all cloud function handlers for deployment
"""

import os
import sys

# Add current directory to path to ensure imports work
sys.path.insert(0, os.path.dirname(__file__))

# LSTM Functions
from src.scripts.lstm_train import train_lstm_handler
from src.scripts.lstm_set_params import lstm_params_handler

# KAN Functions
from src.scripts.kan_train import train_kan_handler
from src.scripts.kan_set_params import kan_params_handler

# Download functions - rename to avoid conflicts
from src.scripts.download_lstm_model import generate_model_download_url as lstm_download_handler
from src.scripts.download_kan_model import generate_model_download_url as kan_download_handler

# Make all handlers available for Cloud Functions
__all__ = [
    'train_lstm_handler',
    'lstm_download_handler',
    'lstm_params_handler',
    'train_kan_handler',
    'kan_download_handler',
    'kan_params_handler',
]
