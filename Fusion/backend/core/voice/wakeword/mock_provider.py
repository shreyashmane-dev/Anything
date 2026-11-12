"""
FUSION-AI — Mock Wake-Word Provider (Phase 9)
Deterministic mock wake-word provider for automated tests and CI.
"""

from typing import Any, Dict, Optional
from backend.core.voice.base import BaseWakeWordProvider
from backend.core.voice.contracts import WakeWordProviderType, WakeWordStatus


class MockWakeWordProvider(BaseWakeWordProvider):
    """Deterministic wake-word detector for unit testing."""

    def __init__(self, default_trigger: bool = False):
        self._enabled: bool = False
        self._available: bool = True
        self._default_trigger: bool = default_trigger
        self.detections_checked: list[str] = []

    @property
    def provider_type(self) -> WakeWordProviderType:
        return WakeWordProviderType.MOCK

    def is_available(self) -> bool:
        return self._available

    def set_available(self, available: bool) -> None:
        self._available = available

    def get_status(self) -> WakeWordStatus:
        return WakeWordStatus(
            supported=True,
            available=self._available,
            enabled=self._enabled,
            provider=self.provider_type.value,
            wake_words=["Mock Fusion"],
            sensitivity=0.5,
        )

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled

    def detect(self, text_or_transcript: str, language: str = "en") -> Optional[Dict[str, Any]]:
        self.detections_checked.append(text_or_transcript)
        if not self._enabled:
            return None

        if self._default_trigger or "fusion" in (text_or_transcript or "").lower():
            return {
                "triggered": True,
                "wake_word": "mock fusion",
                "language": language,
                "remaining_directive": (text_or_transcript or "").replace("fusion", "").strip(),
                "has_directive": True,
            }
        return None
