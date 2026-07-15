"""HTTP client for the UniFi agent service.

Copied (near verbatim) from the ``homelab`` monorepo's
``homelab_core.agent.remote.RemoteAgentClient``. The UniFi agent speaks a
small bespoke JSON-over-HTTP contract (``/run``, ``/monitor``, ``/health``,
``/meta``, ``/rpc``) rather than A2A or MCP, so this client stays a thin
wrapper around that contract.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from homelab_control.events import EventBus, get_event_bus
from homelab_control.protocol import AgentResult, Health, MonitorJob, MonitorResult


class RemoteAgentClient:
    """HTTP client that speaks the UniFi agent service's bespoke API."""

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
        self.framework = framework or "remote"
        self.base_url = base_url.rstrip("/")
        self.events = events or get_event_bus()
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(base_url=self.base_url, timeout=timeout)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        started = time.perf_counter()
        try:
            resp = await self._client.request(method, path, **kwargs)
            resp.raise_for_status()
            data = resp.json()
            await self.events.emit_type(
                "agent.call",
                source="unifi-remote-client",
                target=self.name,
                payload={"method": method, "path": path, "remote": True},
                duration_ms=(time.perf_counter() - started) * 1000,
            )
            return data
        except Exception as exc:  # noqa: BLE001
            await self.events.emit_type(
                "agent.call",
                source="unifi-remote-client",
                target=self.name,
                error=str(exc),
                payload={"method": method, "path": path, "remote": True},
            )
            raise

    async def run(self, message: str, context: dict[str, Any] | None = None) -> AgentResult:
        data = await self._request(
            "POST",
            "/run",
            json={"message": message, "context": context or {}},
        )
        return AgentResult.model_validate(data)

    async def monitor(self, job: MonitorJob) -> MonitorResult:
        data = await self._request("POST", "/monitor", json=job.model_dump())
        return MonitorResult.model_validate(data)

    async def health(self) -> Health:
        data = await self._request("GET", "/health")
        return Health.model_validate(data)

    async def meta(self) -> dict[str, Any]:
        return await self._request("GET", "/meta")

    async def rpc(self, method: str, **kwargs: Any) -> Any:
        """Remote procedure call for agent-specific methods."""
        return await self._request(
            "POST",
            "/rpc",
            json={"method": method, "kwargs": kwargs},
        )
