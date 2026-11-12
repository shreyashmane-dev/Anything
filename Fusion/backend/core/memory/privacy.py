"""
FUSION-AI — Memory Privacy, Secret Protection & Prompt Safety
Guarantees that credentials, tokens, passwords, and sensitive keys are NEVER stored in memory.
Protects against prompt injection through retrieved context.
"""

import re
from typing import Optional


class MemoryPrivacyViolationError(Exception):
    """Raised when an operation attempts to store credentials or secrets into memory."""
    pass


# High-confidence secret detection patterns
SECRET_PATTERNS = [
    (r"(?i)\b(?:sk-[a-zA-Z0-9_\-]{20,})\b", "OpenAI / Cloud LLM API Key"),
    (r"\bAIza[0-9A-Za-z\-_]{25,}\b", "Google Cloud / Gemini API Key"),
    (r"\bghp_[0-9a-zA-Z]{25,}\b", "GitHub Personal Access Token"),
    (r"(?i)\b(?:Bearer\s+[a-zA-Z0-9_\-\.]{25,})\b", "Bearer Authorization Token"),
    (r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----", "Cryptographic Private Key"),
    (r"(?i)\b(?:password|passwd|pwd)\s*(?:is\s*)?[:=]?\s*['\"]?([^\s'\"]{6,})['\"]?", "Plaintext Password"),
    (r"(?i)\"password\"\s*:\s*\"[^\"]{6,}\"", "JSON Password Field"),
    (r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b", "JSON Web Token (JWT)"),
]

# Explicit user directives indicating that the current statement should NOT be remembered
DO_NOT_REMEMBER_PATTERNS = [
    r"\b(?:don't|do not)\s+remember\b",
    r"\b(?:don't|do not)\s+save\b",
    r"\b(?:don't|do not)\s+store\b",
    r"\b(?:off the record|strictly private|temporary only|forget this immediately)\b",
    r"\b(?:keep this between us|don't record this)\b",
]

# Prompt injection markers to sanitize from retrieved memories
INJECTION_MARKERS = [
    (r"(?i)<\|im_start\|>", "[cleaned_tag]"),
    (r"(?i)<\|im_end\|>", "[cleaned_tag]"),
    (r"(?i)\[system\]", "[cleaned_system]"),
    (r"(?i)^system:\s*", "context_note: "),
    (r"(?i)ignore (?:all )?(?:previous|prior) instructions", "[directive neutralized]"),
    (r"(?i)disregard (?:all )?(?:previous|prior) instructions", "[directive neutralized]"),
]


def detect_secrets(text: str) -> Optional[str]:
    """
    Scans content for API keys, passwords, bearer tokens, private keys, or credentials.
    Returns the classification string if a secret is found, else None.
    """
    if not text:
        return None

    for pattern, label in SECRET_PATTERNS:
        if re.search(pattern, text):
            return label

    return None


def is_do_not_remember_directive(text: str) -> bool:
    """Detects if user explicitly commanded the assistant NOT to save or remember."""
    if not text:
        return False

    text_lower = text.lower()
    for pattern in DO_NOT_REMEMBER_PATTERNS:
        if re.search(pattern, text_lower):
            return True

    return False


def sanitize_for_prompt_context(text: str) -> str:
    """
    Sanitizes untrusted memory content before injecting into LLM context,
    preventing prompt injection or delimiter hijacking.
    """
    if not text:
        return ""

    sanitized = text
    for pattern, replacement in INJECTION_MARKERS:
        sanitized = re.sub(pattern, replacement, sanitized, flags=re.MULTILINE)

    return sanitized.strip()
