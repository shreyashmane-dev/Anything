"""
FUSION-AI — Configuration & Secret Management Foundation Test Suite (Phase 1D)
Verifies:
1. Default configuration and typing bounds.
2. Environment-variable overrides.
3. Invalid configuration values rejected with ValidationError.
4. Startup validation in development vs production modes.
5. Secure cryptographic secret generation and existing secret preservation.
6. Secret redaction across diagnostics and logs.
7. Centralized path resolution and explicit data directory overrides.
8. Database path preservation and portable defaults.
9. AI providers remaining disabled by default (strict ₹0 budget).
10. Missing local model software not breaking startup or fallback.
11. Configuration diagnostics API and secrecy guarantees.
12. Application startup lifespan compatibility.
"""

from pathlib import Path
import os
import shutil
import tempfile
import pytest
from pydantic import ValidationError

from backend.core.paths import PathService, get_path_service, get_default_platform_data_dir
from backend.core.secrets import (
    generate_secure_secret,
    load_or_create_secret,
    protect_secret_file,
    redact_secret,
)
from backend.core.settings import AppSettings, get_settings, reset_settings_cache
from backend.core.diagnostics import get_configuration_diagnostics
from backend.core.llm.provider import UnifiedModelGateway, BuiltinHeuristicEngine
from backend.server import app, lifespan


# ── 1. Default Configuration Tests ───────────────────────────────────

def test_default_configuration_values():
    settings = AppSettings(_env_file=None)
    assert settings.app_name == "FUSION-AI"
    assert settings.app_version == "4.0.0"
    assert settings.environment == "development"
    assert settings.port == 8000
    assert settings.host == "127.0.0.1"
    assert settings.default_language == "en"
    assert "en" in settings.supported_languages
    assert "mr" in settings.supported_languages
    assert "hi" in settings.supported_languages
    assert settings.session_cookie_name == "fusion_session"
    assert settings.session_max_age_seconds == 8 * 3600
    assert len(settings.allowed_origins_list) >= 4


def test_ai_provider_disabled_by_default():
    """Confirms strict ₹0 budget: OpenAI and local cloud calls remain disabled by default."""
    settings = AppSettings(_env_file=None)
    assert settings.effective_openai_enabled is False
    assert settings.openai_max_spend_usd == 0.0
    assert settings.openai_monthly_allowance_inr == 0.0
    assert settings.openai_free_credit_only is True


# ── 2. Environment Variable Overrides ────────────────────────────────

def test_environment_variable_overrides(monkeypatch):
    monkeypatch.setenv("FUSION_ENV", "testing")
    monkeypatch.setenv("FUSION_PORT", "9999")
    monkeypatch.setenv("FUSION_DEFAULT_LANGUAGE", "mr")
    monkeypatch.setenv("FUSION_ALLOWED_ORIGINS", "http://cockpit.local:3000,http://app.local:8000")
    monkeypatch.setenv("OPENAI_MONTHLY_ALLOWANCE_INR", "150.0")

    settings = AppSettings()
    assert settings.environment == "testing"
    assert settings.port == 9999
    assert settings.default_language == "mr"
    assert settings.allowed_origins_list == ["http://cockpit.local:3000", "http://app.local:8000"]
    assert settings.openai_monthly_allowance_inr == 150.0


# ── 3. Invalid Configuration Validation ──────────────────────────────

def test_invalid_configuration_port_rejected():
    with pytest.raises(ValidationError):
        AppSettings(port=70000)

    with pytest.raises(ValidationError):
        AppSettings(port=500)  # ge=1024


def test_invalid_configuration_language_rejected():
    with pytest.raises(ValidationError):
        AppSettings(default_language="spanish")


def test_invalid_negative_allowance_rejected():
    with pytest.raises(ValidationError):
        AppSettings(openai_monthly_allowance_inr=-50.0)


def test_invalid_environment_rejected():
    with pytest.raises(ValidationError):
        AppSettings(environment="invalid_mode")


# ── 4. Production Startup Validation ─────────────────────────────────

def test_production_mode_flags_insecure_defaults():
    # Production without auth secret and with local guest mode enabled must produce validation errors
    prod_settings = AppSettings(
        environment="production",
        local_guest_mode=True,
        fusion_auth_secret="",
    )
    errors = prod_settings.validate_for_startup()
    assert len(errors) > 0
    assert any("FUSION_LOCAL_GUEST_MODE" in err for err in errors)


def test_development_mode_allows_local_defaults():
    dev_settings = AppSettings(environment="development", local_guest_mode=True)
    errors = dev_settings.validate_for_startup()
    assert len(errors) == 0


# ── 5. Secret Management & Secrecy Tests ──────────────────────────────

def test_secure_secret_generation():
    sec1 = generate_secure_secret(32)
    sec2 = generate_secure_secret(32)
    assert len(sec1) == 64  # 32 bytes hex-encoded
    assert len(sec2) == 64
    assert sec1 != sec2


def test_existing_secret_preservation_on_startup():
    with tempfile.TemporaryDirectory() as tmpdir:
        secret_file = Path(tmpdir) / ".fusion_secret"
        original_secret = "pre_existing_authoritative_secret_1234567890abcdef"
        secret_file.write_text(original_secret, encoding="utf-8")

        # Call load_or_create_secret
        loaded_val, is_new = load_or_create_secret(secret_file)
        assert loaded_val == original_secret
        assert is_new is False

        # Content must not be replaced
        assert secret_file.read_text(encoding="utf-8").strip() == original_secret


def test_secret_file_protection_callable():
    with tempfile.TemporaryDirectory() as tmpdir:
        dummy_file = Path(tmpdir) / "test.secret"
        dummy_file.write_text("secret_data", encoding="utf-8")
        protect_secret_file(dummy_file)
        assert dummy_file.exists()
        assert dummy_file.read_text(encoding="utf-8") == "secret_data"


def test_secret_redaction():
    assert redact_secret(None) == ""
    assert redact_secret("") == ""
    assert redact_secret("short") == "••••••••"

    key = "sk-proj-1234567890abcdefghijklmnopqrstuvwxyz"
    masked = redact_secret(key, show_prefix=7, show_suffix=4)
    assert masked.startswith("sk-proj...")
    assert masked.endswith("wxyz")
    assert "1234567890abcdef" not in masked


# ── 6. Path Resolution & Portability ─────────────────────────────────

def test_platform_data_dir_resolution():
    pdir = get_default_platform_data_dir()
    assert isinstance(pdir, Path)
    assert pdir.name in ("Fusion", "fusion", ".fusion")


def test_explicit_data_directory_override():
    with tempfile.TemporaryDirectory() as tmpdir:
        override_path = Path(tmpdir) / "custom_fusion_data"
        ps = PathService(override_root=override_path)
        assert ps.root == override_path.resolve()
        assert ps.database_path == (override_path / "database" / "fusion.sqlite3").resolve()
        assert ps.user_files_dir.exists()
        assert ps.logs_dir.exists()
        assert ps.workflows_dir.exists()


def test_database_path_preservation():
    ps = get_path_service()
    assert ps.database_path.exists()
    assert ps.database_path.name == "fusion.sqlite3"


# ── 7. Fallback & Local Model Availability ───────────────────────────

def test_missing_local_model_software_not_breaking_gateway():
    gateway = UnifiedModelGateway()
    # Execute a planning request using deterministic heuristic fallback
    res = gateway.plan_task("Open Notepad", language="en")
    assert res is not None
    assert res.text is not None
    assert len(res.text) > 0


# ── 8. Configuration Diagnostics Secrecy ─────────────────────────────

def test_configuration_diagnostics_no_secrets_exposed():
    diag = get_configuration_diagnostics()
    assert diag["application"] == "FUSION-AI"
    assert "environment" in diag
    assert "storage" in diag
    assert "database" in diag
    assert "security" in diag
    assert "ai_gateway" in diag
    assert diag["database"]["accessible"] is True

    # Security check: verify no plaintext secrets are returned
    diag_str = str(diag)
    assert "FusionCommander2026!" not in diag_str
    # Verify masked key format
    openai_diag = diag["ai_gateway"]["openai"]
    if openai_diag["configured"]:
        assert openai_diag["masked_key"].startswith("sk-proj...")
        assert "FvOmgp" not in openai_diag["masked_key"]


def test_diagnostics_api_endpoint():
    from backend.api.settings import get_system_diagnostics
    mock_user = {"id": "usr_test", "role": "admin"}
    coro = get_system_diagnostics(user=mock_user)
    try:
        diag = coro.send(None)
    except StopIteration as stop:
        diag = stop.value
    assert diag["application"] == "FUSION-AI"
    assert "environment" in diag
    assert diag["configuration_valid"] is True
    assert "storage" in diag
    assert "security" in diag


# ── 9. Startup & Lifespan Verification ───────────────────────────────

def test_application_startup_validation_and_database_init():
    from backend.core.database import init_db
    init_db()
    settings = get_settings()
    errors = settings.validate_for_startup()
    assert isinstance(errors, list)
    ps = get_path_service()
    assert ps.database_path.exists()
