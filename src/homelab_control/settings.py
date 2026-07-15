"""Orchestrator-only settings.

Trimmed down from ``homelab_core.config.settings`` — no LLM/memory/temporal/
observability config, since this repo is control plane + CLI only and talks
to the three agent services purely over their wire protocols.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "homelab-orchestrator"

    # Control plane HTTP server
    control_host: str = "0.0.0.0"
    control_port: int = 8080
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )

    # Agent endpoints, one per wire protocol.
    unifi_agent_url: str = "http://127.0.0.1:8081"
    proxmox_a2a_url: str = "http://127.0.0.1:8082"
    truenas_mcp_url: str = "http://127.0.0.1:8083"

    # Secrets backend selection is non-secret config; see homelab_control.secrets.
    secrets_backend: str = "memory"

    def agent_urls(self) -> dict[str, str]:
        return {
            "unifi": self.unifi_agent_url,
            "proxmox": self.proxmox_a2a_url,
            "truenas": self.truenas_mcp_url,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reload_settings() -> Settings:
    get_settings.cache_clear()
    return get_settings()
