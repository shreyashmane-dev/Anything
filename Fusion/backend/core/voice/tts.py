"""
FUSION-AI — Text-to-Speech (TTS) Subsystem
Supports bilingual speech synthesis: English (en-US) and Marathi (mr-IN).
Engines: Windows SAPI5 (pyttsx3 for offline English), gTTS for fluent Marathi,
and edge-tts neural voices.
"""

from io import BytesIO
from typing import Any, Dict, Optional
import os
import tempfile


class TextToSpeechManager:
    """Manages trilingual speech synthesis for English, Marathi, and Hindi."""

    supported_languages = ["en", "mr", "hi"]

    def __init__(self, default_engine: str = "auto"):
        self.default_engine = default_engine

    def synthesize(self, text: str, language: str = "en") -> Dict[str, Any]:
        """
        Synthesizes text into audio bytes in English or Marathi.
        Returns dictionary with audio bytes and mime type.
        """
        if not text.strip():
            return {"success": False, "audio_bytes": b"", "error": "EMPTY_TEXT"}

        lang = language.lower()
        has_devanagari = any("\u0900" <= char <= "\u097F" for char in text)

        # Distinguish Hindi vs Marathi
        is_hindi = lang == "hi" or (
            has_devanagari and any(w in text for w in ("है", "नहीं", "करो", "करें", "खोलो", "दिखाओ", "दीजिए", "हुआ", "करने", "तुम्हारा", "मेरा", "कल", "याद", "बताओ", "चाहिए"))
        )
        is_marathi = lang == "mr" or (
            has_devanagari and not is_hindi
        )

        # ── Hindi Synthesis: gTTS (lang='hi') ─────────────────────────
        if is_hindi:
            try:
                from gtts import gTTS

                tts = gTTS(text=text, lang="hi", slow=False)
                buf = BytesIO()
                tts.write_to_fp(buf)
                buf.seek(0)
                return {
                    "success": True,
                    "audio_bytes": buf.read(),
                    "mime_type": "audio/mpeg",
                    "engine": "gTTS_hi",
                    "language": "hi",
                }
            except Exception:
                pass

        # ── Marathi Synthesis: gTTS (lang='mr') ─────────────────────
        if is_marathi:
            try:
                from gtts import gTTS

                tts = gTTS(text=text, lang="mr", slow=False)
                buf = BytesIO()
                tts.write_to_fp(buf)
                buf.seek(0)
                return {
                    "success": True,
                    "audio_bytes": buf.read(),
                    "mime_type": "audio/mpeg",
                    "engine": "gTTS_mr",
                    "language": "mr",
                }
            except Exception as gtts_err:
                pass  # Fall through to edge or offline

        # ── English Synthesis: pyttsx3 SAPI5 (offline) ──────────────
        try:
            import pyttsx3

            engine = pyttsx3.init()
            engine.setProperty("rate", 175)
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = tmp.name

            try:
                engine.save_to_file(text, tmp_path)
                engine.runAndWait()
                with open(tmp_path, "rb") as f:
                    audio_bytes = f.read()
                return {
                    "success": True,
                    "audio_bytes": audio_bytes,
                    "mime_type": "audio/wav",
                    "engine": "sapi5_pyttsx3",
                    "language": "en",
                }
            finally:
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
        except Exception:
            pass

        # ── Fallback: gTTS for English ──────────────────────────────
        try:
            from gtts import gTTS

            tts = gTTS(text=text, lang="en", slow=False)
            buf = BytesIO()
            tts.write_to_fp(buf)
            buf.seek(0)
            return {
                "success": True,
                "audio_bytes": buf.read(),
                "mime_type": "audio/mpeg",
                "engine": "gTTS_en",
                "language": "en",
            }
        except Exception as exc:
            return {
                "success": False,
                "audio_bytes": b"",
                "error": str(exc),
                "language": "mr" if is_marathi else "en",
            }

