"""Shared pytest fixtures."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("HOMELAB_SECRETS_BACKEND", "memory")


class FakeSecretStore:
    """Deterministic in-memory secret store, isolated per test."""

    name = "fake"

    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self._data.get(key)

    def set(self, key: str, value: str) -> None:
        self._data[key] = value

    def delete(self, key: str) -> bool:
        return self._data.pop(key, None) is not None


@pytest.fixture(autouse=True)
def fake_secret_store(monkeypatch: pytest.MonkeyPatch) -> FakeSecretStore:
    """Give every test an isolated secret store and force the memory backend."""
    import homelab_control.secrets as secrets_module

    store = FakeSecretStore()
    monkeypatch.setattr(secrets_module, "get_secret_store", lambda reset=False: store)
    monkeypatch.setenv("HOMELAB_SECRETS_BACKEND", "memory")
    return store


@pytest.fixture(autouse=True)
def _reset_event_bus():
    """Avoid leaking events between tests (module-level singleton bus)."""
    from homelab_control.events import reset_event_bus

    reset_event_bus()
    yield
    reset_event_bus()
