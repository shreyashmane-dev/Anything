"""
FUSION-AI — Centralized Typed Configuration Foundation (Phase 1D)
Provides robust, validated, and environment-aware settings using Pydantic Settings.

Configuration Precedence Order (highest to lowest):
1. Runtime explicit constructor keyword arguments (e.g., in tests)
2. Operating system environment variables (os.environ)
3. Local environment files (.env in workspace or backend/)
4. Authoritative Pydantic default field values
"""

from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Union
import os
import sys

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.core.paths import get_path_service, PathService
from backend.core.secrets import load_or_create_secret, redact_secret, protect_secret_file


AppEnvironment = Literal["development", "testing", "production"]
AIProviderChoice = Literal["auto", "offline_fallback", "ollama", "openai", "openai_compatible", "groq", "gemini"]
LanguageCode = Literal["en", "mr", "hi"]
VoiceActivationMode = Literal["ptt", "continuous", "wake_word"]


class AppSettings(BaseSettings):
    """
    Authoritative, validated application settings for FUSION-AI.
    All attributes are strongly typed, bounded, and validated on load.
    """

    model_config = SettingsConfigDict(
        env_file=(".env", "backend/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    # ── 1. Application & Environment Mode ────────────────────────────
    environment: AppEnvironment = Field(
        default="development",
        alias="FUSION_ENV",
        description="Active application mode: development, testing, or production",
    )
    app_name: str = Field(default="FUSION-AI", description="Application branding")
    app_version: str = Field(default="4.0.0", description="Semantic product version")
    debug: bool = Field(default=False, alias="FUSION_DEBUG", description="Enable verbose diagnostic logging")
    host: str = Field(default="127.0.0.1", alias="FUSION_HOST", description="Binding host IP")
    port: int = Field(default=8000, ge=1024, le=65535, alias="FUSION_PORT", description="Listening TCP port")

    # ── 2. Storage & Directory Overrides ──────────────────────────────
    fusion_data_dir: Optional[str] = Field(
        default=None,
        alias="FUSION_DATA_DIR",
        description="Explicit storage root directory override",
    )
    fusion_storage_dir: Optional[str] = Field(
        default=None,
        alias="FUSION_STORAGE_DIR",
        description="Legacy alias for storage root directory override",
    )

    # ── 3. Security & Authentication ──────────────────────────────────
    fusion_auth_secret: Optional[str] = Field(
        default=None,
        alias="FUSION_AUTH_SECRET",
        description="HMAC signing secret for authentication tokens and audit chains",
    )
    session_cookie_name: str = Field(
        default="fusion_session",
        alias="FUSION_SESSION_COOKIE_NAME",
        description="HTTP cookie name for session tokens",
    )
    session_max_age_seconds: int = Field(
        default=8 * 3600,
        ge=300,
        le=30 * 86400,
        alias="FUSION_SESSION_MAX_AGE_SECONDS",
        description="Session validity duration in seconds (5 min to 30 days)",
    )
    allowed_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000,http://127.0.0.1:8000",
        alias="FUSION_ALLOWED_ORIGINS",
        description="Comma-delimited list of allowlisted CORS and WebSocket origins",
    )
    local_guest_mode: bool = Field(
        default=True,
        alias="FUSION_LOCAL_GUEST_MODE",
        description="Allow passwordless guest login exclusively on loopback addresses",
    )
    free_trial_days: int = Field(
        default=14,
        ge=1,
        le=365,
        alias="FUSION_FREE_TRIAL_DAYS",
        description="Default evaluation trial period in days",
    )

    # ── 4. AI Gateway & Intelligence Providers ────────────────────────
    # CRITICAL: Strict ₹0 budget enforcement — cloud inference disabled by default
    ai_provider: AIProviderChoice = Field(
        default="auto",
        alias="FUSION_AI_PROVIDER",
        description="Primary AI reasoning provider preference",
    )
    use_ollama: bool = Field(
        default=False,
        alias="FUSION_USE_OLLAMA",
        description="Enable local Ollama instance if detected",
    )
    ollama_url: str = Field(
        default="http://127.0.0.1:11434",
        alias="FUSION_OLLAMA_URL",
        description="Base URL for local Ollama HTTP API",
    )
    ollama_model: str = Field(
        default="qwen2.5:3b",
        alias="FUSION_OLLAMA_MODEL",
        description="Target model identifier in Ollama",
    )

    # Cloud Provider (OpenAI) — Strict Guardrails
    openai_enabled: bool = Field(
        default=False,
        alias="OPENAI_ENABLED",
        description="Master toggle for OpenAI cloud provider (remains false by default)",
    )
    fusion_use_openai: Optional[bool] = Field(
        default=None,
        alias="FUSION_USE_OPENAI",
        description="Alternative alias for OpenAI toggle",
    )
    openai_api_key: Optional[str] = Field(
        default=None,
        alias="OPENAI_API_KEY",
        description="API secret key for OpenAI services",
    )
    fusion_openai_api_key: Optional[str] = Field(
        default=None,
        alias="FUSION_OPENAI_API_KEY",
        description="Alternative alias for OpenAI secret key",
    )
    openai_model: str = Field(
        default="gpt-4o-mini",
        alias="OPENAI_MODEL",
        description="Target model tag for OpenAI completions",
    )
    openai_base_url: str = Field(
        default="https://api.openai.com/v1",
        alias="FUSION_OPENAI_BASE_URL",
        description="API endpoint base URL for OpenAI-compatible providers",
    )
    gemini_api_key: Optional[str] = Field(
        default=None,
        alias="GEMINI_API_KEY",
        description="API secret key for Google Gemini services",
    )
    fusion_gemini_api_key: Optional[str] = Field(
        default=None,
        alias="FUSION_GEMINI_API_KEY",
        description="Alternative alias for Google Gemini secret key",
    )
    gemini_model: str = Field(
        default="gemini-2.5-flash",
        alias="GEMINI_MODEL",
        description="Target model tag for Google Gemini completions",
    )
    fusion_gemini_model: Optional[str] = Field(
        default=None,
        alias="FUSION_GEMINI_MODEL",
        description="Alternative alias for Google Gemini model",
    )
    groq_api_key: Optional[str] = Field(
        default=None,
        alias="GROQ_API_KEY",
        description="API secret key for Groq inference services",
    )
    fusion_groq_api_key: Optional[str] = Field(
        default=None,
        alias="FUSION_GROQ_API_KEY",
        description="Alternative alias for Groq secret key",
    )
    groq_model: str = Field(
        default="openai/gpt-oss-20b",
        alias="GROQ_MODEL",
        description="Target model tag for Groq completions",
    )
    fusion_groq_model: Optional[str] = Field(
        default=None,
        alias="FUSION_GROQ_MODEL",
        description="Alternative alias for Groq model",
    )
    openai_timeout_seconds: float = Field(
        default=15.0,
        ge=1.0,
        le=120.0,
        alias="OPENAI_TIMEOUT_SECONDS",
        description="Request timeout in seconds",
    )
    openai_free_credit_only: bool = Field(
        default=True,
        alias="OPENAI_FREE_CREDIT_ONLY",
        description="Disallow paid requests; permit only promotional/zero-cost credits",
    )
    openai_max_spend_usd: float = Field(
        default=0.0,
        ge=0.0,
        alias="OPENAI_MAX_SPEND_USD",
        description="Hard spending ceiling in USD (default 0.0 enforced)",
    )
    openai_monthly_allowance_inr: float = Field(
        default=0.0,
        ge=0.0,
        le=100000.0,
        alias="OPENAI_MONTHLY_ALLOWANCE_INR",
        description="Monthly spend cap in INR",
    )
    openai_warning_threshold: float = Field(
        default=0.8,
        ge=0.1,
        le=1.0,
        alias="OPENAI_WARNING_THRESHOLD",
        description="Budget percentage that triggers warning alerts",
    )
    openai_usd_to_inr_rate: float = Field(
        default=87.0,
        ge=1.0,
        le=500.0,
        alias="OPENAI_USD_TO_INR_RATE",
        description="Exchange rate for local billing calculations",
    )

    # ── 5. Voice & Multilingual Preferences ────────────────────────────
    default_language: LanguageCode = Field(
        default="en",
        alias="FUSION_DEFAULT_LANGUAGE",
        description="System interaction language: English (en), Marathi (mr), or Hindi (hi)",
    )
    supported_languages: List[LanguageCode] = Field(
        default=["en", "mr", "hi"],
        description="Installed language localization packages",
    )
    voice_activation_mode: VoiceActivationMode = Field(
        default="ptt",
        alias="FUSION_VOICE_ACTIVATION_MODE",
        description="Voice input trigger: push-to-talk (ptt), continuous, or wake_word",
    )

    # ── Computed / Derived Properties ─────────────────────────────────
    @property
    def allowed_origins_list(self) -> List[str]:
        """Returns the parsed allowlisted origins as a clean list of trimmed strings."""
        if isinstance(self.allowed_origins, list):
            return [o.strip() for o in self.allowed_origins if o.strip()]
        return [o.strip() for o in str(self.allowed_origins).split(",") if o.strip()]

    @property
    def effective_data_dir(self) -> Path:
        """Returns the authoritative path resolved via PathService."""
        override = self.fusion_data_dir or self.fusion_storage_dir
        return get_path_service(override).root

    @property
    def effective_openai_enabled(self) -> bool:
        """Evaluates whether OpenAI is explicitly enabled across primary and alias settings."""
        if self.fusion_use_openai is not None:
            return self.fusion_use_openai
        return self.openai_enabled

    @property
    def effective_openai_api_key(self) -> Optional[str]:
        """Resolves OpenAI API key across standard and prefixed environment variable names."""
        return (self.fusion_openai_api_key or self.openai_api_key or "").strip() or None

    @property
    def effective_gemini_api_key(self) -> Optional[str]:
        """Resolves Google Gemini API key across standard and prefixed environment variable names."""
        return (self.fusion_gemini_api_key or self.gemini_api_key or "").strip() or None

    @property
    def effective_gemini_model(self) -> str:
        """Resolves target Google Gemini model identifier."""
        return (self.fusion_gemini_model or self.gemini_model or "gemini-2.5-flash").strip()

    @property
    def effective_groq_api_key(self) -> Optional[str]:
        """Resolves Groq API key independently, falling back to legacy shared OpenAI env only for gsk_ keys."""
        direct = (self.fusion_groq_api_key or self.groq_api_key or "").strip()
        if direct:
            return direct
        legacy = self.effective_openai_api_key or ""
        if legacy.startswith("gsk_") or "groq.com" in (self.openai_base_url or "").lower():
            return legacy or None
        return None

    @property
    def effective_groq_model(self) -> str:
        """Resolves target Groq model identifier."""
        explicit = (self.fusion_groq_model or self.groq_model or "").strip()
        if explicit and explicit != "openai/gpt-oss-20b":
            return explicit
        if "groq.com" in (self.openai_base_url or "").lower() and self.openai_model and self.openai_model != "gpt-4o-mini":
            return self.openai_model.strip()
        return explicit or "openai/gpt-oss-20b"

    @property
    def auth_secret(self) -> str:
        """
        Returns the persistent cryptographic HMAC signing key.
        Guarantees existing secret files are never replaced on startup.
        """
        secret_file = get_path_service(self.fusion_data_dir or self.fusion_storage_dir).secret_file
        secret_val, _ = load_or_create_secret(secret_file, env_override=self.fusion_auth_secret)
        return secret_val

    def validate_for_startup(self) -> List[str]:
        """
        Runs comprehensive startup validation and returns actionable error/warning messages.
        Ensures strict compliance before starting HTTP and WebSocket listeners.
        """
        errors = []

        # Production security validation
        if self.environment == "production":
            if self.local_guest_mode:
                errors.append(
                    "CRITICAL: FUSION_LOCAL_GUEST_MODE must be set to 'false' in production environments."
                )
            if not self.fusion_auth_secret:
                # In production, explicit FUSION_AUTH_SECRET must be supplied
                secret_file = self.effective_data_dir / ".fusion_secret"
                if not secret_file.exists():
                    errors.append(
                        "CRITICAL: Production requires an explicit FUSION_AUTH_SECRET environment variable or persisted secret."
                    )
            # Allowed origins must not contain wildcard in production
            if "*" in self.allowed_origins_list:
                errors.append("CRITICAL: Wildcard '*' is strictly prohibited in FUSION_ALLOWED_ORIGINS in production.")

        # Storage directory validation
        try:
            dpath = self.effective_data_dir
            if not dpath.exists():
                dpath.mkdir(parents=True, exist_ok=True)
            test_file = dpath / ".write_test"
            test_file.write_text("ok", encoding="utf-8")
            test_file.unlink()
        except Exception as exc:
            errors.append(f"Storage directory '{self.effective_data_dir}' is not writable: {exc}")

        return errors


# ── Global Settings Singleton & Factory ──────────────────────────────
_current_settings: Optional[AppSettings] = None


def get_settings() -> AppSettings:
    """Returns the cached global AppSettings instance, loading it on first call."""
    global _current_settings
    if _current_settings is None:
        _current_settings = AppSettings()
    return _current_settings


def reset_settings_cache() -> None:
    """Resets the cached AppSettings instance (used in tests for environment overrides)."""
    global _current_settings
    _current_settings = None
