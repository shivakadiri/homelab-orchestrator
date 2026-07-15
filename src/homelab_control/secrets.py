"""Minimal secret store seam for the orchestrator.

The orchestrator itself holds no credentials — it only talks to already
running agent services over HTTP/A2A/MCP using URLs from ``Settings``. This
module exists purely so tests (and any future real backend, e.g. the OS
keychain used by the sibling ``homelab`` monorepo) have a stable seam to
plug into via ``get_secret_store()`` rather than reaching into ``os.environ``
directly.

Backend selection mirrors the monorepo convention: ``HOMELAB_SECRETS_BACKEND``
env var, defaulting to ``memory`` (the only backend implemented here).
"""

from __future__ import annotations

import os
from typing import Protocol, runtime_checkable


@runtime_checkable
class SecretBackend(Protocol):
    name: str

    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str) -> None: ...

    def delete(self, key: str) -> bool: ...


class MemorySecretStore:
    """Process-local, non-persistent secret store. Default for dev/tests."""

    name = "memory"

    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self._data.get(key)

    def set(self, key: str, value: str) -> None:
        self._data[key] = value

    def delete(self, key: str) -> bool:
        return self._data.pop(key, None) is not None


_store: MemorySecretStore | None = None


def get_secret_store(*, reset: bool = False) -> MemorySecretStore:
    backend = os.environ.get("HOMELAB_SECRETS_BACKEND", "memory")
    if backend != "memory":
        raise RuntimeError(
            f"Unsupported secrets backend {backend!r} for homelab-orchestrator "
            "(only 'memory' is implemented; this repo has no credentials of its own)"
        )
    global _store
    if reset or _store is None:
        _store = MemorySecretStore()
    return _store
