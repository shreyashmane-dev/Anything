# FUSION-AI — Security Architecture & Threat Model

**Document Version:** 1.1.0  
**Security Classification:** High  

---

## 1. Core Security Principles

1. **Least Privilege Execution:** Specialist agents are never granted blanket shell access. Each specialist operates within an explicit allowlist of permitted commands.
2. **Human-in-the-Loop Confirmation:** Destructive, external, or security-sensitive actions (`delete_user_file`, `kill_process`, `run_system_script`, `send_mobile_sms`, `make_mobile_call`, `device_wipe`) require explicit user approval via modal or voice confirmation before execution.
3. **Cryptographically Chained Audit Ledger:** Security logs are bound together using HMAC-SHA256 hash chains (`entry_hash = HMAC(prev_hash + record)`). Any out-of-band record mutation or deletion is automatically flagged.
4. **Storage Sandboxing & Migration Safety:** Sandboxed file operations strictly resolve within `STORAGE_MANAGER.user_files_dir`. Migration requests reject system roots (`C:\`, `C:\Windows`, etc.) and enforce integrity checks and automatic rollback.
5. **Emergency Stop (Interlock):** A globally accessible atomic kill switch halts active task threads and blocks command execution immediately.

---

## 2. Threat Analysis & Mitigations

| Threat Vector | Potential Impact | FUSION-AI Mitigation Strategy | Tested? |
|---|---|---|---|
| **Arbitrary Shell Injection** | Compromise of Windows host via automated commands | Subprocess calls use parameterized argument arrays (`shell=False`) and reject unapproved executables. | ✅ Tested |
| **Path Traversal (`../`)** | Unauthorized reading or overwriting of sensitive files | Sandboxed to `STORAGE_MANAGER.user_files_dir`. Canonical resolution blocks traversal attempts outside the boundary. | ✅ Tested |
| **Cross-Site Request Forgery (CSRF)** | Malicious websites commanding local backend | Strict Origin checking (`validate_origin`), SameSite=Strict cookies, custom request headers. | ✅ Tested |
| **Audit Ledger Tampering** | Attacker covering tracks by altering database records | HMAC-SHA256 hash-chain verification (`verify_audit_log_chain`) detects missing, altered, or injected rows. | ✅ Tested |
| **Unsafe Storage Migration** | User selecting system directory or data loss on migration failure | Destination validation blocks system roots; pre- and post-migration SQLite integrity checks; automatic rollback on error. | ✅ Tested |
| **Session Hijacking** | Forged or replayed credentials | PBKDF2 (310,000 iterations), HMAC-signed session tokens with timestamps, automatic expiration. | ✅ Tested |

---

## 3. Tool Permission & Confirmation Matrix

| Tool Category | Tool Name | Permission Level | Confirmation Required? |
|---|---|---|---|
| **System Info** | `get_system_stats`, `list_files` | Read-only | No |
| **Productivity** | `create_reminder`, `create_note`, `get_daily_briefing` | Standard | No |
| **Desktop Automation** | `open_app` (allowlisted) | Elevated | No |
| **Desktop Automation** | `kill_process`, `run_system_script` | Critical | **YES — Explicit Confirmation** |
| **File Operations** | `read_file`, `write_file` | Standard | No (Within sandbox) |
| **File Operations** | `delete_file` | Critical | **YES — Explicit Confirmation** |
| **Android Remote** | `get_device_status`, `list_paired_devices` | Elevated | No |
| **Android Remote** | `send_mobile_sms`, `make_mobile_call` | Critical | **YES — Explicit Confirmation** |
| **Storage Administration**| `migrate_storage`, `restore_backup` | Administrative | **YES — Admin Role Required** |
