"""
FUSION-AI — Context Engine & Memory Data Models
Defines core memory categories, sources, records, and context structures.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
import json
import sqlite3


class MemoryCategory:
    PERSONAL = "personal"
    PREFERENCE = "preference"
    FACT = "fact"
    CONTEXT = "context"
    TASK = "task"
    PROJECT = "project"
    GENERAL = "general"

    ALL_CATEGORIES = (
        PERSONAL,
        PREFERENCE,
        FACT,
        CONTEXT,
        TASK,
        PROJECT,
        GENERAL,
    )


class MemorySource:
    EXPLICIT_USER = "explicit_user"
    TASK_EXECUTION = "task_execution"
    SYSTEM = "system"
    INFERRED = "inferred"
    CORRECTION = "explicit_user_correction"


class MemoryPrivacy:
    PRIVATE = "private"
    SHARED = "shared"
    SENSITIVE = "sensitive"
    PUBLIC = "public"


@dataclass
class MemoryRecord:
    """Persistent memory record with metadata, confidence, and provenance."""

    id: str
    user_id: str
    title: str
    content: str
    category: str = MemoryCategory.GENERAL
    privacy: str = MemoryPrivacy.PRIVATE
    source: str = MemorySource.EXPLICIT_USER
    confidence: float = 1.0
    last_accessed_at: Optional[str] = None
    expires_at: Optional[str] = None
    project_id: Optional[str] = None
    conversation_id: Optional[str] = None
    task_id: Optional[str] = None
    is_deleted: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    relevance_score: float = 0.0

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "MemoryRecord":
        d = dict(row)
        meta = {}
        if d.get("metadata_json"):
            try:
                meta = json.loads(d["metadata_json"])
            except Exception:
                meta = {}

        return cls(
            id=d["id"],
            user_id=d["user_id"],
            title=d["title"],
            content=d["content"],
            category=d.get("category", MemoryCategory.GENERAL),
            privacy=d.get("privacy", MemoryPrivacy.PRIVATE),
            source=d.get("source", MemorySource.EXPLICIT_USER),
            confidence=float(d.get("confidence", 1.0)),
            last_accessed_at=d.get("last_accessed_at"),
            expires_at=d.get("expires_at"),
            project_id=d.get("project_id"),
            conversation_id=d.get("conversation_id"),
            task_id=d.get("task_id"),
            is_deleted=bool(d.get("is_deleted", False)),
            metadata=meta,
            created_at=str(d.get("created_at", "")),
            updated_at=str(d.get("updated_at", "")),
            relevance_score=float(d.get("relevance_score", 0.0)) if "relevance_score" in d else 0.0,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "key": self.title,  # Backward compatibility with frontend/legacy contracts
            "content": self.content,
            "category": self.category,
            "privacy": self.privacy,
            "source": self.source,
            "confidence": self.confidence,
            "last_accessed_at": self.last_accessed_at,
            "expires_at": self.expires_at,
            "project_id": self.project_id,
            "conversation_id": self.conversation_id,
            "task_id": self.task_id,
            "is_deleted": self.is_deleted,
            "metadata": self.metadata,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "relevance_score": self.relevance_score,
        }


@dataclass
class ConversationMessage:
    """Lightweight representation of a message within active conversation context."""

    id: str
    sender: str
    content: str
    language: str = "en"
    created_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "sender": self.sender,
            "content": self.content,
            "language": self.language,
            "created_at": self.created_at,
        }


@dataclass
class ConversationContext:
    """Short-term conversational memory bounded to a specific dialogue thread."""

    conversation_id: str
    user_id: str
    title: str
    messages: List[ConversationMessage] = field(default_factory=list)
    active_entities: List[str] = field(default_factory=list)
    unresolved_questions: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "conversation_id": self.conversation_id,
            "user_id": self.user_id,
            "title": self.title,
            "messages": [m.to_dict() for m in self.messages],
            "active_entities": list(self.active_entities),
            "unresolved_questions": list(self.unresolved_questions),
        }


@dataclass
class RetrievedContext:
    """Unified context package assembling short-term, long-term, task, and project context."""

    query: str
    user_id: str
    conversation_context: Optional[ConversationContext] = None
    relevant_memories: List[MemoryRecord] = field(default_factory=list)
    task_memories: List[MemoryRecord] = field(default_factory=list)
    project_memories: List[MemoryRecord] = field(default_factory=list)

    def to_gateway_context(self) -> List[Dict[str, Any]]:
        """
        Formats retrieved memories safely as background context objects for model gateway.
        Guarantees source attribution, relevance ordering, and deduplication.
        """
        seen_keys = set()
        items: List[Dict[str, Any]] = []

        # Combine in priority order: project memories -> task memories -> relevant general memories
        combined = list(self.project_memories) + list(self.task_memories) + list(self.relevant_memories)

        for m in combined:
            norm_content = m.content.strip().lower()
            if norm_content in seen_keys:
                continue
            seen_keys.add(norm_content)

            items.append({
                "category": m.category,
                "title": m.title,
                "content": m.content,
                "source": m.source,
                "confidence": m.confidence,
                "project_id": m.project_id,
                "task_id": m.task_id,
            })

        return items

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "user_id": self.user_id,
            "conversation_context": self.conversation_context.to_dict() if self.conversation_context else None,
            "relevant_memories": [m.to_dict() for m in self.relevant_memories],
            "task_memories": [m.to_dict() for m in self.task_memories],
            "project_memories": [m.to_dict() for m in self.project_memories],
            "total_items": len(self.relevant_memories) + len(self.task_memories) + len(self.project_memories),
        }

