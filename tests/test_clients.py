from __future__ import annotations

import json

import httpx
import pytest

from homelab_control.clients.proxmox import ProxmoxA2AClient
from homelab_control.clients.truenas import TrueNASMcpClient
from homelab_control.clients.unifi import RemoteAgentClient
from homelab_control.protocol import AgentResult, Health


def test_remote_agent_client_can_be_constructed():
    client = RemoteAgentClient("unifi", "http://127.0.0.1:8081")
    assert client.name == "unifi"
    assert client.base_url == "http://127.0.0.1:8081"
    assert client.framework == "remote"


@pytest.mark.asyncio
async def test_remote_agent_client_run_mocked():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/run"
        return httpx.Response(200, json={"agent": "unifi", "message": "ok"})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://unifi")
    client = RemoteAgentClient("unifi", "http://unifi", client=http)
    result = await client.run("hello")
    assert isinstance(result, AgentResult)
    assert result.message == "ok"


@pytest.mark.asyncio
async def test_remote_agent_client_health_mocked():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/health"
        return httpx.Response(200, json={"agent": "unifi", "healthy": True})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://unifi")
    client = RemoteAgentClient("unifi", "http://unifi", client=http)
    health = await client.health()
    assert isinstance(health, Health)
    assert health.healthy is True


def test_proxmox_a2a_client_can_be_constructed():
    client = ProxmoxA2AClient("proxmox", "http://127.0.0.1:8082")
    assert client.name == "proxmox"
    assert client.framework == "a2a"


@pytest.mark.asyncio
async def test_proxmox_a2a_client_run_mocked_json_rpc():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/"
        payload = json.loads(request.read())
        assert payload["method"] == "message/send"
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": payload["id"],
                "result": {"parts": [{"kind": "text", "text": "proxmox ok"}]},
            },
        )

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://proxmox")
    client = ProxmoxA2AClient("proxmox", "http://proxmox", client=http)
    result = await client.run("ping")
    assert result.message == "proxmox ok"


def test_truenas_mcp_client_can_be_constructed():
    client = TrueNASMcpClient("truenas", "http://127.0.0.1:8083")
    assert client.name == "truenas"
    assert client.framework == "mcp"
    assert client.mcp_url == "http://127.0.0.1:8083/mcp"


@pytest.mark.asyncio
async def test_truenas_mcp_client_falls_back_to_http_wrapper(monkeypatch):
    """With the mcp SDK unavailable, the client must fall back to plain HTTP."""
    import homelab_control.clients.truenas as truenas_module

    monkeypatch.setattr(truenas_module, "_MCP_AVAILABLE", False)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/tools/chat"
        return httpx.Response(200, json={"result": {"message": "truenas ok"}})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://truenas")
    client = TrueNASMcpClient("truenas", "http://truenas", client=http)
    result = await client.run("ping")
    assert result.message == "truenas ok"


@pytest.mark.asyncio
async def test_truenas_mcp_client_start_copy_http_fallback(monkeypatch):
    import homelab_control.clients.truenas as truenas_module

    monkeypatch.setattr(truenas_module, "_MCP_AVAILABLE", False)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/tools/start_copy"
        return httpx.Response(200, json={"result": {"workflow_id": "wf-123"}})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://truenas")
    client = TrueNASMcpClient("truenas", "http://truenas", client=http)
    workflow_id = await client.start_copy("/qnap/share", "/mnt/tank/imports/share")
    assert workflow_id == "wf-123"
