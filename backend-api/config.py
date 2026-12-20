"""
config.py – shared settings for backend-api (mirrors vision-worker/config.py).
Loaded from the .env file one directory above this file.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

env_path = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=env_path)


def _as_bool(val: str | None, default: bool = False) -> bool:
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


# Inference device – MUST match vision-worker so embeddings share the same 512-dim space
INFERENCE_DEVICE: str = os.getenv("INFERENCE_DEVICE", "cpu")

# PostgreSQL
POSTGRES_USER: str = os.getenv("POSTGRES_USER", "starbase")
POSTGRES_PASSWORD: str = os.getenv("POSTGRES_PASSWORD", "starbase_dev_password")
POSTGRES_DB: str = os.getenv("POSTGRES_DB", "attendance_db")
POSTGRES_HOST: str = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT: int = int(os.getenv("POSTGRES_PORT", "5432"))

# Redis (not used by the API directly, but kept for consistency)
REDIS_HOST: str = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT: int = int(os.getenv("REDIS_PORT", "6379"))

# ERP webhook
ERP_WEBHOOK_URL: str = os.getenv("ERP_WEBHOOK_URL", "http://localhost:9000/api/hr/attendance-punch")
ERP_API_KEY: str = os.getenv("ERP_API_KEY", "dev-token")
ERP_DRY_RUN: bool = _as_bool(os.getenv("ERP_DRY_RUN", "true"), default=True)

# Camera / branch metadata
CAMERA_ID: str = os.getenv("CAMERA_ID", "starbase_entrance_01")
BRANCH_NAME: str = os.getenv("BRANCH_NAME", "Starbase Dhaka")


# Dashboard login – signs session cookies. Generate with:
#   python -c "import secrets; print(secrets.token_hex(32))"
AUTH_SECRET: str = os.getenv("AUTH_SECRET", "")
if len(AUTH_SECRET) < 32:
    raise RuntimeError("AUTH_SECRET missing or too short in .env (need 32+ chars)")
# Set true when the dashboard is served over HTTPS
COOKIE_SECURE: bool = _as_bool(os.getenv("COOKIE_SECURE", "false"))
