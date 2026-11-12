"""
FUSION-AI — Model Context Protocol (MCP) & Controlled Agent Execution Subsystem (Phase 7)
"""

from backend.core.mcp.contracts import (
    McpCapabilityType,
    McpPromptDefinition,
    McpResourceDefinition,
    McpServerConfig,
    McpToolDefinition,
    McpTransportType,
    McpTrustStatus,
    ControlledAgentContract,
    AgentExecutionResult,
    AgentStepRecord,
)
from backend.core.mcp.client import McpClient, McpProtocolError
from backend.core.mcp.trust import McpTrustManager, McpSecuritySanitizer, McpTrustError
from backend.core.mcp.adapter import McpToolAdapter
from backend.core.mcp.agent import (
    ControlledAgentRunner,
    AgentExecutionLimitExceeded,
    AgentPermissionDenied,
)
from backend.core.mcp.manager import McpServerManager, get_mcp_manager
from backend.core.mcp.mock_server import MockMcpServerCore

__all__ = [
    "McpCapabilityType",
    "McpPromptDefinition",
    "McpResourceDefinition",
    "McpServerConfig",
    "McpToolDefinition",
    "McpTransportType",
    "McpTrustStatus",
    "ControlledAgentContract",
    "AgentExecutionResult",
    "AgentStepRecord",
    "McpClient",
    "McpProtocolError",
    "McpTrustManager",
    "McpSecuritySanitizer",
    "McpTrustError",
    "McpToolAdapter",
    "ControlledAgentRunner",
    "AgentExecutionLimitExceeded",
    "AgentPermissionDenied",
    "McpServerManager",
    "get_mcp_manager",
    "MockMcpServerCore",
]
