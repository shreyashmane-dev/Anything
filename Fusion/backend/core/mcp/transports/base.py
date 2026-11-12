"""
FUSION-AI — Model Context Protocol (MCP) Transport Interface
Abstract base class defining transport communication lifecycle for MCP clients.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional


class McpTransportError(Exception):
    """Raised when an MCP transport layer fails to connect, transmit, or parse messages."""
    pass


class McpTransportTimeoutError(McpTransportError):
    """Raised when an MCP transport operation times out."""
    pass


class McpTransportConnectionError(McpTransportError):
    """Raised when connection cannot be established or terminates unexpectedly."""
    pass


class McpTransport(ABC):
    """Abstract communication channel for JSON-RPC 2.0 MCP protocols."""

    @abstractmethod
    async def connect(self) -> None:
        """Establishes connection to the MCP server."""
        pass

    @abstractmethod
    async def disconnect(self) -> None:
        """Gracefully terminates connection and reaps any child processes."""
        pass

    @abstractmethod
    def is_connected(self) -> bool:
        """Returns True if the transport is actively connected."""
        pass

    @abstractmethod
    async def send_request(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: float = 30.0,
    ) -> Dict[str, Any]:
        """
        Sends a JSON-RPC 2.0 request and awaits the corresponding response.
        Raises McpTransportTimeoutError if the response is not received within timeout.
        """
        pass

    @abstractmethod
    async def send_notification(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Sends a JSON-RPC 2.0 one-way notification without expecting a response."""
        pass
