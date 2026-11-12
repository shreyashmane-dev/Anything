"""
FUSION-AI — Safe Configuration & Runtime Diagnostics Service (Phase 1D)
Provides comprehensive telemetry for authorized administrators.
Strictly redacts all secrets, tokens, and sensitive filesystem contents.
"""

from typing import Any, Dict, List
import os
import platform
import sqlite3

from backend.core.paths import get_path_service
from backend.core.settings import get_settings
from backend.core.secrets import redact_secret


def get_configuration_diagnostics() -> Dict[str, Any]:
    """
    Assembles complete diagnostic state across environment, storage, database,
    security, AI providers, voice subsystem, and platform companions.
    Guarantees: ZERO raw secrets or sensitive tokens exposed.
    """
    settings = get_settings()
    path_svc = get_path_service()

    # 1. Storage & Database Status
    db_path = path_svc.database_path
    db_accessible = False
    schema_version = 0
    try:
        if db_path.exists():
            conn = sqlite3.connect(str(db_path), timeout=2.0)
            cur = conn.cursor()
            schema_version = cur.execute("PRAGMA user_version;").fetchone()[0]
            conn.close()
            db_accessible = True
    except Exception:
        db_accessible = False

    data_dir_writable = os.access(path_svc.root, os.W_OK) if path_svc.root.exists() else False

    # 2. Security Readiness
    secret_file = path_svc.secret_file
    has_persisted_secret = secret_file.exists()
    has_env_secret = bool(settings.fusion_auth_secret)

    # 3. AI Providers Telemetry
    # Offline Fallback (Deterministic engine)
    offline_status = {
        "status": "available",
        "engine": "BuiltinHeuristicEngine",
        "models": ["heuristic-trilingual"],
        "cost_inr": 0.0,
    }

    # Ollama Local LLM
    ollama_enabled = settings.use_ollama or settings.ai_provider == "ollama"
    ollama_status = {
        "status": "enabled" if ollama_enabled else "disabled",
        "configured_url": settings.ollama_url,
        "configured_model": settings.ollama_model,
        "enabled": ollama_enabled,
    }

    # OpenAI Cloud Provider (Strictly audited ₹0 budget)
    openai_key = settings.effective_openai_api_key
    has_openai_key = bool(openai_key and len(openai_key) > 10)
    openai_enabled = settings.effective_openai_enabled
    openai_status = {
        "status": "enabled" if openai_enabled else "disabled",
        "enabled": openai_enabled,
        "configured": has_openai_key,
        "masked_key": redact_secret(openai_key, show_prefix=7, show_suffix=4) if has_openai_key else "none",
        "model": settings.openai_model,
        "monthly_allowance_inr": settings.openai_monthly_allowance_inr,
        "free_credit_only": settings.openai_free_credit_only,
        "warning_threshold": settings.openai_warning_threshold,
        "active_budget_spend_usd": settings.openai_max_spend_usd,
    }

    # 4. Voice Subsystem
    voice_status = {
        "status": "available",
        "stt_engine": "whisper_google",
        "tts_engine": "sapi_gtts",
        "default_language": settings.default_language,
        "supported_languages": list(settings.supported_languages),
        "voice_activation_mode": settings.voice_activation_mode,
    }

    # 5. Companion & Host Integrations
    adb_available = False
    try:
        from backend.core.companion.adb_manager import ADBManager
        adb_available = ADBManager().is_adb_available()
    except Exception:
        pass

    integrations_status = {
        "android_adb": {
            "status": "available" if adb_available else "unavailable",
            "adb_installed": adb_available,
        },
        "windows_companion": {
            "status": "available" if platform.system().lower() == "windows" else "unavailable",
            "os_name": platform.system(),
            "os_release": platform.release(),
            "architecture": platform.machine(),
        },
    }

    # 6. Startup Validation Results
    validation_issues = settings.validate_for_startup()

    return {
        "application": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "configuration_valid": len(validation_issues) == 0,
        "validation_issues": validation_issues,
        "storage": {
            "data_directory": str(path_svc.root),
            "exists": path_svc.root.exists(),
            "writable": data_dir_writable,
            "is_override": settings.fusion_data_dir is not None or settings.fusion_storage_dir is not None,
        },
        "database": {
            "path": str(db_path),
            "accessible": db_accessible,
            "schema_version": schema_version,
        },
        "security": {
            "auth_secret_ready": has_env_secret or has_persisted_secret,
            "secret_source": "environment" if has_env_secret else ("persisted_file" if has_persisted_secret else "ephemeral_generated"),
            "session_max_age_seconds": settings.session_max_age_seconds,
            "local_guest_mode_allowed": settings.local_guest_mode,
            "allowed_origins_count": len(settings.allowed_origins_list),
        },
        "ai_gateway": {
            "active_preference": settings.ai_provider,
            "offline_fallback": offline_status,
            "ollama": ollama_status,
            "openai": openai_status,
        },
        "voice": voice_status,
        "integrations": integrations_status,
    }
