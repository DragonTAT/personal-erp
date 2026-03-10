from abc import ABC, abstractmethod
from mcp.server.fastmcp import FastMCP


class BaseModule(ABC):
    @abstractmethod
    def register(self, app: FastMCP) -> None:
        """Register this module's MCP tools onto the FastMCP app."""
