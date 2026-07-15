from __future__ import annotations

from homelab_control.router import DEFAULT_AGENT, route_agent


def test_route_unifi_keywords():
    assert route_agent("list vlans") == "unifi"
    assert route_agent("show wifi clients") == "unifi"


def test_route_proxmox_keywords():
    assert route_agent("list VMs on proxmox") == "proxmox"
    assert route_agent("start lxc 101") == "proxmox"


def test_route_truenas_keywords():
    assert route_agent("list zfs datasets") == "truenas"
    assert route_agent("create smb share") == "truenas"


def test_route_default():
    assert route_agent("hello there") == DEFAULT_AGENT


def test_route_pinned_context():
    assert route_agent("hello", {"route_agent": "truenas"}) == "truenas"
    assert route_agent("list vlans", {"route_agent": "proxmox"}) == "proxmox"


def test_route_create_vm_with_vlan_goes_proxmox():
    assert route_agent("create a vm with vlan downloads") == "proxmox"
    assert route_agent("create vlan downloads") == "unifi"
