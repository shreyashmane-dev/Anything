"""
FUSION-AI — Multilingual Wake-Word Keyword Spotter (Phase 9)
Evaluates incoming speech transcriptions and acoustic streams for registered wake phrases:
English ('Hey Fusion'), Marathi ('हॅलो फ्युजन'), and Hindi ('हेलो फ्यूजन').
"""

import re
from typing import Any, Dict, List, Optional

from backend.core.voice.base import BaseWakeWordProvider
from backend.core.voice.contracts import WakeWordProviderType, WakeWordStatus


class KeywordSpotterWakeWordProvider(BaseWakeWordProvider):
    """Multilingual keyword spotting engine for hands-free assistant activation."""

    REGISTERED_PATTERNS = {
        "en": [
            r"\b(?:hey|ok|okay)?\s*(?:rise|arise)\b",
            r"\b(?:hey|hello|ok|okay)?\s*fusion\b",
        ],
        "mr": [
            r"\b(?:राइज|राइज़)\b",
            r"\b(?:हॅलो|हे|ऐका)?\s*फ्युजन\b",
            r"\b(?:हॅलो|हे|ऐका)?\s*फ्यूजन\b",
        ],
        "hi": [
            r"\b(?:राइज|राइज़)\b",
            r"\b(?:हेलो|हे|सुनो)?\s*फ्यूजन\b",
            r"\b(?:हेलो|हे|सुनो)?\s*फ्युजन\b",
        ],
    }

    ALL_WAKE_WORDS = [
        "Rise", "Hey Rise", "Arise",
        "Hey Fusion", "Hello Fusion", "Fusion",
        "हॅलो फ्युजन", "हे फ्युजन", "फ्युजन",
        "हेलो फ्यूजन", "हे फ्यूजन", "फ्यूजन",
    ]

    def __init__(self, enabled: bool = False, sensitivity: float = 0.5):
        self._enabled = enabled
        self._sensitivity = sensitivity

    @property
    def provider_type(self) -> WakeWordProviderType:
        return WakeWordProviderType.KEYWORD_SPOTTER

    def is_available(self) -> bool:
        return True

    def get_status(self) -> WakeWordStatus:
        return WakeWordStatus(
            supported=True,
            available=True,
            enabled=self._enabled,
            provider=self.provider_type.value,
            detection_mode="transcript_based",
            continuous_acoustic=False,
            fallback_modes=["transcript_based", "vad_fallback", "ptt"],
            notes="Transcript-based keyword spotting on incoming speech text; no continuous acoustic wake model installed.",
            wake_words=self.ALL_WAKE_WORDS,
            sensitivity=self._sensitivity,
        )

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled

    def detect(self, text_or_transcript: str, language: str = "en") -> Optional[Dict[str, Any]]:
        """
        Scans input for wake patterns.
        If triggered, returns dict with matched keyword and remaining directive text.
        """
        if not self._enabled:
            return None

        clean_text = (text_or_transcript or "").strip()
        if not clean_text:
            return None

        lang = language.lower()
        patterns = self.REGISTERED_PATTERNS.get(lang, self.REGISTERED_PATTERNS["en"])

        for pat in patterns:
            match = re.search(pat, clean_text, re.IGNORECASE)
            if match:
                matched_kw = match.group(0).strip()
                # Extract text after the wake keyword
                remainder = clean_text[match.end():].strip()
                # Clean leading punctuation
                remainder = re.sub(r"^[,:;!?\-]+", "", remainder).strip()
                return {
                    "triggered": True,
                    "wake_word": matched_kw,
                    "language": lang,
                    "remaining_directive": remainder,
                    "has_directive": len(remainder) > 0,
                }

        # Check global fallback pattern across languages
        for lang_key, pats in self.REGISTERED_PATTERNS.items():
            if lang_key == lang:
                continue
            for pat in pats:
                match = re.search(pat, clean_text, re.IGNORECASE)
                if match:
                    matched_kw = match.group(0).strip()
                    remainder = clean_text[match.end():].strip()
                    remainder = re.sub(r"^[,:;!?\-]+", "", remainder).strip()
                    return {
                        "triggered": True,
                        "wake_word": matched_kw,
                        "language": lang_key,
                        "remaining_directive": remainder,
                        "has_directive": len(remainder) > 0,
                    }

        return None
