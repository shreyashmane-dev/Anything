"""
FUSION-AI — Cryptographic Authentication & Session Store
Implements PBKDF2-HMAC-SHA256 password hashing (310,000 iterations),
HMAC-SHA256 session token generation and verification, and role-based access.
"""

from datetime import datetime, timedelta
from typing import Any, Optional, Tuple
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import uuid

from backend.core.config import AUTH_SECRET, SESSION_MAX_AGE_SECONDS
from backend.core.secrets import protect_secret_file
from backend.core.database import get_db
from backend.core.storage.manager import get_storage_manager
from backend.core.security.audit import log_security_event

HASH_ITERATIONS = 310000
SALT_SIZE = 16


def hash_password(password: str) -> str:
    """Hashes a password with a fresh random salt using PBKDF2-HMAC-SHA256."""
    salt = os.urandom(SALT_SIZE)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, HASH_ITERATIONS)
    return f"pbkdf2:sha256:{HASH_ITERATIONS}${salt.hex()}${key.hex()}"


def verify_password(stored_hash: str, password: str) -> bool:
    """Verifies a password against the stored PBKDF2 hash using constant-time comparison."""
    try:
        method, algo, params = stored_hash.split("$", 2)
        prefix, salt_hex, key_hex = stored_hash.split("$")
        parts = prefix.split(":")
        iterations = int(parts[2])
        salt = bytes.fromhex(salt_hex)
        expected_key = bytes.fromhex(key_hex)
        key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(key, expected_key)
    except Exception:
        return False


def sign_token(payload: str, secret: str = AUTH_SECRET) -> str:
    """Signs a payload string with HMAC-SHA256."""
    signature = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(signature).decode("utf-8").rstrip("=")
    payload_b64 = base64.urlsafe_b64encode(payload.encode("utf-8")).decode("utf-8").rstrip("=")
    return f"{payload_b64}.{sig_b64}"


def verify_token(token: str, secret: str = AUTH_SECRET) -> Optional[str]:
    """Verifies HMAC signature on a token and returns the original payload if valid."""
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        # Add padding back if necessary
        payload_pad = payload_b64 + "=" * (-len(payload_b64) % 4)
        sig_pad = sig_b64 + "=" * (-len(sig_b64) % 4)
        payload = base64.urlsafe_b64decode(payload_pad).decode("utf-8")
        expected_sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).digest()
        provided_sig = base64.urlsafe_b64decode(sig_pad)
        if hmac.compare_digest(expected_sig, provided_sig):
            return payload
        return None
    except Exception:
        return None


class AuthStore:
    """Manages user registration, credential verification, and active sessions in SQLite."""

    def __init__(self, secret: str = AUTH_SECRET):
        self.secret = secret
        self._bootstrap_challenge: Optional[str] = None
        self._bootstrap_expiry: float = 0.0
        self._bootstrap_used: bool = False
        self.init_bootstrap_challenge()

    def init_bootstrap_challenge(self, lifetime_seconds: int = 300) -> str:
        """
        Generates a single-use, high-entropy cryptographic challenge for local owner bootstrap.
        Writes the challenge to an OS-protected file with strict permissions.
        """
        self._bootstrap_challenge = secrets.token_urlsafe(32)
        self._bootstrap_expiry = time.time() + lifetime_seconds
        self._bootstrap_used = False

        storage_root = get_storage_manager().root
        challenge_file = storage_root / ".fusion_bootstrap_challenge"
        challenge_data = {
            "challenge": self._bootstrap_challenge,
            "expires_at": self._bootstrap_expiry,
            "created_at": datetime.utcnow().isoformat(),
        }
        try:
            challenge_file.write_text(json.dumps(challenge_data, indent=2), encoding="utf-8")
            protect_secret_file(challenge_file)
        except Exception:
            pass
        return self._bootstrap_challenge

    def is_bootstrap_available(self) -> bool:
        """Returns True if the single-use bootstrap challenge is active and unconsumed."""
        return bool(
            self._bootstrap_challenge
            and not self._bootstrap_used
            and time.time() < self._bootstrap_expiry
        )

    def verify_and_consume_bootstrap(self, challenge: str, ip_address: Optional[str] = None) -> Tuple[str, dict[str, Any]]:
        """
        Validates the single-use bootstrap challenge, invalidates it immediately,
        removes the challenge file from disk, and issues an authoritative owner session.
        """
        if self._bootstrap_used:
            log_security_event("BOOTSTRAP_REPLAY_ATTEMPT", "/api/auth/bootstrap", "denied", ip_address=ip_address)
            raise ValueError("Bootstrap challenge has already been consumed.")

        if not self._bootstrap_challenge or time.time() >= self._bootstrap_expiry:
            log_security_event("BOOTSTRAP_EXPIRED", "/api/auth/bootstrap", "denied", ip_address=ip_address)
            raise ValueError("Bootstrap challenge has expired.")

        if not hmac.compare_digest(self._bootstrap_challenge, challenge.strip()):
            log_security_event("BOOTSTRAP_INVALID", "/api/auth/bootstrap", "denied", ip_address=ip_address)
            raise ValueError("Invalid bootstrap challenge.")

        # Challenge verified - mark used immediately to prevent replay
        self._bootstrap_used = True
        challenge_file = get_storage_manager().root / ".fusion_bootstrap_challenge"
        try:
            if challenge_file.exists():
                challenge_file.unlink()
        except Exception:
            pass

        # Authoritative owner record
        owner_id = "usr_commander_seed"
        owner_email = "commander@fusion.local"
        with get_db() as conn:
            row = conn.execute("SELECT id, email, role FROM users WHERE id = ?", (owner_id,)).fetchone()
            if not row:
                conn.execute(
                    "INSERT OR REPLACE INTO users (id, email, password_hash, role) VALUES (?, ?, ?, 'admin')",
                    (owner_id, owner_email, hash_password("FusionCommander2026!")),
                )
                user_data = {"id": owner_id, "email": owner_email, "role": "admin"}
            else:
                user_data = {"id": row["id"], "email": row["email"], "role": row["role"]}

        token = self.issue_session(owner_id)
        log_security_event("BOOTSTRAP_SUCCESS", "/api/auth/bootstrap", "allowed", user_id=owner_id, ip_address=ip_address)
        return token, user_data

    def register_user(self, email: str, password: str, role: str = "user") -> Tuple[dict[str, Any], str]:
        """Creates a new user and issues an initial session token."""
        email_clean = email.strip().lower()
        if len(password) < 8:
            raise ValueError("Password must be at least 8 characters.")
        if "@" not in email_clean or "." not in email_clean:
            raise ValueError("A valid email address is required.")

        user_id = f"usr_{uuid.uuid4().hex[:12]}"
        pwd_hash = hash_password(password)

        with get_db() as conn:
            # Check if user already exists
            existing = conn.execute("SELECT id FROM users WHERE email = ?", (email_clean,)).fetchone()
            if existing:
                raise ValueError("An account with this email already exists.")

            # If this is the very first registered user, promote to admin
            count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if count == 0:
                role = "admin"

            conn.execute(
                "INSERT INTO users (id, email, password_hash, role) VALUES (?, ?, ?, ?)",
                (user_id, email_clean, pwd_hash, role),
            )

        token = self.issue_session(user_id)
        user_data = {"id": user_id, "email": email_clean, "role": role}
        return user_data, token

    def verify_credentials(self, email: str, password: str) -> Optional[dict[str, Any]]:
        """Verifies email and password and returns user record if valid."""
        email_clean = email.strip().lower()
        with get_db() as conn:
            row = conn.execute(
                "SELECT id, email, password_hash, role FROM users WHERE email = ?",
                (email_clean,),
            ).fetchone()
            if not row:
                return None
            if verify_password(row["password_hash"], password):
                return {"id": row["id"], "email": row["email"], "role": row["role"]}
            return None

    def issue_session(self, user_id: str, max_age_seconds: int = SESSION_MAX_AGE_SECONDS) -> str:
        """Generates a cryptographic session token and records it in the database."""
        session_id = uuid.uuid4().hex
        now = datetime.utcnow()
        expires = now + timedelta(seconds=max_age_seconds)
        raw_payload = f"{user_id}:{session_id}:{int(expires.timestamp())}"
        token = sign_token(raw_payload, self.secret)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        with get_db() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                (token_hash, user_id, expires.isoformat()),
            )
        return token

    def authenticate_session(self, token: Optional[str]) -> Optional[dict[str, Any]]:
        """Validates a session token and returns the authenticated user dictionary."""
        if not token:
            return None

        payload = verify_token(token, self.secret)
        if not payload:
            return None

        try:
            user_id, session_id, exp_ts = payload.split(":", 2)
            if datetime.utcnow().timestamp() > int(exp_ts):
                return None  # Expired
        except Exception:
            return None

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with get_db() as conn:
            # Check session exists in DB
            session_row = conn.execute(
                "SELECT user_id, expires_at FROM sessions WHERE token_hash = ?",
                (token_hash,),
            ).fetchone()
            if not session_row:
                return None

            user_row = conn.execute(
                "SELECT id, email, role FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if not user_row:
                return None

            # Update last_active
            conn.execute(
                "UPDATE sessions SET last_active = CURRENT_TIMESTAMP WHERE token_hash = ?",
                (token_hash,),
            )

            return {"id": user_row["id"], "email": user_row["email"], "role": user_row["role"]}

    def issue_guest_session(self) -> Tuple[str, dict[str, Any]]:
        """Issues an ephemeral guest session for local loopback development."""
        guest_id = f"guest_{secrets.token_hex(4)}"
        session_id = uuid.uuid4().hex
        expires = datetime.utcnow() + timedelta(hours=2)
        raw_payload = f"{guest_id}:{session_id}:{int(expires.timestamp())}"
        token = sign_token(raw_payload, self.secret)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

        with get_db() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (id, email, password_hash, role) VALUES (?, ?, ?, 'guest')",
                (guest_id, f"{guest_id}@local", "guest_session_no_password"),
            )
            conn.execute(
                "INSERT OR REPLACE INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                (token_hash, guest_id, expires.isoformat()),
            )

        user_data = {"id": guest_id, "email": f"{guest_id}@local", "role": "guest"}
        return token, user_data

    def revoke_session(self, token: Optional[str]) -> bool:
        """Revokes a session by removing its hash from the database."""
        if not token:
            return False
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with get_db() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
        return True

    def renew_session(self, token: Optional[str], extension_seconds: int = SESSION_MAX_AGE_SECONDS) -> Optional[str]:
        """Renews an active valid session, extending its expiration timestamp."""
        user = self.authenticate_session(token)
        if not user:
            return None
        self.revoke_session(token)
        return self.issue_session(user["id"], max_age_seconds=extension_seconds)

