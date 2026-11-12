"""
FUSION-AI — Central Authoritative Memory Service
Coordinates short-term conversation memory, persistent user facts, task memory,
project memory, privacy enforcement, and SQLite FTS5 retrieval.
"""

from datetime import datetime
import json
import logging
import re
import sqlite3
from typing import Any, Dict, List, Optional
import uuid

from backend.core.database import get_db
from backend.core.memory.models import (
    ConversationContext,
    ConversationMessage,
    MemoryCategory,
    MemoryPrivacy,
    MemoryRecord,
    MemorySource,
    RetrievedContext,
)
from backend.core.memory.privacy import (
    detect_secrets,
    is_do_not_remember_directive,
    sanitize_for_prompt_context,
    MemoryPrivacyViolationError,
)
from backend.core.memory.retrieval import MemoryRetriever

logger = logging.getLogger("fusion.memory.service")

_global_memory_service: Optional["MemoryService"] = None

_CONTACT_NOISE_WORDS = {"no", "number", "phone", "mobile", "whatsapp", "contact", "is", "and", "the", "a", "an", "that", "this"}
_CONTACT_PREFIX_STRIP_RE = re.compile(
    r"^(?:save\s+(?:the\s+)?contact\s+(?:for\s+)?|add\s+(?:the\s+)?contact\s+(?:for\s+)?|"
    r"store\s+contact\s+(?:for\s+)?|save\s+number\s+(?:for\s+)?|remember\s+(?:that\s+)?|"
    r"keep\s+in\s+mind\s+(?:that\s+)?|save\s+|add\s+|for\s+|the\s+)+",
    re.IGNORECASE,
)


def extract_contact_from_text(text: str) -> Optional[Dict[str, str]]:
    """
    Extracts structured contact name and digits-only phone number from natural user text.
    Supports patterns like:
      - 'name is me and no. is 91 91465 27077'
      - 'save contact Rahul 9876543210'
      - 'remember Mom number is +91 98765 43210'
      - 'my number is 91 91465 27077'
    """
    clean = (text or "").strip()
    if not clean:
        return None

    phone_label = r"(?:whatsapp\s+)?(?:ph\.?\s*no\.?|phone\s*(?:no\.?|number)?|mobile\s*(?:no\.?|number)?|contact\s*(?:no\.?|number)?|number|no\.?)"
    phone_digits = r"(\+?\d[\d\s\-]{7,18}\d)"

    candidates = [
        # 1. "name is <name> and no./number is <digits>"
        re.search(
            rf"(?:contact\s+)?name\s*(?:is|:)\s*([A-Za-z][A-Za-z0-9\s]{{0,30}}?)\s*(?:,|;|and\b)?\s*{phone_label}\s*(?:is|:)?\s*{phone_digits}",
            clean,
            re.IGNORECASE,
        ),
        # 2. "save/add contact <name> <digits>"
        re.search(
            rf"(?:save|add|store)\s+(?:the\s+)?contact\s+(?:for\s+)?([A-Za-z][A-Za-z0-9\s]{{0,30}}?)\s+(?:(?:as|at|is|:|-)\s+)?{phone_digits}",
            clean,
            re.IGNORECASE,
        ),
        # 3. "<name>'s number/phone/no. is <digits>"
        re.search(
            rf"([A-Za-z][A-Za-z0-9\s]{{0,30}}?)(?:'s)?\s+{phone_label}\s*(?:is|:)\s*{phone_digits}",
            clean,
            re.IGNORECASE,
        ),
    ]

    for idx, match in enumerate(candidates):
        if not match:
            continue
        raw_name = match.group(1).strip(" \t\r\n.,:;-")
        raw_phone = match.group(2).strip()
        if idx == 2:
            raw_name = _CONTACT_PREFIX_STRIP_RE.sub("", raw_name).strip(" \t\r\n.,:;-")
        if raw_name.lower() == "my":
            raw_name = "me"
        if not raw_name or raw_name.lower() in _CONTACT_NOISE_WORDS:
            continue
        digits = re.sub(r"\D+", "", raw_phone)
        if 8 <= len(digits) <= 15:
            return {
                "contact_name": raw_name,
                "phone": digits,
                "raw_phone": raw_phone,
            }

    return None


class MemoryService:
    """Authoritative memory management service for FUSION-AI."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path
        self.retriever = MemoryRetriever(db_path=db_path)

    # ── 1. Memory CRUD Operations ────────────────────────────────────────────

    def create_memory(
        self,
        user_id: str,
        title: str,
        content: str,
        category: str = MemoryCategory.GENERAL,
        privacy: str = MemoryPrivacy.PRIVATE,
        source: str = MemorySource.EXPLICIT_USER,
        confidence: float = 1.0,
        project_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        task_id: Optional[str] = None,
        expires_at: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> MemoryRecord:
        """
        Creates a new persistent memory record after privacy and secret validation.
        Rejects API keys, tokens, and passwords.
        """
        if not user_id:
            raise ValueError("user_id is required to create a memory.")

        clean_content = (content or "").strip()
        if not clean_content:
            raise ValueError("Memory content cannot be empty.")

        # Privacy check: scan content for sensitive credentials
        detected_secret = detect_secrets(clean_content)
        if detected_secret:
            logger.warning(f"Memory creation rejected for user '{user_id}': {detected_secret}")
            raise MemoryPrivacyViolationError(
                f"Security violation: Content contains sensitive credential ({detected_secret}). "
                "FUSION-AI strictly refuses to store secrets or API keys in memory."
            )

        clean_title = (title or clean_content[:32] or "Untitled Memory").strip()
        cat = category.lower().strip()
        if cat not in MemoryCategory.ALL_CATEGORIES:
            cat = MemoryCategory.GENERAL
        priv = privacy.lower().strip()
        if priv not in (MemoryPrivacy.PRIVATE, MemoryPrivacy.SHARED, MemoryPrivacy.SENSITIVE, MemoryPrivacy.PUBLIC):
            priv = MemoryPrivacy.PRIVATE

        effective_metadata: Dict[str, Any] = dict(metadata) if metadata else {}
        if not effective_metadata and cat != MemoryCategory.TASK:
            contact_info = extract_contact_from_text(clean_content)
            if contact_info:
                c_name = contact_info["contact_name"]
                effective_metadata = {"contact_name": c_name, "phone": contact_info["phone"]}
                cat = MemoryCategory.PERSONAL
                if clean_title in ("User Fact", "Untitled Memory"):
                    clean_title = f"Contact: {c_name}"

        mem_id = f"mem_{uuid.uuid4().hex[:12]}"
        meta_json = json.dumps(effective_metadata)
        now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

        with get_db(self.db_path) as conn:
            # Ensure user exists in users table to satisfy foreign key constraint
            conn.execute(
                """
                INSERT OR IGNORE INTO users (id, email, password_hash, role)
                VALUES (?, ?, 'disabled_auth', 'user')
                """,
                (user_id, f"{user_id}@fusion.local"),
            )
            conn.execute(
                """
                INSERT INTO memories (
                    id, user_id, title, content, category, privacy,
                    source, confidence, last_accessed_at, expires_at,
                    project_id, conversation_id, task_id, is_deleted,
                    metadata_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mem_id,
                    user_id,
                    clean_title,
                    clean_content,
                    cat,
                    priv,
                    source,
                    float(confidence),
                    None,
                    expires_at,
                    project_id,
                    conversation_id,
                    task_id,
                    0,
                    meta_json,
                    now_str,
                    now_str,
                ),
            )

        logger.info(f"Memory record '{mem_id}' ({cat}) created for user '{user_id}'.")
        return MemoryRecord(
            id=mem_id,
            user_id=user_id,
            title=clean_title,
            content=clean_content,
            category=cat,
            privacy=priv,
            source=source,
            confidence=float(confidence),
            last_accessed_at=None,
            expires_at=expires_at,
            project_id=project_id,
            conversation_id=conversation_id,
            task_id=task_id,
            is_deleted=False,
            metadata=effective_metadata,
            created_at=now_str,
            updated_at=now_str,
        )

    def get_memory(self, memory_id: str, user_id: str) -> Optional[MemoryRecord]:
        """Fetches a specific memory item scoped strictly by user identity."""
        with get_db(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM memories
                WHERE id = ? AND user_id = ? AND is_deleted = 0
                """,
                (memory_id, user_id),
            ).fetchone()

            if not row:
                return None

            now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
            # Touch last_accessed_at
            conn.execute(
                "UPDATE memories SET last_accessed_at = ? WHERE id = ?",
                (now_str, memory_id),
            )
            rec = MemoryRecord.from_row(row)
            rec.last_accessed_at = now_str
            return rec

    def update_memory(
        self,
        memory_id: str,
        user_id: str,
        title: Optional[str] = None,
        content: Optional[str] = None,
        category: Optional[str] = None,
        privacy: Optional[str] = None,
        confidence: Optional[float] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[MemoryRecord]:
        """Updates an existing memory with full privacy and validation checks."""
        # Check existing ownership
        existing = self.get_memory(memory_id, user_id)
        if not existing:
            return None

        new_content = existing.content
        if content is not None:
            clean_c = content.strip()
            detected_secret = detect_secrets(clean_c)
            if detected_secret:
                raise MemoryPrivacyViolationError(
                    f"Security violation: Update contains sensitive credential ({detected_secret})."
                )
            new_content = clean_c

        new_title = (title.strip() if title is not None else existing.title) or existing.title
        new_cat = (category.lower().strip() if category is not None else existing.category)
        if new_cat not in MemoryCategory.ALL_CATEGORIES:
            new_cat = existing.category
        new_priv = (privacy.lower().strip() if privacy is not None else existing.privacy)
        new_conf = float(confidence) if confidence is not None else existing.confidence

        updated_meta = dict(existing.metadata)
        if metadata is not None:
            updated_meta.update(metadata)

        with get_db(self.db_path) as conn:
            conn.execute(
                """
                UPDATE memories
                SET title = ?, content = ?, category = ?, privacy = ?,
                    confidence = ?, metadata_json = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND user_id = ?
                """,
                (new_title, new_content, new_cat, new_priv, new_conf, json.dumps(updated_meta), memory_id, user_id),
            )

        return self.get_memory(memory_id, user_id)

    def delete_memory(self, memory_id: str, user_id: str) -> bool:
        """
        Permanently or soft-deletes a memory record and purges it from the FTS search index.
        Logs an immutable audit event upon verified deletion.
        """
        with get_db(self.db_path) as conn:
            # Check existence and user ownership
            row = conn.execute(
                "SELECT id FROM memories WHERE id = ? AND user_id = ? AND is_deleted = 0",
                (memory_id, user_id),
            ).fetchone()
            if not row:
                return False

            # Delete record (triggers automatically remove it from memories_fts)
            cursor = conn.execute(
                "DELETE FROM memories WHERE id = ? AND user_id = ?",
                (memory_id, user_id),
            )
            deleted = cursor.rowcount > 0

            if deleted:
                # Record in audit log
                try:
                    conn.execute(
                        """
                        INSERT INTO audit_logs (user_id, action, resource, status, details_json)
                        VALUES (?, 'MEMORY_DELETED', ?, 'allowed', ?)
                        """,
                        (user_id, memory_id, json.dumps({"deleted_id": memory_id})),
                    )
                except Exception:
                    pass

        logger.info(f"Memory '{memory_id}' deleted for user '{user_id}'.")
        return deleted

    def correct_memory(
        self,
        memory_id: str,
        user_id: str,
        new_content: str,
        reason: str = "user_correction",
    ) -> MemoryRecord:
        """
        Applies an explicit user correction to an outdated or incorrect memory.
        Sets source to 'explicit_user_correction', boosts confidence to 1.0, and records reason.
        """
        clean_content = (new_content or "").strip()
        if not clean_content:
            raise ValueError("Corrected memory content cannot be empty.")

        detected_secret = detect_secrets(clean_content)
        if detected_secret:
            raise MemoryPrivacyViolationError(
                f"Security violation: Corrected content contains sensitive credential ({detected_secret})."
            )

        existing = self.get_memory(memory_id, user_id)
        if not existing:
            raise KeyError(f"Memory record '{memory_id}' not found for user '{user_id}'.")

        meta = dict(existing.metadata)
        meta["correction_history"] = meta.get("correction_history", [])
        meta["correction_history"].append({
            "previous_content": existing.content,
            "corrected_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
            "reason": reason,
        })

        with get_db(self.db_path) as conn:
            conn.execute(
                """
                UPDATE memories
                SET content = ?, source = ?, confidence = 1.0,
                    metadata_json = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND user_id = ?
                """,
                (clean_content, MemorySource.CORRECTION, json.dumps(meta), memory_id, user_id),
            )

            # Record correction audit log
            try:
                conn.execute(
                    """
                    INSERT INTO audit_logs (user_id, action, resource, status, details_json)
                    VALUES (?, 'MEMORY_CORRECTED', ?, 'allowed', ?)
                    """,
                    (user_id, memory_id, json.dumps({"reason": reason})),
                )
            except Exception:
                pass

        logger.info(f"Memory '{memory_id}' corrected for user '{user_id}': reason='{reason}'")
        res = self.get_memory(memory_id, user_id)
        assert res is not None
        return res

    # ── 2. Specialized Task & Project Memory ─────────────────────────────────

    def record_task_memory(
        self,
        user_id: str,
        task_id: str,
        prompt: str,
        status: str,
        result_summary: Optional[str] = None,
        verified: bool = False,
        project_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
    ) -> MemoryRecord:
        """
        Records the verified outcome of an executed task.
        Distinguishes an attempted action from a successfully verified action.
        """
        verification_tag = "VERIFIED" if verified else "UNVERIFIED"
        title = f"Task: {prompt[:36]}..." if len(prompt) > 36 else f"Task: {prompt}"
        content = (
            f"Directive '{prompt}' finished with status '{status}' [{verification_tag}]. "
            f"Outcome: {result_summary or 'Execution completed.'}"
        )

        return self.create_memory(
            user_id=user_id,
            title=title,
            content=content,
            category=MemoryCategory.TASK,
            privacy=MemoryPrivacy.PRIVATE,
            source=MemorySource.TASK_EXECUTION,
            confidence=1.0 if verified else 0.8,
            project_id=project_id,
            conversation_id=conversation_id,
            task_id=task_id,
            metadata={"status": status, "verified": verified, "prompt": prompt},
        )

    def record_whatsapp_memory(
        self,
        user_id: str,
        recipient: str,
        raw_message: str,
        formatted_message: str,
        status: str = "SENT",
        phone: Optional[str] = None,
        project_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> MemoryRecord:
        """Records a sent WhatsApp message and recipient details into continuous memory."""
        clean_recipient = (recipient or "Unknown").strip()
        phone_note = f" ({phone})" if phone else ""
        content = (
            f"Sent WhatsApp message to {clean_recipient}{phone_note}: "
            f"\"{formatted_message}\" (user request: \"{raw_message}\")."
        )
        return self.create_memory(
            user_id=user_id,
            title=f"WhatsApp -> {clean_recipient}",
            content=content,
            category=MemoryCategory.TASK,
            privacy=MemoryPrivacy.PRIVATE,
            source=MemorySource.TASK_EXECUTION,
            confidence=1.0,
            project_id=project_id,
            conversation_id=conversation_id,
            task_id=task_id,
            metadata={
                "channel": "whatsapp",
                "recipient": clean_recipient,
                "contact_name": clean_recipient,
                "phone": phone,
                "raw_message": raw_message,
                "formatted_message": formatted_message,
                "status": status,
            },
        )

    def record_continuous_interaction(
        self,
        user_id: str,
        prompt: str,
        response_text: str,
        conversation_id: Optional[str] = None,
        project_id: Optional[str] = None,
        task_id: Optional[str] = None,
        extract_facts_only: bool = False,
    ) -> Optional[MemoryRecord]:
        """
        Continuously extracts contact details/user facts and records meaningful conversational
        context into persistent SQLite FTS5 memory unless suppressed by privacy directives.
        """
        clean_prompt = (prompt or "").strip()
        if not clean_prompt or is_do_not_remember_directive(clean_prompt):
            return None

        created: Optional[MemoryRecord] = None

        # 1. Extract explicit contact phone details (for future WhatsApp/SMS resolution)
        contact_info = extract_contact_from_text(clean_prompt)
        if contact_info:
            try:
                saved_contact = self.upsert_contact(
                    user_id=user_id,
                    name=contact_info["contact_name"],
                    phone=contact_info["raw_phone"],
                )
                created = self.get_memory(saved_contact["id"], user_id=user_id)
            except Exception:
                pass

        # 2. Extract ongoing personal/preference facts shared naturally in chat
        if not created and re.search(
            r"\b(?:my\s+name\s+is|i\s+live\s+in|i\s+work\s+(?:at|for|in)|my\s+(?:favorite|boss|manager|role)\s+is|i\s+prefer|call\s+me)\b",
            clean_prompt,
            re.IGNORECASE,
        ):
            try:
                created = self.create_memory(
                    user_id=user_id,
                    title=f"User Fact: {clean_prompt[:32]}",
                    content=clean_prompt,
                    category=MemoryCategory.PERSONAL,
                    privacy=MemoryPrivacy.PRIVATE,
                    source=MemorySource.INFERRED,
                    confidence=0.9,
                    project_id=project_id,
                    conversation_id=conversation_id,
                    task_id=task_id,
                    metadata={"continuous_capture": True, "type": "personal_fact"},
                )
            except Exception:
                pass

        if extract_facts_only:
            return created

        # 3. Record substantive conversational exchanges (skip pure greetings/acks)
        trivial_greetings = {
            "hi", "hello", "hey", "ok", "okay", "thanks", "thank you",
            "good morning", "good evening", "good afternoon", "bye",
        }
        norm_p = re.sub(r"[.!?,\s]+$", "", clean_prompt.lower())
        if not created and norm_p not in trivial_greetings and len(clean_prompt.split()) >= 3:
            try:
                summary_resp = (response_text or "").strip()[:240]
                created = self.create_memory(
                    user_id=user_id,
                    title=f"Chat: {clean_prompt[:36]}",
                    content=f"User said: '{clean_prompt}'. Assistant replied: '{summary_resp}'.",
                    category=MemoryCategory.CONTEXT,
                    privacy=MemoryPrivacy.PRIVATE,
                    source=MemorySource.INFERRED,
                    confidence=0.85,
                    project_id=project_id,
                    conversation_id=conversation_id,
                    task_id=task_id,
                    metadata={"continuous_capture": True, "type": "conversation_turn"},
                )
            except Exception:
                pass

        return created

    def _memory_to_contact_dict(self, rec: MemoryRecord) -> Dict[str, Any]:
        meta = rec.metadata or {}
        name = str(meta.get("contact_name") or "").strip()
        if not name and rec.title.lower().startswith("contact:"):
            name = rec.title.split(":", 1)[1].strip()
        phone = str(meta.get("phone") or "").strip()
        raw_phone = str(meta.get("raw_phone") or phone).strip()
        if not phone:
            m_phone = re.search(r"phone\s+number\s+is\s+([\d+\s-]{7,20})", rec.content, re.IGNORECASE)
            if m_phone:
                raw_phone = raw_phone or m_phone.group(1).strip()
                phone = re.sub(r"[^\d]", "", raw_phone)
        notes = str(meta.get("notes") or "").strip()
        return {
            "id": rec.id,
            "name": name or "Unnamed",
            "phone": phone,
            "raw_phone": raw_phone or phone,
            "notes": notes,
            "created_at": rec.created_at,
            "updated_at": rec.updated_at,
        }

    def list_contacts(
        self,
        user_id: str,
        query: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Lists structured WhatsApp/phone contacts stored in Continuous Memory."""
        records = self.search_memories(user_id=user_id, category=MemoryCategory.PERSONAL, limit=max(limit * 3, 150))
        contacts: List[Dict[str, Any]] = []
        q_norm = (query or "").strip().lower()
        q_digits = re.sub(r"[^\d]", "", q_norm)

        for rec in records:
            meta = rec.metadata or {}
            is_contact = meta.get("type") == "contact" or rec.title.lower().startswith("contact:")
            if not is_contact:
                continue
            item = self._memory_to_contact_dict(rec)
            if not item["phone"]:
                continue
            if q_norm:
                name_match = q_norm in item["name"].lower()
                notes_match = q_norm in (item["notes"] or "").lower()
                phone_match = bool(q_digits and q_digits in item["phone"])
                if not (name_match or notes_match or phone_match):
                    continue
            contacts.append(item)
            if len(contacts) >= limit:
                break

        contacts.sort(key=lambda c: c["name"].lower())
        return contacts

    def upsert_contact(
        self,
        user_id: str,
        name: str,
        phone: str,
        notes: Optional[str] = None,
        contact_id: Optional[str] = None,
        project_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Creates or updates a contact record in Continuous Memory, deduplicating by ID or name."""
        clean_name = re.sub(r"\s+", " ", (name or "").strip())
        if not clean_name:
            raise ValueError("Contact name cannot be empty.")

        raw_phone = (phone or "").strip()
        phone_digits = re.sub(r"[^\d]", "", raw_phone)
        if len(phone_digits) < 7 or len(phone_digits) > 15:
            raise ValueError("Contact phone number must contain between 7 and 15 digits.")

        clean_notes = (notes or "").strip()
        content = f"Contact {clean_name}: phone number is {phone_digits}."
        if clean_notes:
            content += f" Notes: {clean_notes}"

        metadata = {
            "continuous_capture": True,
            "type": "contact",
            "contact_name": clean_name,
            "phone": phone_digits,
            "raw_phone": raw_phone or phone_digits,
            "notes": clean_notes,
        }

        target_id = contact_id
        if not target_id:
            for existing in self.list_contacts(user_id=user_id, limit=250):
                if existing["name"].lower() == clean_name.lower():
                    target_id = existing["id"]
                    break

        if target_id:
            updated = self.update_memory(
                memory_id=target_id,
                user_id=user_id,
                title=f"Contact: {clean_name}",
                content=content,
                category=MemoryCategory.PERSONAL,
                privacy=MemoryPrivacy.PRIVATE,
                confidence=1.0,
                metadata=metadata,
            )
            if updated:
                return self._memory_to_contact_dict(updated)

        created = self.create_memory(
            user_id=user_id,
            title=f"Contact: {clean_name}",
            content=content,
            category=MemoryCategory.PERSONAL,
            privacy=MemoryPrivacy.PRIVATE,
            source=MemorySource.EXPLICIT_USER,
            confidence=1.0,
            project_id=project_id,
            conversation_id=conversation_id,
            task_id=task_id,
            metadata=metadata,
        )
        return self._memory_to_contact_dict(created)

    def record_project_memory(
        self,
        user_id: str,
        project_id: str,
        title: str,
        content: str,
        category: str = MemoryCategory.PROJECT,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> MemoryRecord:
        """Stores project-scoped architecture decisions, objectives, and constraints."""
        if not project_id:
            raise ValueError("project_id is required to record project memory.")

        return self.create_memory(
            user_id=user_id,
            title=title,
            content=content,
            category=category,
            privacy=MemoryPrivacy.PRIVATE,
            source=MemorySource.EXPLICIT_USER,
            confidence=1.0,
            project_id=project_id,
            metadata=metadata or {},
        )

    # ── 3. Short-Term Conversation Context ───────────────────────────────────

    def get_conversation_context(
        self,
        conversation_id: str,
        user_id: str,
        limit: int = 10,
    ) -> Optional[ConversationContext]:
        """
        Retrieves recent conversation messages bounded strictly to the given conversation.
        Extracts active entity references and prevents cross-thread contamination.
        """
        if not conversation_id or not user_id:
            return None

        with get_db(self.db_path) as conn:
            conv_row = conn.execute(
                "SELECT id, title FROM conversations WHERE id = ? AND user_id = ?",
                (conversation_id, user_id),
            ).fetchone()
            if not conv_row:
                return None

            msg_rows = conn.execute(
                """
                SELECT id, sender, language, content, created_at
                FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at DESC LIMIT ?
                """,
                (conversation_id, max(1, min(limit, 30))),
            ).fetchall()

        messages = [
            ConversationMessage(
                id=r["id"],
                sender=r["sender"],
                content=r["content"],
                language=r["language"] or "en",
                created_at=str(r["created_at"]),
            )
            for r in reversed(msg_rows)
        ]

        # Extract basic active entities (apps, tools, subjects)
        entities = []
        for m in messages:
            lower = m.content.lower()
            for cand in ("notepad", "chrome", "calculator", "paint", "explorer", "fusion", "task", "project"):
                if cand in lower and cand not in entities:
                    entities.append(cand)

        return ConversationContext(
            conversation_id=conversation_id,
            user_id=user_id,
            title=conv_row["title"],
            messages=messages,
            active_entities=entities[:5],
            unresolved_questions=[],
        )

    # ── 4. Unified Retrieval & Relevance ─────────────────────────────────────

    def search_memories(
        self,
        user_id: str,
        query: str = "",
        category: Optional[str] = None,
        project_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        limit: int = 10,
        deduplicate: bool = False,
    ) -> List[MemoryRecord]:
        """Performs multi-factor ranked search via SQLite FTS5 BM25 engine."""
        return self.retriever.search(
            user_id=user_id,
            query=query,
            category=category,
            project_id=project_id,
            conversation_id=conversation_id,
            limit=limit,
            deduplicate=deduplicate,
        )

    def retrieve_context(
        self,
        user_id: str,
        query: str,
        conversation_id: Optional[str] = None,
        project_id: Optional[str] = None,
        active_task_id: Optional[str] = None,
        limit: int = 6,
    ) -> RetrievedContext:
        """
        Assembles a bounded, relevant context package:
        - Scoped short-term conversation context
        - Ranked relevant long-term memories
        - Scoped project memories (if project_id specified)
        - Scoped task memories
        """
        conv_ctx: Optional[ConversationContext] = None
        if conversation_id:
            conv_ctx = self.get_conversation_context(conversation_id, user_id)

        # 1. Search general & personal memories
        relevant_memories = self.search_memories(
            user_id=user_id,
            query=query,
            category=None,
            project_id=None,
            limit=limit,
            deduplicate=True,
        )

        # 2. Search project-scoped memories if project_id is given
        project_memories: List[MemoryRecord] = []
        if project_id:
            project_memories = self.search_memories(
                user_id=user_id,
                query=query,
                category=MemoryCategory.PROJECT,
                project_id=project_id,
                limit=3,
                deduplicate=True,
            )

        # 3. Retrieve relevant task memories
        task_memories = self.search_memories(
            user_id=user_id,
            query=query,
            category=MemoryCategory.TASK,
            limit=3,
            deduplicate=True,
        )

        # Sanitize all retrieved memories to prevent prompt injection
        for m in (relevant_memories + project_memories + task_memories):
            m.content = sanitize_for_prompt_context(m.content)

        return RetrievedContext(
            query=query,
            user_id=user_id,
            conversation_context=conv_ctx,
            relevant_memories=relevant_memories,
            task_memories=task_memories,
            project_memories=project_memories,
        )

    def purge_expired_memories(self, user_id: Optional[str] = None) -> int:
        """Removes temporary memories whose expiration timestamp has passed."""
        with get_db(self.db_path) as conn:
            if user_id:
                cursor = conn.execute(
                    """
                    DELETE FROM memories
                    WHERE user_id = ?
                      AND expires_at IS NOT NULL
                      AND expires_at <= CURRENT_TIMESTAMP
                    """,
                    (user_id,),
                )
            else:
                cursor = conn.execute(
                    """
                    DELETE FROM memories
                    WHERE expires_at IS NOT NULL
                      AND expires_at <= CURRENT_TIMESTAMP
                    """
                )
            return cursor.rowcount


def get_memory_service(db_path: Optional[str] = None) -> MemoryService:
    """Returns the global MemoryService singleton."""
    global _global_memory_service
    if _global_memory_service is None or db_path is not None:
        _global_memory_service = MemoryService(db_path=db_path)
    return _global_memory_service


def reset_memory_service() -> None:
    """Resets the global MemoryService singleton (for test isolation)."""
    global _global_memory_service
    _global_memory_service = None
