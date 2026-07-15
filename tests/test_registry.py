from __future__ import annotations

import pytest

from homelab_control.clients.proxmox import ProxmoxA2AClient
from homelab_control.clients.truenas import TrueNASMcpClient
from homelab_control.clients.unifi import RemoteAgentClient
from homelab_control.registry import AgentRegistry


def test_registry_lists_three_agents():
    registry = AgentRegistry()
    agents = registry.list()
    assert {a["name"] for a in agents} == {"unifi", "proxmox", "truenas"}
    assert all(a["remote"] for a in agents)


def test_registry_maps_each_agent_to_its_protocol_client():
    registry = AgentRegistry()
    assert isinstance(registry.get("unifi"), RemoteAgentClient)
    assert isinstance(registry.get("proxmox"), ProxmoxA2AClient)
    assert isinstance(registry.get("truenas"), TrueNASMcpClient)


def test_registry_unknown_agent_raises_key_error():
    registry = AgentRegistry()
    with pytest.raises(KeyError, match="Unknown agent"):
        registry.get("nope")
