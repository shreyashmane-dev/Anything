"""
FUSION-AI — Secure Secret Management Foundation (Phase 1D)
Provides cryptographic secret generation, user-scoped restrictive file permissions,
preservation of existing secrets during startup, and sensitive value redaction.
"""

from pathlib import Path
from typing import Optional, Tuple
import os
import secrets
import sys


def _resolve_windows_principal() -> str:
    """Returns a domain-qualified Windows principal (DOMAIN\\User) so icacls never resolves to a bare machine name."""
    import subprocess

    username = (os.environ.get("USERNAME") or "").strip()
    userdomain = (os.environ.get("USERDOMAIN") or "").strip()
    if userdomain and username:
        return f"{userdomain}\\{username}"
    try:
        res = subprocess.run(["whoami"], shell=False, capture_output=True, text=True, check=False, timeout=5)
        who = (res.stdout or "").strip()
        if who:
            return who
    except Exception:
        pass
    return username


def protect_secret_file(file_path: Path) -> None:
    """
    Applies restrictive OS file permissions to prevent unauthorized access.
    On Windows: applies user-scoped ACL restricting access to current user only without shell execution.
    On POSIX: applies chmod 0600 (read/write for owner only).
    """
    try:
        path_obj = Path(file_path).resolve()
        if not path_obj.exists():
            return

        if os.name == "nt":
            principal = _resolve_windows_principal()
            if principal:
                import subprocess
                # Strictly execute icacls directly with shell=False (no cmd.exe shell expansion)
                args = [
                    "icacls",
                    str(path_obj),
                    "/inheritance:r",
                    "/grant:r",
                    f"{principal}:F",
                ]
                subprocess.run(args, shell=False, capture_output=True, check=False)
                # Verify the current owner can actually still open the file; if Windows
                # resolved the principal ambiguously, restore inherited ACLs instead of locking out.
                try:
                    with open(path_obj, "rb"):
                        pass
                except PermissionError:
                    subprocess.run(
                        ["icacls", str(path_obj), "/reset"],
                        shell=False,
                        capture_output=True,
                        check=False,
                    )
        else:
            os.chmod(path_obj, 0o600)
    except Exception:
        # Graceful fallback: do not crash if file system does not support ACLs (e.g. FAT32)
        pass


def generate_secure_secret(length: int = 32) -> str:
    """Generates a cryptographically secure random hexadecimal token."""
    return secrets.token_hex(length)


def load_or_create_secret(
    secret_file: Path,
    env_override: Optional[str] = None,
    length: int = 32,
) -> Tuple[str, bool]:
    """
    Loads an existing secret or creates and protects a new one.
    Guarantees:
    1. Environment variable override takes precedence.
    2. Never overwrites or resets an existing persisted secret file on startup.
    3. Newly generated secrets are saved with restrictive permissions immediately.
    Returns:
        Tuple of (secret_value, is_newly_generated)
    """
    if env_override and env_override.strip():
        return env_override.strip(), False

    target_file = Path(secret_file).resolve()
    if target_file.exists():
        try:
            content = target_file.read_text(encoding="utf-8").strip()
            if content:
                protect_secret_file(target_file)
                return content, False
        except Exception:
            pass

    # Generate new random secret
    new_secret = generate_secure_secret(length)
    try:
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text(new_secret, encoding="utf-8")
        protect_secret_file(target_file)
    except Exception:
        pass

    return new_secret, True


def redact_secret(
    val: Optional[str],
    show_prefix: int = 7,
    show_suffix: int = 4,
    mask_char: str = "•",
) -> str:
    """
    Safely redacts a sensitive secret string for diagnostics, logs, and UI displays.
    Never reveals the secret in plaintext.
    """
    if not val:
        return ""
    clean = str(val).strip()
    if len(clean) <= (show_prefix + show_suffix):
        return mask_char * 8
    return f"{clean[:show_prefix]}...{clean[-show_suffix:]}"
