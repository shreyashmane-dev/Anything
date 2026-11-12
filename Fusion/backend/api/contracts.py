"""
FUSION-AI — Centralized API Contracts & Validation Foundation (Phase 1C)
Defines strongly typed, bounded, and validated Pydantic models for all API domains.
Ensures uniform request validation, clean whitespace stripping, and backward-compatible schemas.
"""

from typing import Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class BaseContractModel(BaseModel):
    """Base Pydantic model enforcing whitespace trimming and permissive extra field handling for backward compatibility."""
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="ignore",
        validate_assignment=True,
    )


# ── Domain Types & Literals ─────────────────────────────────────────
LanguageCode = Literal["en", "mr", "hi"]
OutputLanguageCode = Literal["en", "mr", "hi", "match_input"]
VoiceActivationMode = Literal["ptt", "continuous", "wake_word"]
LanguageDetectionMode = Literal["auto", "manual", "hybrid"]
ProductivityType = Literal["task", "reminder", "note", "briefing"]
MemoryCategory = Literal["personal", "preference", "fact", "context", "task", "project", "general"]
MemoryPrivacy = Literal["public", "private", "encrypted", "sensitive"]
WebSocketMessageType = Literal["ping", "hologram_query", "audio_level"]
ThemeMode = Literal["dark", "light", "cyberpunk", "system"]


# ── 1. Chat & Multi-Agent Directive Contracts ───────────────────────
class ChatDirectiveRequest(BaseContractModel):
    prompt: str = Field(..., min_length=1, max_length=10000, description="User instruction or directive")
    language: Optional[LanguageCode] = Field(default="en", description="Interaction language: en, mr, or hi")
    conversation_id: Optional[str] = Field(default=None, max_length=128, description="Optional persistent conversation thread ID")
    conversation_context: Optional[List[Dict[str, Any]]] = Field(default=None, description="Optional prior messages for context")
    context: Optional[Dict[str, Any]] = Field(default=None, description="Optional conversational or execution context")


class ConfirmActionRequest(BaseContractModel):
    task_id: str = Field(..., min_length=1, max_length=128, description="Unique task identifier to confirm or cancel")
    step_number: Optional[int] = Field(default=1, ge=1, description="Step number being authorized")
    approved: bool = Field(default=True, description="Whether the user approves the execution step")
    action: Optional[str] = Field(default=None, max_length=255, description="Optional action identifier")


# Backward compatibility aliases for agents router
ChatRequest = ChatDirectiveRequest
ConfirmRequest = ConfirmActionRequest


# ── 2. Conversations Contracts ──────────────────────────────────────
class CreateConversationRequest(BaseContractModel):
    title: Optional[str] = Field(default="New Conversation", max_length=200, description="Thread title")


class SendMessageRequest(BaseContractModel):
    content: str = Field(..., min_length=1, max_length=20000, description="Message text")
    language: Optional[LanguageCode] = Field(default="en", description="Message language")


# ── 3. Authentication & Session Contracts ───────────────────────────
class LoginRequest(BaseContractModel):
    email: str = Field(..., min_length=3, max_length=255, description="User email address or login identifier")
    password: str = Field(..., min_length=1, max_length=1024, description="User password")
    remember_me: Optional[bool] = Field(default=False, description="Extend session duration if True")


class RegisterRequest(BaseContractModel):
    email: str = Field(..., min_length=3, max_length=255, description="User email address")
    password: str = Field(..., min_length=6, max_length=1024, description="Password (at least 6 characters)")
    display_name: Optional[str] = Field(default=None, max_length=100, description="Optional display name")


class BootstrapRequest(BaseContractModel):
    challenge: str = Field(..., min_length=16, max_length=128, description="Single-use ephemeral bootstrap token")


# ── 4. Settings & Preferences Contracts ─────────────────────────────
class SettingsUpdateRequest(BaseContractModel):
    theme: Optional[str] = Field(default=None, max_length=50)
    language: Optional[LanguageCode] = None
    voice_rate: Optional[float] = Field(default=None, ge=0.25, le=4.0)
    voice_pitch: Optional[float] = Field(default=None, ge=0.25, le=4.0)
    ai_provider: Optional[str] = Field(default=None, max_length=100)
    ai_model: Optional[str] = Field(default=None, max_length=100)
    notifications_enabled: Optional[bool] = None
    sound_enabled: Optional[bool] = None
    auto_start: Optional[bool] = None
    voice_activation_mode: Optional[VoiceActivationMode] = None
    wake_phrase: Optional[str] = Field(default=None, max_length=100)
    auto_interrupt: Optional[bool] = None
    voice_recognition_locale: Optional[str] = Field(default=None, max_length=20)
    language_detection_mode: Optional[LanguageDetectionMode] = None
    output_language: Optional[OutputLanguageCode] = None
    tts_voice: Optional[str] = Field(default=None, max_length=100)
    tts_speed: Optional[float] = Field(default=None, ge=0.25, le=4.0)
    tts_pitch: Optional[float] = Field(default=None, ge=0.25, le=4.0)
    openai_enabled: Optional[bool] = None
    openai_model: Optional[str] = Field(default=None, max_length=100)
    openai_monthly_allowance_inr: Optional[float] = Field(default=None, ge=0.0, le=100000.0)
    openai_warning_threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    openai_api_key: Optional[str] = Field(default=None, max_length=300)
    gemini_api_key: Optional[str] = Field(default=None, max_length=300)
    gemini_model: Optional[str] = Field(default=None, max_length=100)
    groq_api_key: Optional[str] = Field(default=None, max_length=300)
    groq_model: Optional[str] = Field(default=None, max_length=100)

    @field_validator("voice_activation_mode", mode="before")
    @classmethod
    def _normalize_voice_activation_mode(cls, v: Any) -> Any:
        if isinstance(v, str):
            norm = v.strip().lower()
            if not norm:
                return None
            if norm in {"wakeword", "wake-word", "wake word"}:
                return "wake_word"
            return norm
        return v

    @field_validator("output_language", mode="before")
    @classmethod
    def _normalize_output_language(cls, v: Any) -> Any:
        if isinstance(v, str):
            norm = v.strip().lower()
            if not norm:
                return None
            if norm in {"auto", "match", "match-input", "match input"}:
                return "match_input"
            return norm
        return v


class OpenAIAllowanceRequest(BaseContractModel):
    allowance_inr: float = Field(..., ge=0.0, le=100000.0, description="Monthly INR spend cap")


class ProfileUpdateRequest(BaseContractModel):
    username: Optional[str] = Field(default=None, min_length=1, max_length=100)
    role: Optional[str] = Field(default=None, max_length=50)


class AIProviderTestRequest(BaseContractModel):
    provider: str = Field(..., min_length=1, max_length=100)
    base_url: Optional[str] = Field(default=None, max_length=500)
    api_key: Optional[str] = Field(default=None, max_length=500)
    model: Optional[str] = Field(default=None, max_length=100)


TestAIProviderRequest = AIProviderTestRequest


# ── 5. Productivity Contracts ───────────────────────────────────────
class CreateProductivityItemRequest(BaseContractModel):
    title: str = Field(..., min_length=1, max_length=300, description="Item title")
    content: Optional[str] = Field(default="", max_length=10000, description="Item details or markdown notes")
    type: ProductivityType = Field(default="task", description="Item category: task, reminder, note, briefing")
    due_at: Optional[str] = Field(default=None, max_length=50, description="ISO-8601 due datetime string")


class UpdateProductivityItemRequest(BaseContractModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    content: Optional[str] = Field(default=None, max_length=10000)
    is_completed: Optional[bool] = None
    due_at: Optional[str] = Field(default=None, max_length=50)


class ReminderRequest(BaseContractModel):
    title: str = Field(..., min_length=1, max_length=300, description="Reminder subject")
    content: Optional[str] = Field(default="", max_length=5000, description="Optional reminder notes")


class NoteRequest(BaseContractModel):
    title: str = Field(..., min_length=1, max_length=300, description="Note title")
    content: str = Field(..., min_length=1, max_length=10000, description="Note content")


CreateItemRequest = CreateProductivityItemRequest


# ── 6. Memory Contracts ─────────────────────────────────────────────
class MemoryItemRequest(BaseContractModel):
    title: Optional[str] = Field(default=None, max_length=200)
    key: Optional[str] = Field(default=None, max_length=200)
    content: str = Field(..., min_length=1, max_length=20000, description="Memory content")
    category: Optional[str] = Field(default="general", max_length=50)
    privacy: Optional[str] = Field(default="private", max_length=50)


class UpdateMemoryRequest(BaseContractModel):
    title: Optional[str] = Field(default=None, max_length=200)
    key: Optional[str] = Field(default=None, max_length=200)
    content: Optional[str] = Field(default=None, min_length=1, max_length=20000)
    category: Optional[str] = Field(default=None, max_length=50)
    privacy: Optional[str] = Field(default=None, max_length=50)


class CorrectMemoryRequest(BaseContractModel):
    memory_id: str = Field(..., min_length=1, max_length=100)
    new_content: str = Field(..., min_length=1, max_length=20000)
    reason: Optional[str] = Field(default="user_correction", max_length=500)


class RetrieveContextRequest(BaseContractModel):
    query: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[str] = Field(default=None, max_length=100)
    project_id: Optional[str] = Field(default=None, max_length=100)
    limit: Optional[int] = Field(default=6, ge=1, le=50)


class ContactUpsertRequest(BaseContractModel):
    name: str = Field(..., min_length=1, max_length=80)
    phone: str = Field(..., min_length=6, max_length=40)
    notes: Optional[str] = Field(default="", max_length=500)


class ContactUpdateRequest(BaseContractModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    phone: Optional[str] = Field(default=None, min_length=6, max_length=40)
    notes: Optional[str] = Field(default=None, max_length=500)


# ── 8. Phase 4: Intent Resolution & NLU Contracts ────────────────────
class ResolveIntentRequest(BaseContractModel):
    prompt: str = Field(..., min_length=1, max_length=10000, description="Natural language prompt to resolve")
    language: Optional[LanguageCode] = Field(default=None, description="Optional language hint: en, mr, or hi")
    conversation_context: Optional[List[Dict[str, Any]]] = Field(default=None, description="Recent conversation turns")
    allow_model_assisted: Optional[bool] = Field(default=False, description="Whether to allow model-assisted resolution if configured")


# ── 7. Device Apps & Host Launch Contracts ──────────────────────────
class AppLaunchRequest(BaseContractModel):
    app_id: Optional[str] = Field(default=None, max_length=255)
    name: Optional[str] = Field(default=None, max_length=255)
    application: Optional[str] = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def validate_has_identifier(self) -> "AppLaunchRequest":
        if not (self.app_id or self.name or self.application):
            raise ValueError("At least one of app_id, name, or application must be provided")
        return self


class InstallPackageRequest(BaseContractModel):
    package_id: str = Field(..., min_length=1, max_length=255, description="Winget package ID")
    confirmed: bool = Field(default=False, description="Explicit confirmation gate")


class ScanRequest(BaseContractModel):
    force: bool = Field(default=True)
    background: bool = Field(default=False)


class LaunchAppRequest(BaseContractModel):
    application: str = Field(..., min_length=1, max_length=255, description="Executable name or alias")


# ── 8. Android & Companion Device Contracts ─────────────────────────
class PairRequest(BaseContractModel):
    device_name: str = Field(..., min_length=1, max_length=100)
    device_type: Optional[str] = Field(default="android", max_length=50)


class VerifyPairRequest(BaseContractModel):
    pairing_code: str = Field(..., min_length=4, max_length=32)
    device_name: Optional[str] = Field(default="Android Companion", max_length=100)


class DeviceActionRequest(BaseContractModel):
    action: str = Field(..., min_length=1, max_length=100)
    device_id: Optional[str] = Field(default=None, max_length=128)
    serial: Optional[str] = Field(default=None, max_length=128)
    payload: Optional[Dict[str, Any]] = None


class SyncConfigRequest(BaseContractModel):
    sync_contacts: Optional[bool] = True
    sync_sms: Optional[bool] = True
    sync_notifications: Optional[bool] = True


# ── 9. Voice & Speech Contracts ─────────────────────────────────────
class TTSRequest(BaseContractModel):
    text: str = Field(..., min_length=1, max_length=5000, description="Text to synthesize into speech")
    language: Optional[LanguageCode] = Field(default="en", description="Speech language: en, mr, or hi")
    voice: Optional[str] = Field(default=None, max_length=120, description="Optional neural or local voice name")
    rate: Optional[float] = Field(default=1.0, ge=0.25, le=4.0, description="Speech speed multiplier")
    pitch: Optional[float] = Field(default=1.0, ge=0.25, le=4.0, description="Speech pitch multiplier")
    provider: Optional[str] = Field(default=None, max_length=40, description="Optional TTS provider override")


class VoiceCommandRequest(BaseContractModel):
    audio_base64: Optional[str] = Field(default=None, max_length=25000000, description="Base64 encoded audio buffer")
    transcript: Optional[str] = Field(default=None, max_length=10000, description="Optional pre-transcribed text")
    instruction: Optional[str] = Field(default=None, max_length=10000, description="Alias for transcript")
    language: Optional[LanguageCode] = Field(default="en", description="Interaction language")
    synthesize_response: bool = Field(default=True, description="Whether to generate TTS audio response")


class WakeWordToggleRequest(BaseContractModel):
    enabled: bool = Field(..., description="Whether hands-free wake-word detection is enabled")
    sensitivity: Optional[float] = Field(default=0.5, ge=0.0, le=1.0, description="Wake-word sensitivity")


# ── 10. File Management Contracts ───────────────────────────────────
class CreateFolderRequest(BaseContractModel):
    path: str = Field(default="", max_length=1024)
    folder_name: str = Field(..., min_length=1, max_length=255)


class RenameRequest(BaseContractModel):
    old_path: str = Field(..., min_length=1, max_length=1024)
    new_name: str = Field(..., min_length=1, max_length=255)


class DeleteRequest(BaseContractModel):
    path: str = Field(..., min_length=1, max_length=1024)


class OpenFileRequest(BaseContractModel):
    path: str = Field(..., min_length=1, max_length=1024)


# ── 11. Research Contracts ──────────────────────────────────────────
class ResearchQueryRequest(BaseContractModel):
    topic: str = Field(..., min_length=1, max_length=500)
    mode: Optional[Literal["offline", "online"]] = Field(default="offline")
    depth: Optional[Literal["summary", "detailed", "comparison"]] = Field(default="detailed")


class SaveResearchRequest(BaseContractModel):
    topic: str = Field(..., min_length=1, max_length=500)
    findings: Dict[str, Any]
    comparison: Optional[Dict[str, Any]] = None


# ── 12. Automation & Tasks Contracts ────────────────────────────────
class RecordStartRequest(BaseContractModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(default="", max_length=1000)
    trigger_keyword: Optional[str] = Field(default="", max_length=100)


class RecordStepRequest(BaseContractModel):
    session_id: str = Field(..., min_length=1, max_length=128)
    specialist: str = Field(..., min_length=1, max_length=100)
    action: str = Field(..., min_length=1, max_length=100)
    parameters: Optional[Dict[str, Any]] = None


class RecordStopRequest(BaseContractModel):
    session_id: str = Field(..., min_length=1, max_length=128)


class RetryTaskRequest(BaseContractModel):
    task_id: str = Field(..., min_length=1, max_length=128)


class CancelTaskRequest(BaseContractModel):
    task_id: str = Field(..., min_length=1, max_length=128)


class ProvideTaskInputRequest(BaseContractModel):
    task_id: Optional[str] = Field(default=None, max_length=128, description="Task ID if not in path")
    input_data: Optional[Dict[str, Any]] = Field(default=None, description="Key-value slot inputs")
    content: Optional[str] = Field(default=None, max_length=5000, description="Raw natural language continuation or text input")


class ConfirmTaskStepRequest(BaseContractModel):
    task_id: Optional[str] = Field(default=None, max_length=128, description="Task ID if not in path")
    step_number: Optional[int] = Field(default=None, ge=1, description="Step number to confirm")
    confirmed: bool = Field(default=True, description="True to confirm and execute, False to reject")
    action: Optional[str] = Field(default=None, max_length=255, description="Expected action being authorized")
    parameters: Optional[Dict[str, Any]] = Field(default=None, description="Expected validated parameters being authorized")


# ── 13. Storage Management Contracts ────────────────────────────────
class ValidatePathRequest(BaseContractModel):
    path: str = Field(..., min_length=1, max_length=1024)


class MigrateStorageRequest(BaseContractModel):
    destination_path: str = Field(..., min_length=1, max_length=1024)


class RestoreBackupRequest(BaseContractModel):
    archive_path: str = Field(..., min_length=1, max_length=1024)


# ── 14. Real-Time WebSocket Message Contracts ───────────────────────
class WebSocketIncomingMessage(BaseContractModel):
    type: WebSocketMessageType = Field(..., description="Message type: ping, hologram_query, or audio_level")
    level: Optional[float] = Field(default=0.0, ge=0.0, le=1.0, description="Normalized audio level between 0.0 and 1.0")
    timestamp: Optional[float] = Field(default=None, description="Client timestamp")


# ── 15. Tool Engine & Verification Contracts (Phase 6) ─────────────
class ExecuteToolRequest(BaseContractModel):
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Tool execution arguments")
    confirmed: bool = Field(default=False, description="Explicit operator authorization for Category C sensitive tools")
    idempotency_key: Optional[str] = Field(default=None, max_length=128, description="Unique idempotency token")
    task_id: Optional[str] = Field(default=None, max_length=128, description="Associated task identifier")


# ── 16. MCP Integration & Controlled Agent Contracts (Phase 7) ─────
class RegisterMcpServerRequest(BaseContractModel):
    id: str = Field(..., min_length=1, max_length=64, description="Unique server ID")
    name: str = Field(..., min_length=1, max_length=128, description="Server display name")
    description: str = Field(default="", max_length=500, description="Server description")
    transport_type: str = Field(default="stdio", description="Transport type: stdio or sse")
    endpoint_or_command: str = Field(..., min_length=1, max_length=500, description="Command executable or endpoint URL")
    args: List[str] = Field(default_factory=list, description="Command arguments")
    env: Dict[str, str] = Field(default_factory=dict, description="Environment variables")
    auth_type: str = Field(default="none", max_length=32, description="Authentication type")


class UpdateMcpTrustRequest(BaseContractModel):
    trust_status: str = Field(..., description="Target trust state: APPROVED, UNTRUSTED, DISABLED, REVOKED, etc.")
    reason: str = Field(default="", max_length=500, description="Operator reason for state change")


class ReadMcpResourceRequest(BaseContractModel):
    uri: str = Field(..., min_length=1, max_length=500, description="Resource URI to read")


class GetMcpPromptRequest(BaseContractModel):
    name: str = Field(..., min_length=1, max_length=128, description="Prompt template name")
    arguments: Dict[str, Any] = Field(default_factory=dict, description="Template argument substitutions")


class ExecuteAgentTaskRequest(BaseContractModel):
    objective: str = Field(..., min_length=1, max_length=1000, description="Subtask objective")
    task_id: Optional[str] = Field(default=None, max_length=64, description="Optional parent task identifier")
    allowed_tools: List[str] = Field(default_factory=list, description="Permitted tool identifiers")
    allowed_servers: List[str] = Field(default_factory=list, description="Permitted MCP server identifiers")
    max_steps: int = Field(default=10, ge=1, le=50, description="Step ceiling")
    max_tool_calls: int = Field(default=15, ge=1, le=100, description="Tool call ceiling")
    max_duration_seconds: int = Field(default=60, ge=5, le=300, description="Maximum execution timeout")
    steps: List[Dict[str, Any]] = Field(default_factory=list, description="Planned execution steps")


# ── 17. Cross-Device & Platform Contracts (Phase 8) ───────────────
class RegisterDeviceRequest(BaseContractModel):
    device_id: Optional[str] = Field(default=None, max_length=64, description="Unique client device ID")
    device_name: str = Field(..., min_length=1, max_length=128, description="Device label")
    device_type: str = Field(default="browser", max_length=32, description="Form factor: desktop, mobile, tablet, browser")
    platform_name: str = Field(default="web", max_length=32, description="OS target: windows, android, web, linux, macos")
    capabilities: List[str] = Field(default_factory=list, description="Client capabilities list")
    client_version: Optional[str] = Field(default="4.0.0", max_length=32)
    ip_address: Optional[str] = Field(default=None, max_length=64)
    user_agent: Optional[str] = Field(default=None, max_length=500)


class DeviceHeartbeatRequest(BaseContractModel):
    device_id: str = Field(..., min_length=1, max_length=64, description="Registered device ID")
    telemetry: Optional[Dict[str, Any]] = Field(default=None, description="Optional real-time device telemetry")


class CrossDeviceNotifyRequest(BaseContractModel):
    title: str = Field(..., min_length=1, max_length=200, description="Notification header")
    body: str = Field(..., min_length=1, max_length=1000, description="Notification message")
    urgency: Optional[Literal["low", "normal", "high"]] = Field(default="normal")
    target_device_id: Optional[str] = Field(default=None, max_length=64, description="Optional target device ID (defaults to host)")
    idempotency_key: Optional[str] = Field(default=None, max_length=128, description="Deduplication key for notification retry safety")


# ── 18. Durable Automation & Reminders Contracts (Phase 10) ────────
class CreateReminderRequest(BaseContractModel):
    title: str = Field(..., min_length=1, max_length=200, description="Reminder subject or task")
    description: Optional[str] = Field(default="", max_length=1000, description="Optional details")
    scheduled_at: Optional[str] = Field(default=None, description="ISO-8601 target timestamp")
    timezone: Optional[str] = Field(default="UTC", max_length=64, description="Timezone name or offset")
    recurrence_type: Optional[str] = Field(default="none", description="none, daily, weekly, weekdays, monthly, custom")
    recurrence_rule: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Recurrence parameters")


class UpdateReminderRequest(BaseContractModel):
    title: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = Field(default=None, max_length=1000)
    scheduled_at: Optional[str] = Field(default=None)
    timezone: Optional[str] = Field(default=None, max_length=64)
    recurrence_type: Optional[str] = Field(default=None)
    recurrence_rule: Optional[Dict[str, Any]] = Field(default=None)


class SnoozeReminderRequest(BaseContractModel):
    minutes: int = Field(default=10, ge=1, le=1440, description="Minutes to postpone reminder")


class CreateScheduledAutomationRequest(BaseContractModel):
    name: str = Field(..., min_length=1, max_length=128, description="Automation display name")
    tool_name: str = Field(..., min_length=1, max_length=64, description="Registered tool identifier")
    tool_params: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Tool execution parameters")
    description: Optional[str] = Field(default="", max_length=500, description="Optional description")
    schedule_type: Optional[Literal["once", "recurring"]] = Field(default="once")
    recurrence_rule: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Recurrence rule dictionary")
    scheduled_at: Optional[str] = Field(default=None, description="Initial ISO timestamp")
    timezone: Optional[str] = Field(default="UTC", max_length=64)
    max_retries: Optional[int] = Field(default=0, ge=0, le=5)
    retry_backoff_seconds: Optional[int] = Field(default=30, ge=5, le=3600)
    concurrency_policy: Optional[Literal["FORBID_OVERLAP", "ALLOW_OVERLAP"]] = Field(default="FORBID_OVERLAP")


class ConfirmAutomationRequest(BaseContractModel):
    token: str = Field(..., min_length=1, max_length=128, description="Confirmation token")
    confirmed: bool = Field(default=True, description="Whether operator authorizes execution")


# ── 19. Multi-Agent Supervisor Contracts (Phase 11) ─────────────────
class ExecuteWorkflowRequest(BaseContractModel):
    prompt: Optional[str] = Field(default="", max_length=5000, description="Task directive to decompose and coordinate")
    workflow_plan: Optional[Dict[str, Any]] = Field(default=None, description="Pre-constructed WorkflowPlan dictionary")
    confirmed_subtask_id: Optional[str] = Field(default=None, max_length=128, description="Subtask ID being authorized for execution")


class CancelWorkflowRequest(BaseContractModel):
    reason: Optional[str] = Field(default="Cancelled by user", max_length=500, description="Cancellation reason")


class DecomposeTaskRequest(BaseContractModel):
    prompt: str = Field(..., min_length=1, max_length=5000, description="Complex directive to decompose into subtask DAG")
