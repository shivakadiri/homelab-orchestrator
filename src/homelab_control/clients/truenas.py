"""MCP (Model Context Protocol) client for the TrueNAS agent.

Primary path uses the ``mcp`` SDK's Streamable HTTP transport
(``streamablehttp_client`` + ``ClientSession.call_tool``) — the documented
way to call MCP tools over HTTP. If the SDK isn't importable, or the MCP
session handshake fails (e.g. a test double that only speaks plain JSON,
not the MCP protocol), this falls back to a pragmatic HTTP POST against a
documented ``/tools/{name}`` endpoint, per the spec's guidance that a full
MCP client is heavier than this control plane needs.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from homelab_control.events import EventBus, get_event_bus
from homelab_control.protocol import AgentResult, Health, MonitorJob, MonitorResult

try:
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    _MCP_AVAILABLE = True
except Exception:  # noqa: BLE001
    _MCP_AVAILABLE = False


class TrueNASMcpClient:
    """Calls the TrueNAS agent's tools over MCP, with an HTTP fallback."""

    def __init__(
        self,
        name: str,
        base_url: str,
        *,
        framework: str | None = None,
        events: EventBus | None = None,
        timeout: float = 120.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.name = name
        self.framework = framework or "mcp"
        self.base_url = base_url.rstrip("/")
        self.mcp_url = f"{self.base_url}/mcp"
        self.events = events or get_event_bus()
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(base_url=self.base_url, timeout=timeout)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _call_tool_mcp(self, tool: str, arguments: dict[str, Any]) -> Any:
        async with streamablehttp_client(self.mcp_url) as (read, write, _get_session_id):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool, arguments)
                if getattr(result, "isError", False):
                    raise RuntimeError(str(result.content))
                texts = [block.text for block in result.content if hasattr(block, "text")]
                return "\n".join(texts) if texts else result.content

    async def _call_tool_http(self, tool: str, arguments: dict[str, Any]) -> Any:
        resp = await self._client.post(f"/tools/{tool}", json=arguments)
        resp.raise_for_status()
        data = resp.json()
        return data.get("result", data) if isinstance(data, dict) else data

    async def _call_tool(self, tool: str, arguments: dict[str, Any]) -> Any:
        started = time.perf_counter()
        try:
            if _MCP_AVAILABLE:
                try:
                    result = await self._call_tool_mcp(tool, arguments)
                except Exception:
                    result = await self._call_tool_http(tool, arguments)
            else:
                result = await self._call_tool_http(tool, arguments)
            await self.events.emit_type(
                "agent.call",
                source="truenas-mcp-client",
                target=self.name,
                payload={"tool": tool, "remote": True},
                duration_ms=(time.perf_counter() - started) * 1000,
            )
            return result
        except Exception as exc:  # noqa: BLE001
            await self.events.emit_type(
                "agent.call",
                source="truenas-mcp-client",
                target=self.name,
                error=str(exc),
                payload={"tool": tool, "remote": True},
            )
            raise

    async def run(self, message: str, context: dict[str, Any] | None = None) -> AgentResult:
        result = await self._call_tool("chat", {"message": message, "context": context or {}})
        if isinstance(result, dict):
            text = str(result.get("message", result))
            data = result
        else:
            text = str(result)
            data = {"result": result}
        return AgentResult(agent=self.name, message=text, data=data, framework=self.framework)

    async def monitor(self, job: MonitorJob) -> MonitorResult:
        result = await self.run(f"run monitor job: {job.name}", job.params)
        return MonitorResult(agent=self.name, job=job.name, ok=True, summary=result.message)

    async def health(self) -> Health:
        resp = await self._client.get("/health")
        resp.raise_for_status()
        return Health.model_validate(resp.json())

    async def start_copy(self, source_path: str, dest_path: str | None = None) -> str:
        result = await self._call_tool(
            "start_copy", {"source_path": source_path, "dest_path": dest_path}
        )
        if isinstance(result, dict) and "workflow_id" in result:
            return str(result["workflow_id"])
        return str(result)
