from __future__ import annotations

from homelab_control.settings import Settings


def test_settings_defaults():
    settings = Settings(_env_file=None)
    assert settings.control_port == 8080
    assert settings.unifi_agent_url == "http://127.0.0.1:8081"
    assert settings.proxmox_a2a_url == "http://127.0.0.1:8082"
    assert settings.truenas_mcp_url == "http://127.0.0.1:8083"
    assert settings.agent_urls() == {
        "unifi": "http://127.0.0.1:8081",
        "proxmox": "http://127.0.0.1:8082",
        "truenas": "http://127.0.0.1:8083",
    }


def test_settings_reads_env_overrides(monkeypatch):
    monkeypatch.setenv("CONTROL_PORT", "9090")
    monkeypatch.setenv("UNIFI_AGENT_URL", "http://unifi.local:8081")
    monkeypatch.setenv("PROXMOX_A2A_URL", "http://proxmox.local:8082")
    monkeypatch.setenv("TRUENAS_MCP_URL", "http://truenas.local:8083")

    settings = Settings(_env_file=None)
    assert settings.control_port == 9090
    assert settings.unifi_agent_url == "http://unifi.local:8081"
    assert settings.proxmox_a2a_url == "http://proxmox.local:8082"
    assert settings.truenas_mcp_url == "http://truenas.local:8083"
