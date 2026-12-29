import asyncio
import json
import os
from typing import Any

from mcp import Client

MCP_URL = os.getenv("MCP_URL", "http://127.0.0.1:8001/mcp")


class NexCordMCPClient:
    """Calls NexCord's own MCP server. `target` is a URL, or a server object in tests."""

    target: Any = MCP_URL

    async def _call(self, tool: str, arguments: dict):
        async with Client(self.target) as client:
            return await client.call_tool(tool, arguments)

    def call(self, tool: str, arguments: dict) -> dict:
        """The tool's JSON result. Any failure comes back as `success: False`."""
        try:
            result = asyncio.run(self._call(tool, arguments))
        except Exception as exc:
            return {"success": False, "error": f"The MCP server could not be reached: {exc}"}
        if getattr(result, "is_error", False) or not result.content:
            return {"success": False, "error": f"The MCP tool {tool} failed."}
        return json.loads(result.content[0].text)
