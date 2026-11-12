"""
FUSION-AI — Natural Language Understanding & Intent Resolution Package (Phase 4)
"""

from backend.core.nlp.models import (
    Entity,
    IntentResolutionResult,
    IntentType,
)
from backend.core.nlp.language import detect_language
from backend.core.nlp.taxonomy import (
    KNOWN_APPLICATIONS,
    SUPPORTED_CAPABILITIES,
    UNSUPPORTED_DOMAINS,
    lookup_canonical_app,
)
from backend.core.nlp.extractors import (
    extract_app_entity,
    extract_cancellation,
    extract_context_pronoun,
    extract_correction,
    extract_due_date,
    extract_file_path,
    extract_negation,
)
from backend.core.nlp.resolver import (
    IntentResolver,
    get_intent_resolver,
)

__all__ = [
    "Entity",
    "IntentResolutionResult",
    "IntentType",
    "detect_language",
    "KNOWN_APPLICATIONS",
    "SUPPORTED_CAPABILITIES",
    "UNSUPPORTED_DOMAINS",
    "lookup_canonical_app",
    "extract_app_entity",
    "extract_cancellation",
    "extract_context_pronoun",
    "extract_correction",
    "extract_due_date",
    "extract_file_path",
    "extract_negation",
    "IntentResolver",
    "get_intent_resolver",
]

