from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from homelab_control.app import create_app
from homelab_control.protocol import AgentResult, Health, MonitorJob, MonitorResult
from homelab_control.registry import AgentRegistry


class StubAgentClient:
    """Fake AgentClient used to test the FastAPI routes without real agents."""

    def __init__(self, name: str, framework: str) -> None:
        self.name = name
        self.framework = framework
        self.base_url = f"http://{name}"

    async def run(self, message: str, context: dict | None = None) -> AgentResult:
        return AgentResult(agent=self.name, message=f"{self.name} says: {message}")

    async def health(self) -> Health:
        return Health(agent=self.name, healthy=True)

    async def monitor(self, job: MonitorJob) -> MonitorResult:
        return MonitorResult(agent=self.name, job=job.name, ok=True)


def _stub_registry() -> AgentRegistry:
    return AgentRegistry(
        clients={
            "unifi": StubAgentClient("unifi", "openai-agents"),
            "proxmox": StubAgentClient("proxmox", "a2a"),
            "truenas": StubAgentClient("truenas", "mcp"),
        }
    )


@pytest.mark.asyncio
async def test_health_endpoint_reports_all_agents():
    app = create_app(registry=_stub_registry())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/health")
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True
        assert set(body["agents"]) == {"unifi", "proxmox", "truenas"}


@pytest.mark.asyncio
async def test_agents_endpoint_lists_three():
    app = create_app(registry=_stub_registry())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/agents")
        assert r.status_code == 200
        body = r.json()
        assert {a["name"] for a in body} == {"unifi", "proxmox", "truenas"}
        assert all(a["remote"] for a in body)


@pytest.mark.asyncio
async def test_chat_auto_routes_by_keywords():
    app = create_app(registry=_stub_registry())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post("/chat", json={"message": "list vlans please"})
        assert r.status_code == 200
        body = r.json()
        assert body["agent"] == "unifi"
        assert "list vlans please" in body["message"]

        r2 = await client.post("/chat", json={"message": "show proxmox vms"})
        assert r2.status_code == 200
        assert r2.json()["agent"] == "proxmox"


@pytest.mark.asyncio
async def test_chat_auto_respects_route_agent_pin():
    app = create_app(registry=_stub_registry())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post(
            "/chat",
            json={"message": "continue", "context": {"route_agent": "truenas"}},
        )
        assert r.status_code == 200
        assert r.json()["agent"] == "truenas"


@pytest.mark.asyncio
async def test_chat_endpoint_unknown_agent_returns_404():
    app = create_app(registry=_stub_registry())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.post("/agents/nope/chat", json={"message": "hi"})
        assert r.status_code == 404


@pytest.mark.asyncio
async def test_events_endpoint_returns_recent_events():
    app = create_app(registry=_stub_registry())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.post("/agents/unifi/chat", json={"message": "hi"})
        r = await client.get("/events")
        assert r.status_code == 200
        assert isinstance(r.json(), list)
