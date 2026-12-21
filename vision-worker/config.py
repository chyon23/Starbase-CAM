import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root (one level up)
env_path = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=env_path)

def _as_bool(val: str, default: bool = False) -> bool:
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")

# Core settings
INFERENCE_DEVICE = os.getenv("INFERENCE_DEVICE", "cpu")
CAMERA_SOURCE = os.getenv("CAMERA_SOURCE", "0")
CAMERA_ID = os.getenv("CAMERA_ID", "starbase_entrance_01")
HEADLESS_MODE = _as_bool(os.getenv("HEADLESS_MODE", "false"), default=False)

# PostgreSQL credentials
POSTGRES_USER = os.getenv("POSTGRES_USER", "starbase")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "starbase_dev_password")
POSTGRES_DB = os.getenv("POSTGRES_DB", "attendance_db")
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT = int(os.getenv("POSTGRES_PORT", "5432"))

# Redis credentials
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))

# Anti-spoofing: faces scored below this "real" probability are ignored (photo / phone replay).
# Calibrate per camera: raise if photos still pass, lower if real staff get rejected.
LIVENESS_ENABLED = _as_bool(os.getenv("LIVENESS_ENABLED", "true"), default=True)
LIVENESS_THRESHOLD = float(os.getenv("LIVENESS_THRESHOLD", "0.5"))
if not 0.0 < LIVENESS_THRESHOLD < 1.0:
    raise RuntimeError("LIVENESS_THRESHOLD must be between 0 and 1")
