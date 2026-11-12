"""
FUSION-AI — Model Context Protocol (MCP) & Controlled Agent Contracts (Phase 7)
Defines Pydantic v2 schemas for MCP server configurations, trust lifecycles,
capability discovery, JSON-RPC 2.0 protocol contracts, and controlled agent execution boundaries.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class McpTrustStatus(str, Enum):
    """Authoritative trust states for external MCP servers."""
    DISCOVERED = "DISCOVERED"
    UNTRUSTED = "UNTRUSTED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    APPROVED = "APPROVED"
    DISABLED = "DISABLED"
    REVOKED = "REVOKED"
    ERROR = "ERROR"


class McpTransportType(str, Enum):
    """Supported MCP transport protocols."""
    STDIO = "stdio"
    SSE = "sse"
    HTTP = "http"
    CUSTOM = "custom"


class McpCapabilityType(str, Enum):
    """Categorization of discovered MCP capabilities."""
    TOOL = "tool"
    RESOURCE = "resource"
    PROMPT = "prompt"


class McpServerConfig(BaseModel):
    """Configuration record for an external MCP server."""
    id: str = Field(..., min_length=1, max_length=64, description="Unique server identifier")
    name: str = Field(..., min_length=1, max_length=128, description="Human-readable server name")
    description: str = Field(default="", max_length=500, description="Server description")
    transport_type: McpTransportType = Field(default=McpTransportType.STDIO, description="Transport protocol")
    endpoint_or_command: str = Field(..., min_length=1, max_length=500, description="Command executable or HTTP URL")
    args: List[str] = Field(default_factory=list, description="Command line arguments for stdio transport")
    env: Dict[str, str] = Field(default_factory=dict, description="Environment variables (secrets redacted)")
    auth_type: str = Field(default="none", max_length=32, description="Authentication scheme")
    auth_secret_ref: Optional[str] = Field(default=None, max_length=128, description="Reference to vault secret")
    trust_status: McpTrustStatus = Field(default=McpTrustStatus.UNTRUSTED, description="Server authorization status")
    is_enabled: bool = Field(default=True, description="Whether server is active")
    permission_policy: Dict[str, Any] = Field(default_factory=dict, description="Server-scoped permission constraints")
    created_by: str = Field(default="local_user", max_length=64, description="Creator user ID")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "transport_type": self.transport_type.value,
            "endpoint_or_command": self.endpoint_or_command,
            "args": self.args,
            "env": {k: "***REDACTED***" if "KEY" in k.upper() or "SECRET" in k.upper() or "TOKEN" in k.upper() else v for k, v in self.env.items()},
            "auth_type": self.auth_type,
            "trust_status": self.trust_status.value,
            "is_enabled": self.is_enabled,
            "permission_policy": self.permission_policy,
            "created_by": self.created_by,
        }


class McpToolDefinition(BaseModel):
    """Specification of a tool discovered from an MCP server."""
    server_id: str = Field(..., description="Originating server identifier")
    name: str = Field(..., description="Unique internal tool identifier")
    original_name: str = Field(..., description="Tool name declared by MCP server")
    description: str = Field(default="", description="Tool documentation")
    input_schema: Dict[str, Any] = Field(default_factory=dict, description="JSON Schema for input parameters")
    risk_level: str = Field(default="LOW", description="Evaluated risk classification (LOW/MEDIUM/HIGH/CRITICAL)")
    requires_confirmation: bool = Field(default=False, description="Whether execution mandates operator approval")
    is_enabled: bool = Field(default=True, description="Whether tool is currently runnable")


class McpResourceDefinition(BaseModel):
    """Specification of a contextual resource exposed by an MCP server."""
    server_id: str = Field(..., description="Originating server identifier")
    uri: str = Field(..., description="Resource URI")
    name: str = Field(..., description="Human-readable resource name")
    description: str = Field(default="", description="Resource description")
    mime_type: Optional[str] = Field(default="text/plain", description="MIME type of resource content")


class McpPromptDefinition(BaseModel):
    """Specification of a prompt template exposed by an MCP server."""
    server_id: str = Field(..., description="Originating server identifier")
    name: str = Field(..., description="Prompt name")
    description: str = Field(default="", description="Prompt purpose")
    arguments: List[Dict[str, Any]] = Field(default_factory=list, description="Template argument definitions")


class ControlledAgentContract(BaseModel):
    """
    Execution contract governing a bounded controlled agent.
    Enforces task isolation, step ceilings, tool allowlists, and execution timeouts.
    """
    agent_id: str = Field(..., min_length=1, max_length=64, description="Unique agent execution identifier")
    task_id: str = Field(..., min_length=1, max_length=64, description="Originating parent task identifier")
    user_id: str = Field(..., min_length=1, max_length=64, description="Owner user identifier")
    objective: str = Field(..., min_length=1, max_length=1000, description="Bounded subtask objective")
    allowed_tools: List[str] = Field(default_factory=list, description="Strict allowlist of permitted tool IDs")
    allowed_servers: List[str] = Field(default_factory=list, description="Strict allowlist of permitted MCP servers")
    max_steps: int = Field(default=10, ge=1, le=50, description="Maximum execution step ceiling")
    max_tool_calls: int = Field(default=15, ge=1, le=100, description="Maximum tool invocation budget")
    max_duration_seconds: int = Field(default=60, ge=5, le=300, description="Hard timeout ceiling")


class AgentStepRecord(BaseModel):
    """Audit record of an individual step taken by a controlled agent."""
    step_number: int
    thought: str
    tool_id: Optional[str] = None
    parameters: Dict[str, Any] = Field(default_factory=dict)
    output: Any = None
    success: bool = True
    error: Optional[str] = None
    duration_ms: float = 0.0


class AgentExecutionResult(BaseModel):
    """Final outcome returned by a controlled agent run."""
    agent_id: str
    task_id: str
    status: str
    steps_executed: int
    tool_calls_executed: int
    execution_time_seconds: float
    output: Dict[str, Any] = Field(default_factory=dict)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    error: Optional[str] = None
