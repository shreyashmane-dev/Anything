"""
FUSION-AI — Voice Subsystem API Router (Phase 9)
Provides REST endpoints for:
- Observable provider discovery & configuration
- Speech-to-Text transcription with audio validation
- Text-to-Speech audio streaming & base64 synthesis
- End-to-end voice directive execution with orchestrator & confirmation integration
- Wake-word status & activation controls
- User-isolated voice interaction audit history
"""

import base64
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile

from backend.api.auth import get_current_user, validate_origin
from backend.api.contracts import (
    TTSRequest,
    VoiceCommandRequest,
    WakeWordToggleRequest,
)
from backend.core.voice import get_voice_manager, validate_audio_bytes
from backend.core.voice.tts import TextToSpeechManager

router = APIRouter(prefix="/api/voice", tags=["voice"])
tts_manager = TextToSpeechManager()


@router.get("/config")
async def voice_config():
    """Returns live observable provider configurations, supported languages, and limits."""
    vm = get_voice_manager()
    return vm.get_config()


@router.post("/stt")
async def speech_to_text(
    audio: UploadFile = File(...),
    language: str = Form("en"),
):
    """
    Transcribes uploaded audio file.
    Validates payload format (WAV, MP3, WebM, OGG) and rejects oversized or corrupt buffers.
    """
    vm = get_voice_manager()
    audio_bytes = await audio.read()

    val = validate_audio_bytes(audio_bytes)
    if not val["valid"]:
        raise HTTPException(status_code=400, detail=val["error"])

    result = vm.transcribe(audio_bytes, language=language)
    if not result.success:
        raise HTTPException(status_code=422, detail=result.error or "Transcription failed.")

    return result.model_dump()


@router.post("/tts")
async def text_to_speech(body: TTSRequest):
    """Streams synthesized speech audio as binary response."""
    vm = get_voice_manager()
    result = vm.synthesize(
        body.text,
        language=body.language or "en",
        voice=body.voice,
        rate=body.rate or 1.0,
        pitch=body.pitch or 1.0,
        provider_name=body.provider,
    )
    if not result.success or not result.audio_bytes:
        raise HTTPException(status_code=500, detail=result.error or "TTS Synthesis Failed.")

    return Response(
        content=result.audio_bytes,
        media_type=result.mime_type,
    )


@router.post("/synthesize")
async def voice_synthesize(body: TTSRequest):
    """Synthesizes speech and returns JSON with base64 encoded audio."""
    if hasattr(tts_manager, "synthesize"):
        try:
            dict_or_res = tts_manager.synthesize(
                body.text,
                language=body.language or "en",
                voice=body.voice,
                rate=body.rate or 1.0,
                pitch=body.pitch or 1.0,
                provider_name=body.provider,
            )
            if isinstance(dict_or_res, dict):
                b64 = base64.b64encode(dict_or_res.get("audio_bytes", b"")).decode("utf-8")
                return {
                    "success": dict_or_res.get("success", True),
                    "audio_base64": b64,
                    "mime_type": dict_or_res.get("mime_type", "audio/wav"),
                    "format": dict_or_res.get("format", "wav"),
                    "language": body.language or "en",
                    "provider": dict_or_res.get("provider", "mock"),
                }
        except Exception:
            pass

    vm = get_voice_manager()
    result = vm.synthesize(
        body.text,
        language=body.language or "en",
        voice=body.voice,
        rate=body.rate or 1.0,
        pitch=body.pitch or 1.0,
        provider_name=body.provider,
    )
    if not result.success or not result.audio_bytes:
        return {
            "success": False,
            "audio_base64": "",
            "error": result.error or "TTS Synthesis Failed.",
        }

    b64 = base64.b64encode(result.audio_bytes).decode("utf-8")
    return {
        "success": True,
        "audio_base64": b64,
        "mime_type": result.mime_type,
        "format": result.format,
        "language": result.language,
        "provider": result.provider,
    }


@router.post("/command")
async def execute_voice_command_endpoint(
    request: Request,
    body: VoiceCommandRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """
    Executes an end-to-end voice directive.
    Connects speech through NLP, Intent Resolution, Orchestration, Tool Safety, and TTS.
    Enforces identical confirmation and risk checks as text directives.
    """
    validate_origin(request)
    vm = get_voice_manager()

    audio_bytes = None
    if body.audio_base64:
        try:
            audio_bytes = base64.b64decode(body.audio_base64)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid base64 audio payload.")

        val = validate_audio_bytes(audio_bytes)
        if not val["valid"]:
            raise HTTPException(status_code=400, detail=val["error"])

    final_transcript = (body.transcript or getattr(body, "instruction", None) or "").strip()
    if audio_bytes is None and not final_transcript:
        raise HTTPException(
            status_code=400,
            detail="Either audio_base64 or non-empty transcript must be provided.",
        )

    result = vm.execute_voice_command(
        user_id=user["id"],
        audio_bytes=audio_bytes,
        transcript=final_transcript,
        language=body.language or "en",
        synthesize_response=body.synthesize_response,
    )

    if not result.success:
        raise HTTPException(status_code=422, detail=result.error or "Voice directive execution failed.")

    return result.model_dump()


@router.get("/wakeword/status")
async def get_wakeword_status_endpoint(
    user: dict[str, Any] = Depends(get_current_user),
):
    """Returns real wake-word capability, active status, and registered wake words."""
    vm = get_voice_manager()
    return vm.get_wakeword_status().model_dump()


@router.post("/wakeword/toggle")
async def toggle_wakeword_endpoint(
    request: Request,
    body: WakeWordToggleRequest,
    user: dict[str, Any] = Depends(get_current_user),
):
    """Configures hands-free wake-word listening on or off."""
    validate_origin(request)
    vm = get_voice_manager()
    updated = vm.set_wakeword_enabled(body.enabled)
    return updated.model_dump()


@router.get("/history")
async def get_voice_history_endpoint(
    user: dict[str, Any] = Depends(get_current_user),
):
    """Retrieves user-isolated voice interaction audit history."""
    vm = get_voice_manager()
    history = vm.get_interaction_history(user["id"])
    return {
        "success": True,
        "total": len(history),
        "history": history,
    }
