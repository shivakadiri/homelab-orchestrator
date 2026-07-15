from __future__ import annotations

from homelab_control.secrets import MemorySecretStore


def test_memory_secret_store_roundtrip():
    store = MemorySecretStore()
    store.set("k", "v")
    assert store.get("k") == "v"
    assert store.delete("k") is True
    assert store.get("k") is None
    assert store.get("missing") is None


def test_fake_secret_store_fixture_replaces_get_secret_store(fake_secret_store):
    import homelab_control.secrets as secrets_module

    store = secrets_module.get_secret_store()
    assert store is fake_secret_store
    store.set("truenas_api_key", "test-value")
    assert secrets_module.get_secret_store().get("truenas_api_key") == "test-value"
