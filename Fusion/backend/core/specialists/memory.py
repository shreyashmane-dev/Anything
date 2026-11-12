"""
FUSION-AI — Memory Specialist
Provides persistent context retrieval, dialogue history, and semantic memory search.
"""

from typing import Any, Dict, List
import re
import uuid

from backend.core.database import get_db
from backend.core.specialists.base import BaseSpecialist, SpecialistResult


class MemorySpecialist(BaseSpecialist):
    def __init__(self):
        super().__init__(
            name="MemorySpecialist",
            description="Searches persistent dialogue, task history, and manages long-term user memory.",
            category="memory",
        )
        self.supported_actions = {
            "search_memory": self._search_memory,
            "save_memory": self._save_memory,
            "create_memory": self._save_memory,
            "get_recent_history": self._get_recent_history,
            "delete_memory": self._delete_memory,
        }

    @staticmethod
    def _extract_search_query(raw_query: str) -> str:
        cleaned = (raw_query or "").strip()
        cleaned = re.sub(
            r"^(?:what\s+did\s+i\s+(?:ask\s+you\s+to\s+)?remember|what\s+do\s+you\s+remember(?:\s+about)?|"
            r"do\s+you\s+remember|search\s+(?:my\s+)?memor(?:y|ies)(?:\s+for)?|check\s+(?:my\s+)?memor(?:y|ies)|"
            r"show\s+(?:my\s+)?memor(?:y|ies)|what\s+did\s+i\s+(?:just\s+)?say|what\s+was\s+my\s+last\s+task|"
            r"previous\s+tasks|what\s+did\s+i\s+do|recall|remembered)\b[:\s\?\.\-]*",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip()
        return cleaned.rstrip("?.!").strip()

    def _search_memory(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        raw_query = (params.get("query") or params.get("prompt") or "").strip()
        clean_query = self._extract_search_query(raw_query)
        query_lower = clean_query.lower()
        user_id = context.get("user_id", "usr_default")
        db_path = context.get("db_path")

        long_term_items: List[Dict[str, Any]] = []
        try:
            from backend.core.memory.service import get_memory_service
            mem_service = get_memory_service(db_path=db_path) if db_path else get_memory_service()
            mem_records = mem_service.search_memories(
                user_id=user_id,
                query=clean_query,
                limit=8,
                deduplicate=True,
            )
            for rec in mem_records:
                long_term_items.append({
                    "id": rec.id,
                    "title": rec.title,
                    "content": rec.content,
                    "category": rec.category,
                    "source": rec.source,
                    "created_at": str(rec.created_at),
                })
        except Exception:
            pass

        with get_db(db_path) as conn:
            if query_lower:
                rows = conn.execute(
                    """
                    SELECT m.content, m.sender, m.created_at, c.title
                    FROM messages m
                    JOIN conversations c ON m.conversation_id = c.id
                    WHERE c.user_id = ? AND LOWER(m.content) LIKE ?
                    ORDER BY m.created_at DESC LIMIT 6
                    """,
                    (user_id, f"%{query_lower}%"),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT m.content, m.sender, m.created_at, c.title
                    FROM messages m
                    JOIN conversations c ON m.conversation_id = c.id
                    WHERE c.user_id = ? AND m.sender = 'user'
                    ORDER BY m.created_at DESC LIMIT 6
                    """,
                    (user_id,),
                ).fetchall()

        msg_results = [dict(r) for r in rows]

        # Prioritize explicit user facts/preferences before task logs
        facts = [m for m in long_term_items if m.get("category") in ("fact", "preference", "personal", "context", "general", "project")]
        tasks = [m for m in long_term_items if m.get("category") == "task"]
        ordered_memories = (facts + tasks)[:6]

        lines: List[str] = []
        for m in ordered_memories:
            content = (m.get("content") or "").strip()
            if content and content not in lines:
                lines.append(f"- {content}")
        if not lines:
            for r in msg_results[:5]:
                content = (r.get("content") or "").strip()
                if content and content not in lines and raw_query.lower() != content.lower():
                    lines.append(f"- {r.get('sender', 'user')}: {content}")

        if lines:
            summary = "Here is what I remember:\n" + "\n".join(lines[:5])
        else:
            summary = "I don't have any matching stored memories yet. You can say 'Remember that ...' anytime."

        return SpecialistResult(
            success=True,
            message=summary,
            data={
                "results": ordered_memories or msg_results,
                "memories": ordered_memories,
                "messages": msg_results,
                "query": clean_query,
                "summary": summary,
            },
        )

    def _save_memory(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        user_id = context.get("user_id", "usr_default")
        content = (params.get("content") or params.get("prompt") or "").strip()
        title = (params.get("title") or "User Fact").strip()
        conversation_id = context.get("conversation_id")
        db_path = context.get("db_path")

        memory_id = None
        if content:
            from backend.core.memory.service import get_memory_service, MemoryCategory, MemorySource
            mem_service = get_memory_service(db_path=db_path) if db_path else get_memory_service()
            cat = (
                MemoryCategory.PREFERENCE
                if any(w in content.lower() for w in ("like", "prefer", "favorite", "love"))
                else MemoryCategory.FACT
            )
            rec = mem_service.create_memory(
                user_id=user_id,
                title=title,
                content=content,
                category=cat,
                source=MemorySource.EXPLICIT_USER,
                conversation_id=conversation_id,
            )
            memory_id = rec.id

        msg_id = None
        with get_db(db_path) as conn:
            if not conversation_id:
                conversation_id = f"conv_{uuid.uuid4().hex[:10]}"
                conn.execute(
                    "INSERT OR IGNORE INTO conversations (id, user_id, title) VALUES (?, ?, ?)",
                    (conversation_id, user_id, "General Interaction"),
                )

            msg_id = f"msg_{uuid.uuid4().hex[:10]}"
            conn.execute(
                """
                INSERT INTO messages (id, conversation_id, sender, language, content)
                VALUES (?, ?, 'user', 'en', ?)
                """,
                (msg_id, conversation_id, content),
            )

        return SpecialistResult(
            success=True,
            message=f"I'll remember that: {content}" if content else "Memory item stored successfully.",
            data={
                "memory_id": memory_id,
                "content": content,
                "conversation_id": conversation_id,
                "message_id": msg_id,
            },
        )

    def _get_recent_history(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        user_id = context.get("user_id", "usr_default")
        limit = params.get("limit", 15)

        with get_db() as conn:
            rows = conn.execute(
                """
                SELECT m.sender, m.content, m.created_at, m.language
                FROM messages m
                JOIN conversations c ON m.conversation_id = c.id
                WHERE c.user_id = ?
                ORDER BY m.created_at DESC LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()

        return SpecialistResult(
            success=True,
            message="Recent dialogue history retrieved.",
            data={"messages": [dict(r) for r in reversed(rows)]},
        )

    def _delete_memory(self, params: Dict[str, Any], context: Dict[str, Any]) -> SpecialistResult:
        conversation_id = params.get("conversation_id")
        user_id = context.get("user_id", "usr_default")

        with get_db() as conn:
            conn.execute(
                "DELETE FROM conversations WHERE id = ? AND user_id = ?",
                (conversation_id, user_id),
            )

        return SpecialistResult(success=True, message=f"Memory conversation '{conversation_id}' deleted.")

