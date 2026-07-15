"""A2A (Agent2Agent) client for the Proxmox agent.

The full ``a2a-sdk`` client (``a2a.client.ClientFactory`` /
``create_client``) targets a specific SDK/transport version and pulls in a
fair amount of machinery (agent-card resolution, gRPC/REST/JSON-RPC
transport negotiation, streaming). To keep the control plane resilient to
that SDK's churn, this module implements the pragmatic alternative called
out in the spec: a thin ``httpx`` client that speaks the A2A JSON-RPC wire
format directly (``message/send``) and normalizes the response into our own
``AgentResult``. This is a valid A2A client from the wire's perspective —
any A2A-compliant server will accept it — and it keeps a hard dependency
surface of "httpx + JSON" instead of "whatever a2a-sdk looks like this
month".
"""

from __future__ import annotations

import time
import uuid
from typing import Any

import httpx

from homelab_control.events import EventBus, get_event_bus
from homelab_control.protocol import AgentResult, Health, MonitorJob, MonitorResult


class ProxmoxA2AClient:
    """Speaks the A2A protocol's JSON-RPC transport to the Proxmox agent."""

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
        self.framework = framework or "a2a"
        self.base_url = base_url.rstrip("/")
        self.events = events or get_event_bus()
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(base_url=self.base_url, timeout=timeout)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _rpc(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        started = time.perf_counter()
        payload = {
            "jsonrpc": "2.0",
            "id": str(uuid.uuid4()),
            "method": method,
            "params": params,
        }
        try:
            resp = await self._client.post("/", json=payload)
            resp.raise_for_status()
            data = resp.json()
            await self.events.emit_type(
                "agent.call",
                source="proxmox-a2a-client",
                target=self.name,
                payload={"method": method, "remote": True},
                duration_ms=(time.perf_counter() - started) * 1000,
            )
            if isinstance(data, dict) and data.get("error"):
                raise RuntimeError(str(data["error"]))
            result = data.get("result") if isinstance(data, dict) else data
            return result if isinstance(result, dict) else {"value": result}
        except Exception as exc:  # noqa: BLE001
            await self.events.emit_type(
                "agent.call",
                source="proxmox-a2a-client",
                target=self.name,
                error=str(exc),
                payload={"method": method, "remote": True},
            )
            raise

    @staticmethod
    def _extract_text(result: dict[str, Any]) -> str:
        """Pull the human-readable text out of an A2A Message/Task result.

        Handles both a bare ``Message`` result (``{"parts": [...]}``) and a
        ``Task`` result (``{"status": {"message": {"parts": [...]}}}``).
        """
        message = result.get("message") if isinstance(result.get("status"), dict) else None
        if message is None and isinstance(result.get("status"), dict):
            message = result["status"].get("message")
        container = message if isinstance(message, dict) else result
        parts = container.get("parts") if isinstance(container, dict) else None
        if isinstance(parts, list):
            texts = [
                p.get("text", "")
                for p in parts
                if isinstance(p, dict) and p.get("kind", "text") == "text"
            ]
            texts = [t for t in texts if t]
            if texts:
                return "\n".join(texts)
        return str(result)

    async def run(self, message: str, context: dict[str, Any] | None = None) -> AgentResult:
        params = {
            "message": {
                "role": "user",
                "parts": [{"kind": "text", "text": message}],
                "messageId": str(uuid.uuid4()),
                "metadata": context or {},
            }
        }
        result = await self._rpc("message/send", params)
        return AgentResult(
            agent=self.name,
            message=self._extract_text(result),
            data=result,
            framework=self.framework,
        )

    async def monitor(self, job: MonitorJob) -> MonitorResult:
        result = await self.run(f"run monitor job: {job.name}", job.params)
        return MonitorResult(agent=self.name, job=job.name, ok=True, summary=result.message)

    async def health(self) -> Health:
        resp = await self._client.get("/.well-known/agent-card.json")
        resp.raise_for_status()
        return Health(agent=self.name, healthy=True, details={"agent_card": resp.json()})
