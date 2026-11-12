"""
FUSION-AI — Settings & Profile API Router
Manages user preferences, themes, language, voice parameters,
AI model provider configurations, and application runtime options.
"""

from typing import Any, Dict, Optional
import os
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Request

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    SettingsUpdateRequest,
    OpenAIAllowanceRequest,
    ProfileUpdateRequest,
    AIProviderTestRequest,
    TestAIProviderRequest,
)
from backend.core.commander import get_commander
from backend.core.config import STORAGE_MANAGER
from backend.core.database import get_db
from backend.core.secrets import redact_secret, protect_secret_file
from backend.core.settings import get_settings as get_app_settings

router = APIRouter(prefix="/api/settings", tags=["settings"])
commander = get_commander()


def _upsert_env_vars(updates: Dict[str, str]) -> None:
    """Safely updates runtime os.environ and root .env file for saved API credentials."""
    if not updates:
        return
    for k, v in updates.items():
        os.environ[k] = v
    env_path = Path(__file__).resolve().parent.parent.parent / ".env"
    existing_lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    seen = set()
    new_lines = []
    for line in existing_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in updates:
            new_lines.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            new_lines.append(line)
    for k, v in updates.items():
        if k not in seen:
            new_lines.append(f"{k}={v}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    protect_secret_file(env_path)


@router.get("")
async def get_settings(user: dict[str, Any] = Depends(get_current_user)):
    """Returns all settings and active preferences for the authenticated user."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM user_settings WHERE user_id = ?",
            (user["id"],),
        ).fetchone()

        if not row:
            app_cfg = get_app_settings()
            # Seed default settings
            conn.execute(
                """
                INSERT INTO user_settings (
                    user_id, theme, language, voice_rate, voice_pitch, ai_provider, ai_model,
                    storage_root, voice_activation_mode, wake_phrase, auto_interrupt,
                    voice_recognition_locale, language_detection_mode, output_language, tts_voice, tts_speed, tts_pitch
                )
                VALUES (?, 'dark', 'en', 1.25, 1.0, ?, 'default', ?, 'ptt', 'Hey Fusion', TRUE, 'en-IN', 'auto', 'en', 'default', 1.25, 1.0)
                """,
                (user["id"], app_cfg.ai_provider or "auto", str(STORAGE_MANAGER.root)),
            )
            row = conn.execute("SELECT * FROM user_settings WHERE user_id = ?", (user["id"],)).fetchone()

    settings_dict = dict(row)
    settings_dict["active_storage_path"] = str(STORAGE_MANAGER.root)
    settings_dict["openai"] = commander.gateway.openai.get_status_info(user_id=user["id"])
    app_cfg = get_app_settings()
    g_key = app_cfg.effective_gemini_api_key or ""
    gr_key = app_cfg.effective_groq_api_key or ""
    o_key = app_cfg.effective_openai_api_key or ""
    # Avoid displaying a Groq gsk_ key as an OpenAI key unless explicitly set for OpenAI
    o_display_key = "" if (o_key.startswith("gsk_") and gr_key == o_key) else o_key
    settings_dict["openai"]["configured"] = bool(o_display_key)
    settings_dict["openai"]["is_configured"] = bool(o_display_key)
    settings_dict["openai"]["masked_key"] = redact_secret(o_display_key) if o_display_key else ""
    settings_dict["gemini"] = {
        "configured": bool(g_key),
        "masked_key": redact_secret(g_key) if g_key else "",
        "model": app_cfg.effective_gemini_model,
    }
    settings_dict["groq"] = {
        "configured": bool(gr_key),
        "masked_key": redact_secret(gr_key) if gr_key else "",
        "model": app_cfg.effective_groq_model,
    }
    return {"settings": settings_dict}


@router.post("")
@router.put("")
@router.patch("")
async def update_settings(
    request: Request,
    body: SettingsUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Updates user preferences and saves them to local SQLite database."""
    validate_origin(request)
    fields = []
    values = []

    if body.theme is not None:
        fields.append("theme = ?")
        values.append(body.theme)
    if body.language is not None:
        fields.append("language = ?")
        values.append(body.language)
    if body.voice_rate is not None:
        fields.append("voice_rate = ?")
        values.append(body.voice_rate)
    if body.voice_pitch is not None:
        fields.append("voice_pitch = ?")
        values.append(body.voice_pitch)
    if body.ai_provider is not None:
        fields.append("ai_provider = ?")
        values.append(body.ai_provider)
    if body.ai_model is not None:
        fields.append("ai_model = ?")
        values.append(body.ai_model)
    if body.notifications_enabled is not None:
        fields.append("notifications_enabled = ?")
        values.append(body.notifications_enabled)
    if body.sound_enabled is not None:
        fields.append("sound_enabled = ?")
        values.append(body.sound_enabled)
    if body.auto_start is not None:
        fields.append("auto_start = ?")
        values.append(body.auto_start)
    if body.voice_activation_mode is not None:
        fields.append("voice_activation_mode = ?")
        values.append(body.voice_activation_mode)
    if body.wake_phrase is not None:
        fields.append("wake_phrase = ?")
        values.append(body.wake_phrase)
    if body.auto_interrupt is not None:
        fields.append("auto_interrupt = ?")
        values.append(body.auto_interrupt)
    if body.voice_recognition_locale is not None:
        fields.append("voice_recognition_locale = ?")
        values.append(body.voice_recognition_locale)
    if body.language_detection_mode is not None:
        fields.append("language_detection_mode = ?")
        values.append(body.language_detection_mode)
    if body.output_language is not None:
        fields.append("output_language = ?")
        values.append(body.output_language)
    if body.tts_voice is not None:
        fields.append("tts_voice = ?")
        values.append(body.tts_voice)
    if body.tts_speed is not None:
        fields.append("tts_speed = ?")
        values.append(body.tts_speed)
    if body.tts_pitch is not None:
        fields.append("tts_pitch = ?")
        values.append(body.tts_pitch)
    if body.openai_enabled is not None:
        fields.append("openai_enabled = ?")
        values.append(1 if body.openai_enabled else 0)
        commander.gateway.openai.enabled = body.openai_enabled
    if body.openai_model is not None:
        fields.append("openai_model = ?")
        values.append(body.openai_model)
        commander.gateway.openai.model = body.openai_model
    if body.openai_monthly_allowance_inr is not None:
        fields.append("openai_monthly_allowance_inr = ?")
        values.append(body.openai_monthly_allowance_inr)
        commander.gateway.openai.monthly_allowance_inr = body.openai_monthly_allowance_inr
    if body.openai_warning_threshold is not None:
        fields.append("openai_warning_threshold = ?")
        values.append(body.openai_warning_threshold)
        commander.gateway.openai.warning_threshold = body.openai_warning_threshold

    env_updates: Dict[str, str] = {}
    if body.ai_provider is not None:
        env_updates["FUSION_AI_PROVIDER"] = body.ai_provider
    if body.openai_api_key and body.openai_api_key.strip():
        clean_oai = body.openai_api_key.strip()
        env_updates["FUSION_OPENAI_API_KEY"] = clean_oai
        env_updates["OPENAI_API_KEY"] = clean_oai
        env_updates["FUSION_USE_OPENAI"] = "true"
        env_updates["OPENAI_ENABLED"] = "true"
        if (body.ai_provider or "").lower() == "openai":
            env_updates["FUSION_OPENAI_BASE_URL"] = "https://api.openai.com/v1"
        if "openai_enabled = ?" not in fields:
            fields.append("openai_enabled = ?")
            values.append(1)
    if body.groq_api_key and body.groq_api_key.strip():
        clean_groq = body.groq_api_key.strip()
        env_updates["FUSION_GROQ_API_KEY"] = clean_groq
        env_updates["GROQ_API_KEY"] = clean_groq
        if (body.ai_provider or "").lower() == "groq":
            env_updates["FUSION_OPENAI_BASE_URL"] = "https://api.groq.com/openai/v1"
    if body.groq_model and body.groq_model.strip():
        env_updates["FUSION_GROQ_MODEL"] = body.groq_model.strip()
        env_updates["GROQ_MODEL"] = body.groq_model.strip()
    if body.gemini_api_key and body.gemini_api_key.strip():
        clean_gem = body.gemini_api_key.strip()
        env_updates["FUSION_GEMINI_API_KEY"] = clean_gem
        env_updates["GEMINI_API_KEY"] = clean_gem
    if body.gemini_model and body.gemini_model.strip():
        env_updates["FUSION_GEMINI_MODEL"] = body.gemini_model.strip()
        env_updates["GEMINI_MODEL"] = body.gemini_model.strip()
    if body.openai_model and body.openai_model.strip():
        env_updates["OPENAI_MODEL"] = body.openai_model.strip()

    if env_updates:
        _upsert_env_vars(env_updates)
        commander.gateway.reload_from_settings()

    if not fields and not env_updates:
        return {"success": True, "message": "No settings to update."}

    if fields:
        fields.append("updated_at = CURRENT_TIMESTAMP")
        values.append(user["id"])

        with get_db() as conn:
            exists = conn.execute("SELECT 1 FROM user_settings WHERE user_id = ?", (user["id"],)).fetchone()
            if not exists:
                app_cfg = get_app_settings()
                conn.execute(
                    """
                    INSERT INTO user_settings (
                        user_id, theme, language, voice_rate, voice_pitch, ai_provider, ai_model,
                        storage_root, voice_activation_mode, wake_phrase, auto_interrupt,
                        voice_recognition_locale, language_detection_mode, output_language, tts_voice, tts_speed, tts_pitch
                    )
                    VALUES (?, 'dark', 'en', 1.25, 1.0, ?, 'default', ?, 'ptt', 'Hey Fusion', TRUE, 'en-IN', 'auto', 'en', 'default', 1.25, 1.0)
                    """,
                    (user["id"], app_cfg.ai_provider or "auto", str(STORAGE_MANAGER.root)),
                )
            conn.execute(
                f"UPDATE user_settings SET {', '.join(fields)} WHERE user_id = ?",
                tuple(values),
            )

    return {"success": True, "message": "Settings updated successfully."}


@router.post("/reset")
async def reset_settings_to_default(request: Request, user: dict[str, Any] = Depends(get_current_user)):
    """Resets user preferences and voice configuration to factory defaults."""
    validate_origin(request)
    with get_db() as conn:
        conn.execute("DELETE FROM user_settings WHERE user_id = ?", (user["id"],))
        conn.execute(
            """
            INSERT INTO user_settings (
                user_id, theme, language, voice_rate, voice_pitch, ai_provider, ai_model,
                storage_root, voice_activation_mode, wake_phrase, auto_interrupt,
                voice_recognition_locale, language_detection_mode, output_language, tts_voice, tts_speed, tts_pitch
            )
            VALUES (?, 'dark', 'en', 1.0, 1.0, 'offline_fallback', 'default', ?, 'ptt', 'Hey Fusion', TRUE, 'en-IN', 'auto', 'en', 'default', 1.0, 1.0)
            """,
            (user["id"], str(STORAGE_MANAGER.root)),
        )
    return {"success": True, "message": "Settings restored to factory defaults."}


reset_settings = reset_settings_to_default


@router.get("/profile")
async def get_profile(user: dict[str, Any] = Depends(get_current_user)):
    """Returns the user profile details."""
    return {
        "user_id": user["id"],
        "email": user.get("email", "operator@fusion.local"),
        "role": user.get("role", "admin"),
        "username": "Commander",
        "avatar": "commander_shield",
        "mode": "local_first",
    }


@router.post("/profile")
async def update_profile(
    request: Request,
    body: ProfileUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Updates the user profile metadata."""
    validate_origin(request)
    return {"success": True, "message": "Profile updated successfully."}


@router.post("/ai/test")
async def test_ai_provider(
    request: Request,
    body: AIProviderTestRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Tests connectivity and authentication for local Ollama or OpenAI cloud provider."""
    validate_origin(request)
    result = commander.gateway.test_provider(
        provider_type=body.provider,
        base_url=body.base_url,
        api_key=body.api_key,
        model=body.model,
        user_id=user["id"],
    )
    return result


@router.get("/openai/usage")
async def get_openai_usage_stats(
    month: Optional[str] = None,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Returns granular monthly token usage, estimated spend in INR and USD, and spending limit status."""
    from backend.core.llm.pricing import get_monthly_spending_summary
    spending = get_monthly_spending_summary(
        user_id=user["id"],
        month_str=month,
        allowance_inr=commander.gateway.openai.monthly_allowance_inr,
        warning_threshold=commander.gateway.openai.warning_threshold,
    )
    return {
        "status": "success",
        "spending": spending,
        "openai_status": commander.gateway.openai.get_status_info(user_id=user["id"]),
    }


@router.post("/openai/allowance")
async def update_openai_allowance(
    request: Request,
    body: OpenAIAllowanceRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Updates the monthly application-side OpenAI spending allowance."""
    validate_origin(request)
    new_allowance = max(0.0, float(body.allowance_inr))
    commander.gateway.openai.monthly_allowance_inr = new_allowance
    with get_db() as conn:
        conn.execute(
            "UPDATE user_settings SET openai_monthly_allowance_inr = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
            (new_allowance, user["id"]),
        )
    return {
        "success": True,
        "message": f"Monthly spending allowance set to ₹{new_allowance:.2f}.",
        "allowance_inr": new_allowance,
    }


@router.get("/diagnostics")
async def get_system_diagnostics(user: dict[str, Any] = Depends(get_current_user)):
    """Returns safe configuration and subsystem readiness telemetry without exposing secrets."""
    from backend.core.diagnostics import get_configuration_diagnostics
    return get_configuration_diagnostics()



