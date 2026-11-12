"""
FUSION-AI — Core Configuration & Environment Settings (Phase 1D)
Harmonized configuration layer backed by centralized AppSettings and PathService.
Preserves all legacy constant exports for backward compatibility.
"""

from pathlib import Path
from typing import List, Optional
import os

from backend.core.paths import get_path_service
from backend.core.settings import get_settings, AppSettings
from backend.core.secrets import protect_secret_file, redact_secret
from backend.core.storage.manager import get_storage_manager

# Top-level directory pointers
_path_svc = get_path_service()
BASE_DIR = _path_svc.project_root
BACKEND_DIR = _path_svc.backend_dir

# Centralized User-Selected Storage Authority
STORAGE_MANAGER = get_storage_manager()
DATA_DIR = STORAGE_MANAGER.root
USER_FILES_DIR = STORAGE_MANAGER.user_files_dir
DATABASE_PATH = STORAGE_MANAGER.database_path
WORKFLOWS_DIR = STORAGE_MANAGER.workflows_dir
LOGS_DIR = STORAGE_MANAGER.logs_dir
VOICE_DIR = STORAGE_MANAGER.voice_dir
BACKUPS_DIR = STORAGE_MANAGER.backups_dir

# Centralized Typed Settings
_settings = get_settings()

# Secret Key for HMAC Session Tokens & Audit Log Signatures
AUTH_SECRET = _settings.auth_secret
SESSION_COOKIE_NAME = _settings.session_cookie_name
SESSION_MAX_AGE_SECONDS = _settings.session_max_age_seconds

# Allowed Origins for CORS and WebSocket handshake
DEFAULT_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000,http://127.0.0.1:8000"
ALLOWED_ORIGINS = _settings.allowed_origins_list

# Local Guest Mode allowed only on loopback addresses
LOCAL_GUEST_MODE = _settings.local_guest_mode

# Free trial / usage policy
FREE_TRIAL_DAYS = _settings.free_trial_days

# Supported Languages
SUPPORTED_LANGUAGES = list(_settings.supported_languages)
DEFAULT_LANGUAGE = _settings.default_language

# ── OpenAI Cloud Intelligence Provider Configuration ──
OPENAI_API_KEY = _settings.effective_openai_api_key or ""
OPENAI_MODEL = _settings.openai_model
OPENAI_ENABLED = _settings.effective_openai_enabled
OPENAI_TIMEOUT_SECONDS = _settings.openai_timeout_seconds
OPENAI_FREE_CREDIT_ONLY = _settings.openai_free_credit_only
OPENAI_MAX_SPEND_USD = _settings.openai_max_spend_usd
OPENAI_MONTHLY_ALLOWANCE_INR = _settings.openai_monthly_allowance_inr
OPENAI_WARNING_THRESHOLD = _settings.openai_warning_threshold
OPENAI_USD_TO_INR_RATE = _settings.openai_usd_to_inr_rate


def mask_api_key(key: Optional[str]) -> str:
    """Safely masks an API key, showing only a small prefix and suffix for UI confirmation."""
    return redact_secret(key, show_prefix=7, show_suffix=4)
