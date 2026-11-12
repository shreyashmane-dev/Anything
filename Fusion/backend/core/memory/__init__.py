"""
FUSION-AI — Context Engine, Memory & Retrieval Foundations Package
"""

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
    MemoryPrivacyViolationError,
    detect_secrets,
    is_do_not_remember_directive,
    sanitize_for_prompt_context,
)
from backend.core.memory.retrieval import MemoryRetriever
from backend.core.memory.service import (
    MemoryService,
    get_memory_service,
    reset_memory_service,
)

__all__ = [
    "MemoryCategory",
    "MemorySource",
    "MemoryPrivacy",
    "MemoryRecord",
    "ConversationMessage",
    "ConversationContext",
    "RetrievedContext",
    "MemoryPrivacyViolationError",
    "detect_secrets",
    "is_do_not_remember_directive",
    "sanitize_for_prompt_context",
    "MemoryRetriever",
    "MemoryService",
    "get_memory_service",
    "reset_memory_service",
]

