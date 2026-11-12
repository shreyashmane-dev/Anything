"""
FUSION-AI — Cryptographically Tamper-Evident Audit Logger
Implements HMAC-SHA256 hash-chaining for all security events.
Detects any manual modification, deletion, or injection of records.
"""

from typing import Any, Dict, Optional, Tuple
import hashlib
import hmac
import json

from backend.core.config import AUTH_SECRET
from backend.core.database import get_db

GENESIS_HASH = "0" * 64


def compute_entry_hash(
    prev_hash: str,
    user_id: Optional[str],
    action: str,
    resource: str,
    status: str,
    ip_address: Optional[str],
    details_str: Optional[str],
    secret: str = AUTH_SECRET,
) -> str:
    """Computes an HMAC-SHA256 signature linking this record to the previous one."""
    data_payload = f"{prev_hash}|{user_id or ''}|{action}|{resource}|{status}|{ip_address or ''}|{details_str or ''}"
    return hmac.new(secret.encode("utf-8"), data_payload.encode("utf-8"), hashlib.sha256).hexdigest()


def log_security_event(
    action: str,
    resource: str,
    status: str,
    user_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
) -> int:
    """
    Inserts an immutable, cryptographically chained security event.
    Each entry is bound to the hash of the preceding entry.
    """
    details_str = json.dumps(details, sort_keys=True) if details else None

    with get_db() as conn:
        # Fetch the most recent entry hash in the chain
        last_row = conn.execute("SELECT entry_hash FROM audit_logs ORDER BY id DESC LIMIT 1").fetchone()
        prev_hash = last_row["entry_hash"] if (last_row and last_row["entry_hash"]) else GENESIS_HASH

        entry_hash = compute_entry_hash(
            prev_hash=prev_hash,
            user_id=user_id,
            action=action,
            resource=resource,
            status=status,
            ip_address=ip_address,
            details_str=details_str,
        )

        cursor = conn.execute(
            """
            INSERT INTO audit_logs (user_id, action, resource, status, ip_address, details_json, prev_hash, entry_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, action, resource, status, ip_address, details_str, prev_hash, entry_hash),
        )
        return cursor.lastrowid


def verify_audit_log_chain(secret: str = AUTH_SECRET) -> Tuple[bool, Optional[int], str]:
    """
    Validates the entire audit log hash-chain.
    Returns (True, None, "Valid") or (False, tampered_id, "Description").
    """
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM audit_logs ORDER BY id ASC").fetchall()

    if not rows:
        return True, None, "Audit log is empty."

    expected_prev = GENESIS_HASH
    for row in rows:
        # 1. Check prev_hash linkage
        if row["prev_hash"] != expected_prev:
            return False, row["id"], f"Chain linkage broken at ID {row['id']}: expected prev_hash {expected_prev[:12]}..., found {str(row['prev_hash'])[:12]}..."

        # 2. Check entry_hash recalculation
        computed = compute_entry_hash(
            prev_hash=row["prev_hash"],
            user_id=row["user_id"],
            action=row["action"],
            resource=row["resource"],
            status=row["status"],
            ip_address=row["ip_address"],
            details_str=row["details_json"],
            secret=secret,
        )

        if computed != row["entry_hash"]:
            return False, row["id"], f"Tampering detected at ID {row['id']}: stored hash does not match content signature."

        expected_prev = row["entry_hash"]

    return True, None, f"Audit chain verified. All {len(rows)} records are cryptographically intact."
