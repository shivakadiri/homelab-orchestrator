"""Route a user message to the best-matching remote agent.

The UI no longer picks an agent; the control plane chooses based on
keywords (and optional ``context.route_agent`` for HITL continuity).
"""

from __future__ import annotations

import re
from typing import Any

# Higher score wins. Default is unifi when nothing matches.
_AGENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "unifi": (
        "unifi",
        "vlan",
        "ssid",
        "wifi",
        "wlan",
        "network",
        "subnet",
        "dhcp",
        "access point",
        "switch",
        "gateway",
    ),
    "proxmox": (
        "proxmox",
        "vm",
        "vms",
        "qemu",
        "lxc",
        "container",
        "kvm",
        "node",
        "pve",
        "vmid",
        "instance",
        "instances",
    ),
    "truenas": (
        "truenas",
        "zfs",
        "dataset",
        "pool",
        "snapshot",
        "smb",
        "nfs",
        "iscsi",
        "share",
        "storage",
        "volume",
        "replication",
    ),
}

DEFAULT_AGENT = "unifi"


def _hit(message: str, word: str) -> bool:
    if " " in word:
        return word in message
    return re.search(rf"\b{re.escape(word)}\b", message) is not None


def route_agent(
    message: str,
    context: dict[str, Any] | None = None,
    *,
    available: list[str] | None = None,
) -> str:
    """Pick an agent name for ``message``.

    Prefer ``context["route_agent"]`` when present (keeps HITL sessions on
    the same agent). Otherwise score keyword hits; fall back to ``unifi``.
    """
    ctx = context or {}
    pinned = ctx.get("route_agent") or ctx.get("agent")
    names = available or list(_AGENT_KEYWORDS)
    if isinstance(pinned, str) and pinned in names:
        return pinned

    lower = message.lower()
    scores = {name: 0 for name in names if name in _AGENT_KEYWORDS}
    for name, words in _AGENT_KEYWORDS.items():
        if name not in scores:
            continue
        for word in words:
            if _hit(lower, word):
                scores[name] += 1

    # Prefer Proxmox for VM/LXC create intents even when a VLAN is mentioned.
    if re.search(r"\b(create|add|make|deploy)\b.*\b(vm|vms|qemu|lxc|container)s?\b", lower):
        if "proxmox" in scores:
            scores["proxmox"] += 3

    if not scores or max(scores.values()) == 0:
        return DEFAULT_AGENT if DEFAULT_AGENT in names else (names[0] if names else DEFAULT_AGENT)

    return max(scores.items(), key=lambda item: item[1])[0]
