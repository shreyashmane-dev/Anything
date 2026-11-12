"""
FUSION-AI — Typed Models and Contracts for Intent Resolution (Phase 4)
Defines strongly typed, validated Pydantic models for natural language understanding,
intent classification, entity extraction, slot filling, and ambiguity detection.
"""

from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class IntentType(str, Enum):
    """Extensible taxonomy of user intent types."""
    CONVERSATION = "conversation"      # Chit-chat, greetings, gratitude, status inquiries
    QUESTION = "question"              # General knowledge, information retrieval, explanations
    ACTION = "action"                  # General actionable instruction
    APP_LAUNCH = "app_launch"          # Launch or open an application
    APP_CLOSE = "app_close"            # Terminate or close an application
    APP_CHECK = "app_check"            # Check if an application is installed/running
    SEARCH = "search"                  # Search or product/topic comparison
    FILE_OPERATION = "file_operation"  # Read, write, list, or delete local sandbox files
    SETTINGS = "settings"              # Configuration, audio/voice, theme, provider settings
    PRODUCTIVITY = "productivity"      # Task, reminder, note, or agenda creation/query
    AUTOMATION = "automation"          # Scheduled automation, workflow pause, resume, trigger
    MEMORY = "memory"                  # Remember facts, recall history, or forget directives
    FOLLOW_UP = "follow_up"            # Contextual reference to previous conversation turn
    CANCELLATION = "cancellation"      # Stop, abort, or cancel previous request/action
    CORRECTION = "correction"          # Correct a previous parameter ("I meant X, not Y")
    UNSUPPORTED = "unsupported"        # Request outside FUSION-AI's real capabilities
    UNKNOWN = "unknown"                # Incomprehensible or unclassifiable input


class Entity(BaseModel):
    """An extracted named entity or slot value."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    name: str = Field(..., description="Canonical entity name (e.g. app_name, filepath, due_at, query)")
    type: str = Field(..., description="Entity category (e.g. application, file, datetime, query, topic)")
    value: Any = Field(..., description="Normalized or canonical entity value")
    raw_text: str = Field(default="", description="Original substring extracted from user input")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Extraction confidence score")


class IntentResolutionResult(BaseModel):
    """
    Validated, structured output produced by the central Intent Resolution Engine.
    Represents complete natural-language understanding of the user request.
    """
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    intent_type: IntentType = Field(..., description="Primary taxonomy classification")
    intent_id: str = Field(..., description="Hierarchical intent identifier, e.g. app.launch, memory.remember")
    original_request: str = Field(..., description="Original raw prompt provided by the user")
    normalized_request: str = Field(..., description="Cleaned, normalized version of the request")
    resolved_goal: str = Field(..., description="Goal statement with context and pronoun references resolved")
    detected_language: Literal["en", "mr", "hi"] = Field(default="en", description="Detected language code")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0, description="Confidence in intent resolution")
    entities: List[Entity] = Field(default_factory=list, description="Extracted named entities")
    slots: Dict[str, Any] = Field(default_factory=dict, description="Extracted key-value parameters")
    missing_slots: List[str] = Field(default_factory=list, description="Required parameters that are absent")
    ambiguity_detected: bool = Field(default=False, description="Whether the request is ambiguous")
    ambiguity_reasons: List[str] = Field(default_factory=list, description="Specific ambiguities identified")
    requires_clarification: bool = Field(default=False, description="Whether clarification must precede execution")
    clarification_question: Optional[str] = Field(default=None, description="Suggested question to prompt the user")
    is_negated: bool = Field(default=False, description="Whether the directive contains negation (e.g. don't, nako)")
    is_follow_up: bool = Field(default=False, description="Whether the request is a follow-up to prior turns")
    context_references: Dict[str, Any] = Field(default_factory=dict, description="Resolved references from context")
    classification_source: Literal["deterministic", "model_assisted"] = Field(
        default="deterministic", description="Engine that produced this classification"
    )
    is_supported: bool = Field(default=True, description="Whether FUSION-AI possesses tools to execute this intent")
    unsupported_reason: Optional[str] = Field(default=None, description="Truthful reason if unsupported")
    suggested_action: Optional[str] = Field(default=None, description="ToolRegistry action name if applicable")
    suggested_specialist: Optional[str] = Field(default=None, description="Specialist name if applicable")

    def to_dict(self) -> Dict[str, Any]:
        """Serializes the result to a clean dictionary."""
        return {
            "intent_type": self.intent_type.value,
            "intent_id": self.intent_id,
            "original_request": self.original_request,
            "normalized_request": self.normalized_request,
            "resolved_goal": self.resolved_goal,
            "detected_language": self.detected_language,
            "confidence": self.confidence,
            "entities": [e.model_dump() for e in self.entities],
            "slots": self.slots,
            "missing_slots": self.missing_slots,
            "ambiguity_detected": self.ambiguity_detected,
            "ambiguity_reasons": self.ambiguity_reasons,
            "requires_clarification": self.requires_clarification,
            "clarification_question": self.clarification_question,
            "is_negated": self.is_negated,
            "is_follow_up": self.is_follow_up,
            "context_references": self.context_references,
            "classification_source": self.classification_source,
            "is_supported": self.is_supported,
            "unsupported_reason": self.unsupported_reason,
            "suggested_action": self.suggested_action,
            "suggested_specialist": self.suggested_specialist,
        }

