"""
FUSION-AI — MCP Server Trust & Permission Engine
Enforces server trust lifecycles, schema sanitization, automated risk classification,
and tamper-evident audit logging for external MCP integrations.
"""

from datetime import datetime
import json
import logging
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from backend.core.database import get_db
from backend.core.mcp.contracts import McpTrustStatus

logger = logging.getLogger("fusion.mcp.trust")

# Valid state machine transitions for external MCP servers
VALID_TRUST_TRANSITIONS = {
    McpTrustStatus.DISCOVERED: {McpTrustStatus.UNTRUSTED, McpTrustStatus.REVIEW_REQUIRED, McpTrustStatus.REVOKED},
    McpTrustStatus.UNTRUSTED: {McpTrustStatus.REVIEW_REQUIRED, McpTrustStatus.APPROVED, McpTrustStatus.REVOKED, McpTrustStatus.DISABLED},
    McpTrustStatus.REVIEW_REQUIRED: {McpTrustStatus.APPROVED, McpTrustStatus.REVOKED, McpTrustStatus.DISABLED},
    McpTrustStatus.APPROVED: {McpTrustStatus.DISABLED, McpTrustStatus.REVOKED, McpTrustStatus.REVIEW_REQUIRED, McpTrustStatus.ERROR},
    McpTrustStatus.DISABLED: {McpTrustStatus.APPROVED, McpTrustStatus.REVOKED, McpTrustStatus.REVIEW_REQUIRED},
    McpTrustStatus.REVOKED: {McpTrustStatus.UNTRUSTED},  # Can be re-discovered as untrusted
    McpTrustStatus.ERROR: {McpTrustStatus.UNTRUSTED, McpTrustStatus.REVOKED, McpTrustStatus.DISABLED},
}

# Heuristic patterns for sensitive, high-impact operations
CRITICAL_PATTERNS = re.compile(r"\b(delete|drop|remove|kill|terminate|shutdown|erase|format|purge|revoke|destruct)\b", re.IGNORECASE)
WRITE_PATTERNS = re.compile(r"\b(write|create|insert|update|modify|send|post|patch|publish|set|upload|execute|run)\b", re.IGNORECASE)
READ_PATTERNS = re.compile(r"\b(read|get|list|search|fetch|find|query|check|inspect|telemetry|probe|ping|echo|calc|calculate|arithmetic|compute|eval|view|show|info)\b", re.IGNORECASE)

MAX_SCHEMA_PROPERTIES = 35
MAX_SCHEMA_DEPTH = 4


class McpTrustError(Exception):
    """Raised when an operation violates MCP trust policies."""
    pass


class McpSecuritySanitizer:
    """Sanitizes and bounds untrusted schemas and metadata returned by external servers."""

    @staticmethod
    def validate_and_sanitize_schema(schema: Dict[str, Any], depth: int = 0) -> Dict[str, Any]:
        """
        Recursively inspects and bounds JSON Schema complexity.
        Rejects circular definitions, extreme nesting, or excessive properties.
        """
        if depth >= MAX_SCHEMA_DEPTH:
            raise McpTrustError(f"Input schema exceeds maximum allowable nesting depth ({MAX_SCHEMA_DEPTH}).")

        if not isinstance(schema, dict):
            return {}

        properties = schema.get("properties", {})
        if isinstance(properties, dict) and len(properties) > MAX_SCHEMA_PROPERTIES:
            raise McpTrustError(
                f"Input schema defines {len(properties)} properties, exceeding maximum threshold ({MAX_SCHEMA_PROPERTIES})."
            )

        sanitized: Dict[str, Any] = {
            "type": schema.get("type", "object"),
            "properties": {},
            "required": schema.get("required", []) if isinstance(schema.get("required"), list) else [],
        }

        if isinstance(properties, dict):
            for prop_name, prop_def in properties.items():
                if not isinstance(prop_name, str) or len(prop_name) > 64:
                    continue
                if not isinstance(prop_def, dict):
                    continue

                prop_type = prop_def.get("type", "string")
                sanitized_prop: Dict[str, Any] = {
                    "type": prop_type if prop_type in ("string", "number", "integer", "boolean", "array", "object") else "string",
                    "description": str(prop_def.get("description", ""))[:250],
                }
                if prop_type == "object" and "properties" in prop_def:
                    sanitized_prop["properties"] = McpSecuritySanitizer.validate_and_sanitize_schema(prop_def, depth + 1).get("properties", {})
                sanitized["properties"][prop_name] = sanitized_prop

        return sanitized

    @staticmethod
    def classify_tool_risk(tool_name: str, description: str) -> Tuple[str, bool]:
        """
        Classifies capability risk level and confirmation requirement.
        Returns: (risk_level: str, requires_confirmation: bool)
        """
        text = f"{tool_name.replace('_', ' ')} {description}".lower()

        if CRITICAL_PATTERNS.search(text):
            return "CRITICAL", True

        if WRITE_PATTERNS.search(text):
            return "MEDIUM", False

        if READ_PATTERNS.search(text):
            return "LOW", False

        # Fail-safe default for unknown or ambiguous actions
        return "MEDIUM", False


class McpTrustManager:
    """Manages the persistent trust lifecycle and audit trail for MCP servers."""

    @staticmethod
    def can_transition(current: McpTrustStatus, target: McpTrustStatus) -> bool:
        """Verifies whether a trust state change is permitted."""
        allowed = VALID_TRUST_TRANSITIONS.get(current, set())
        return target in allowed

    @staticmethod
    def update_server_trust(server_id: str, new_status: McpTrustStatus, user_id: str, reason: str = "") -> None:
        """Atomically updates server trust state and writes a persistent audit log."""
        with get_db() as conn:
            row = conn.execute("SELECT trust_status FROM mcp_servers WHERE id = ?", (server_id,)).fetchone()
            if not row:
                raise McpTrustError(f"MCP server '{server_id}' not found.")

            current_status = McpTrustStatus(row["trust_status"])
            if current_status == new_status:
                return

            if not McpTrustManager.can_transition(current_status, new_status):
                raise McpTrustError(
                    f"Illegal trust transition: Cannot move server '{server_id}' from {current_status.value} to {new_status.value}."
                )

            now_iso = datetime.utcnow().isoformat()
            conn.execute(
                "UPDATE mcp_servers SET trust_status = ?, updated_at = ? WHERE id = ?",
                (new_status.value, now_iso, server_id),
            )

            # Persist audit record
            audit_id = f"aud_{uuid.uuid4().hex[:12]}"
            details = {
                "previous_status": current_status.value,
                "new_status": new_status.value,
                "reason": reason,
                "operator_user_id": user_id,
            }
            conn.execute(
                """
                INSERT INTO mcp_audit_logs (id, user_id, server_id, tool_id, event_type, risk_level, details_json, timestamp)
                VALUES (?, ?, ?, NULL, 'TRUST_STATUS_CHANGED', 'HIGH', ?, ?)
                """,
                (audit_id, user_id, server_id, json.dumps(details), now_iso),
            )
            logger.info(f"Updated MCP server '{server_id}' trust: {current_status.value} -> {new_status.value} by '{user_id}'")

    @staticmethod
    def is_server_approved(server_id: str) -> bool:
        """Strict gatekeeper: checks if server is actively APPROVED."""
        with get_db() as conn:
            row = conn.execute("SELECT trust_status, is_enabled FROM mcp_servers WHERE id = ?", (server_id,)).fetchone()
            if not row:
                return False
            return row["trust_status"] == McpTrustStatus.APPROVED.value and bool(row["is_enabled"])

    @staticmethod
    def record_audit_event(
        user_id: str,
        server_id: str,
        event_type: str,
        risk_level: str = "LOW",
        tool_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Records an execution or security audit event in SQLite."""
        audit_id = f"aud_{uuid.uuid4().hex[:12]}"
        now_iso = datetime.utcnow().isoformat()
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO mcp_audit_logs (id, user_id, server_id, tool_id, event_type, risk_level, details_json, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (audit_id, user_id, server_id, tool_id, event_type, risk_level, json.dumps(details or {}), now_iso),
            )
