"""Protocol-aware registry of the three agent clients the control plane owns.

Unlike the monorepo's ``AgentRegistry`` (which only ever spoke one bespoke
HTTP contract to every agent via ``RemoteAgentClient``), this registry maps
each agent to the client for *its* wire protocol.
"""

from __future__ import annotations

from typing import Any

from homelab_control.clients.proxmox import ProxmoxA2AClient
from homelab_control.clients.truenas import TrueNASMcpClient
from homelab_control.clients.unifi import RemoteAgentClient
from homelab_control.protocol import AgentClient
from homelab_control.settings import get_settings


class AgentRegistry:
    """Control-plane registry of *remote* agents only. No in-process agents."""

    def __init__(self, clients: dict[str, AgentClient] | None = None) -> None:
        if clients is not None:
            self._agents = clients
            return
        settings = get_settings()
        self._agents: dict[str, AgentClient] = {
            "unifi": RemoteAgentClient(
                "unifi", settings.unifi_agent_url, framework="openai-agents"
            ),
            "proxmox": ProxmoxA2AClient("proxmox", settings.proxmox_a2a_url, framework="a2a"),
            "truenas": TrueNASMcpClient("truenas", settings.truenas_mcp_url, framework="mcp"),
        }

    def get(self, name: str) -> AgentClient:
        if name not in self._agents:
            raise KeyError(f"Unknown agent: {name}. Available: {list(self._agents)}")
        return self._agents[name]

    def list(self) -> list[dict[str, Any]]:
        return [
            {
                "name": name,
                "framework": getattr(client, "framework", None),
                "url": getattr(client, "base_url", None),
                "remote": True,
            }
            for name, client in self._agents.items()
        ]
