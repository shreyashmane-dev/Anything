"""
FUSION-AI — Durable Scheduling & Automation Contracts (Phase 10)
Standardized Pydantic v2 schemas for reminders, scheduled automations,
recurrence configuration, and execution audit history.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class RecurrenceType(str, Enum):
    NONE = "none"
    DAILY = "daily"
    WEEKLY = "weekly"
    WEEKDAYS = "weekdays"
    MONTHLY = "monthly"
    CUSTOM = "custom"


class ScheduleStatus(str, Enum):
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    MISSED = "MISSED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"
    SNOOZED = "SNOOZED"
    ACKNOWLEDGED = "ACKNOWLEDGED"


class ExecutionStatus(str, Enum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    MISSED = "MISSED"
    RUNNING = "RUNNING"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"


class ExecutionType(str, Enum):
    REMINDER = "REMINDER"
    AUTOMATION = "AUTOMATION"


class ConcurrencyPolicy(str, Enum):
    FORBID_OVERLAP = "FORBID_OVERLAP"
    ALLOW_OVERLAP = "ALLOW_OVERLAP"


class RecurrenceRule(BaseModel):
    days_of_week: Optional[List[str]] = Field(default=None, description="e.g. ['MON', 'WED', 'FRI']")
    interval: int = Field(default=1, ge=1, description="Interval for repetition (e.g. every 2 weeks/days)")
    day_of_month: Optional[int] = Field(default=None, ge=1, le=31, description="Target day for monthly recurrence")
    time_of_day: Optional[str] = Field(default=None, description="HH:MM:SS format in specified timezone")
    end_date: Optional[str] = Field(default=None, description="Optional ISO expiration date")


class ReminderRecord(BaseModel):
    id: str
    user_id: str
    title: str
    description: Optional[str] = ""
    scheduled_at: str
    timezone: str = "UTC"
    recurrence_type: RecurrenceType = RecurrenceType.NONE
    recurrence_rule: Optional[Dict[str, Any]] = Field(default_factory=dict)
    status: ScheduleStatus = ScheduleStatus.PENDING
    acknowledged_at: Optional[str] = None
    snoozed_until: Optional[str] = None
    last_triggered_at: Optional[str] = None
    next_run_at: Optional[str] = None
    locked_at: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class AutomationRecord(BaseModel):
    id: str
    user_id: str
    name: str
    description: Optional[str] = ""
    tool_name: str
    tool_params: Dict[str, Any] = Field(default_factory=dict)
    schedule_type: str = "once"
    recurrence_rule: Optional[Dict[str, Any]] = Field(default_factory=dict)
    scheduled_at: Optional[str] = None
    timezone: str = "UTC"
    next_run_at: Optional[str] = None
    status: ScheduleStatus = ScheduleStatus.ACTIVE
    requires_confirmation: bool = False
    max_retries: int = 0
    retry_count: int = 0
    retry_backoff_seconds: int = 30
    concurrency_policy: ConcurrencyPolicy = ConcurrencyPolicy.FORBID_OVERLAP
    locked_at: Optional[str] = None
    last_run_at: Optional[str] = None
    last_status: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class ExecutionLogRecord(BaseModel):
    id: str
    item_id: str
    execution_type: ExecutionType
    user_id: str
    scheduled_time: str
    start_time: str
    end_time: Optional[str] = None
    status: ExecutionStatus
    result_json: Optional[Dict[str, Any]] = Field(default_factory=dict)
    error_message: Optional[str] = None
    retry_attempt: int = 0
    idempotency_key: Optional[str] = None
    created_at: Optional[str] = None


class SchedulerTelemetry(BaseModel):
    is_running: bool
    active_reminders: int
    active_automations: int
    total_executions: int
    last_tick_at: Optional[str] = None
    uptime_seconds: float = 0.0
