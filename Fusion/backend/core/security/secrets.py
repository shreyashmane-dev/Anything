"""
Re-export of secret management foundation for backend.core.security namespace.
"""

from backend.core.secrets import (
    protect_secret_file,
    generate_secure_secret,
    load_or_create_secret,
    redact_secret,
)

__all__ = [
    "protect_secret_file",
    "generate_secure_secret",
    "load_or_create_secret",
    "redact_secret",
]
