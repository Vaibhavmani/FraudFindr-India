"""Application configuration for FraudFindr India."""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

# Upload & output directories
UPLOAD_DIR = BASE_DIR / "uploads"
REPORTS_DIR = BASE_DIR / "reports_output"
SAMPLE_DATA_DIR = BASE_DIR / "sample_data"

# Create directories
UPLOAD_DIR.mkdir(exist_ok=True)
REPORTS_DIR.mkdir(exist_ok=True)
SAMPLE_DATA_DIR.mkdir(exist_ok=True)

# API
API_TITLE = "FraudFindr India"
API_VERSION = "0.1.0-academic"
API_DESCRIPTION = (
    "Graph-based financial fraud investigation tool for Indian LEAs. "
    "Academic prototype with UPI-native analysis, ML anomaly detection, "
    "and BNS/BSA-compliant reporting."
)

# Anomaly detection thresholds
MULE_SCORE_HIGH_THRESHOLD = 75
MULE_SCORE_MEDIUM_THRESHOLD = 50
ANOMALY_CONTAMINATION = 0.15  # Expected fraud ratio for Isolation Forest

# Supported banks
SUPPORTED_BANKS = ["SBI", "HDFC"]

# Report metadata
REPORT_TITLE = "FraudFindr India — Financial Investigation Report"
REPORT_ORGANIZATION = "Cyber Crime Investigation Cell"

# Gemini AI Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_PROJECT_NAME = os.getenv("GEMINI_PROJECT_NAME", "")
GEMINI_MODEL = "gemini-2.0-flash"

# NVIDIA NIM AI Configuration
NVIDIA_NIM_API_KEY = os.getenv("NVIDIA_NIM_API_KEY", "")
