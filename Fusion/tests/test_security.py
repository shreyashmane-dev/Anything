"""
FUSION-AI — Automated Security & Guardrail Verification Suite
Tests: Path traversal rejection, restricted command execution,
PBKDF2/HMAC authentication, sensitive tool confirmation gates,
and emergency stop interlock.
"""

import sys
import unittest
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.security import (
    AuthStore,
    hash_password,
    verify_password,
    sign_token,
    verify_token,
    validate_sandbox_path,
    validate_executable_name,
    validate_command_string,
    requires_confirmation,
    trigger_emergency_stop,
    reset_emergency_stop,
    is_emergency_stop_active,
    SecurityViolation,
    log_security_event,
)
from backend.core.database import init_db, get_db


class TestSecurityGuardrails(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()

    def setUp(self):
        reset_emergency_stop()

    def test_01_path_traversal_prevention(self):
        """Verifies that attempts to break out of the sandbox directory are blocked."""
        # 1. Direct parent traversal
        with self.assertRaises(SecurityViolation):
            validate_sandbox_path("../../../windows/system32/cmd.exe")

        # 2. Encoded or sneaky traversal
        with self.assertRaises(SecurityViolation):
            validate_sandbox_path("folder/../../sensitive_data.txt")

        # 3. Legitimate path inside sandbox succeeds
        valid_path = validate_sandbox_path("user_notes.txt")
        self.assertTrue(str(valid_path).endswith("user_notes.txt"))

    def test_02_executable_allowlist_enforcement(self):
        """Verifies that only authorized applications can be launched."""
        # Allowed applications succeed
        self.assertEqual(validate_executable_name("notepad"), "notepad.exe")
        self.assertEqual(validate_executable_name("calc.exe"), "calc.exe")

        # Unauthorized or rogue applications raise SecurityViolation
        with self.assertRaises(SecurityViolation):
            validate_executable_name("malware.exe")

        with self.assertRaises(SecurityViolation):
            validate_executable_name("mimikatz.exe")

    def test_03_dangerous_command_string_blocking(self):
        """Verifies that destructive shell commands and disk wipe patterns are blocked."""
        with self.assertRaises(SecurityViolation):
            validate_command_string("format C: /y")

        with self.assertRaises(SecurityViolation):
            validate_command_string("rmdir /s /q C:\\Windows")

        with self.assertRaises(SecurityViolation):
            validate_command_string("powershell -EncodedCommand JABh...")

        # Benign commands pass
        try:
            validate_command_string("echo Hello Fusion")
        except SecurityViolation:
            self.fail("Benign command was incorrectly blocked.")

    def test_04_authentication_and_session_security(self):
        """Verifies PBKDF2 password hashing, HMAC token signature integrity, and session lifecycle."""
        raw_pw = "SuperSecretPassword123!"
        hashed = hash_password(raw_pw)
        self.assertTrue(hashed.startswith("pbkdf2:sha256:310000$"))
        self.assertTrue(verify_password(hashed, raw_pw))
        self.assertFalse(verify_password(hashed, "WrongPassword"))

        # HMAC signing & tampering
        token = sign_token("user_123:session_abc:9999999999")
        self.assertIsNotNone(verify_token(token))

        # Tampered token payload should be rejected
        tampered_token = token[:-4] + "ABCD"
        self.assertIsNone(verify_token(tampered_token))

        # Expired token payload verification
        expired_token = sign_token("user_123:session_abc:1000000000")  # Timestamp in the past
        auth_store = AuthStore()
        self.assertIsNone(auth_store.authenticate_session(expired_token))

        # Single-use bootstrap challenge invalidation
        challenge = auth_store.init_bootstrap_challenge()
        self.assertTrue(auth_store.is_bootstrap_available())
        tok, user = auth_store.verify_and_consume_bootstrap(challenge)
        self.assertEqual(user["role"], "admin")
        self.assertFalse(auth_store.is_bootstrap_available())
        with self.assertRaises(ValueError):
            auth_store.verify_and_consume_bootstrap(challenge)

    def test_05_sensitive_action_confirmation_gate(self):
        """Verifies that critical/destructive tools require explicit confirmation."""
        self.assertTrue(requires_confirmation("delete_user_file"))
        self.assertTrue(requires_confirmation("kill_process"))
        self.assertTrue(requires_confirmation("send_mobile_sms"))
        self.assertTrue(requires_confirmation("make_mobile_call"))

        # Read-only or safe tools do not require confirmation
        self.assertFalse(requires_confirmation("read_user_file"))
        self.assertFalse(requires_confirmation("get_system_stats"))

    def test_06_emergency_stop_interlock(self):
        """Verifies that the emergency stop switch activates and halts operations."""
        self.assertFalse(is_emergency_stop_active())
        trigger_emergency_stop()
        self.assertTrue(is_emergency_stop_active())
        reset_emergency_stop()
        self.assertFalse(is_emergency_stop_active())

    def test_07_immutable_audit_logging(self):
        """Verifies that security events are logged to SQLite."""
        event_id = log_security_event(
            action="TEST_LOGIN",
            resource="/api/auth/login",
            status="allowed",
            user_id="usr_test99",
            ip_address="127.0.0.1",
            details={"test": True},
        )
        self.assertIsInstance(event_id, int)
        with get_db() as conn:
            row = conn.execute("SELECT * FROM audit_logs WHERE id = ?", (event_id,)).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["action"], "TEST_LOGIN")
            self.assertEqual(row["status"], "allowed")


if __name__ == "__main__":
    unittest.main()

