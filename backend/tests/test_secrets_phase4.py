"""Phase 4 secret store tests.

Covers:
  - LocalSecretStore put/get round-trip
  - FernetSecretStore put/get round-trip + wrong-key rejection
  - Resolver routes by prefix; multiple backends coexist
  - Legacy plain (un-prefixed) DSN passes through with warning
  - Service write encrypts → row has dsn_ref, no dsn
  - resolve_connection_dsn prefers dsn_ref, falls back to legacy dsn
"""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.core import secrets as secret_store
from app.core.secrets import (
    FernetSecretStore,
    LocalSecretStore,
    SecretError,
    _reset_registry_for_tests,
    register_secret_store,
    resolve_secret,
    set_active_store,
)
from app.services.connection_service import resolve_connection_dsn


# ---------------------------------------------------------------------------
# Fixtures — fully reset registry between tests so backend choice is hermetic
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _isolate_registry():
    """Ensure each test starts with a clean registry."""
    _reset_registry_for_tests()
    yield
    _reset_registry_for_tests()


def _gen_fernet_key() -> bytes:
    from cryptography.fernet import Fernet
    return Fernet.generate_key()


# ---------------------------------------------------------------------------
# LocalSecretStore
# ---------------------------------------------------------------------------


def test_local_store_round_trip():
    store = LocalSecretStore()
    ref = store.put("hello-world")
    assert ref.startswith("local:")
    assert store.get(ref) == "hello-world"


def test_local_store_rejects_foreign_ref():
    store = LocalSecretStore()
    with pytest.raises(SecretError):
        store.get("fernet:abc")


# ---------------------------------------------------------------------------
# FernetSecretStore
# ---------------------------------------------------------------------------


def test_fernet_store_round_trip():
    key = _gen_fernet_key()
    store = FernetSecretStore(key.decode())
    plain = "postgresql+psycopg://alice:s3cr3t@db.host:5432/ai20k"
    ref = store.put(plain)
    assert ref.startswith("fernet:")
    assert store.get(ref) == plain


def test_fernet_store_wrong_key_rejected():
    key1 = _gen_fernet_key()
    key2 = _gen_fernet_key()
    store_writer = FernetSecretStore(key1.decode())
    ref = store_writer.put("secret")
    store_reader = FernetSecretStore(key2.decode())
    with pytest.raises(SecretError):
        store_reader.get(ref)


def test_fernet_requires_key():
    with pytest.raises(SecretError):
        FernetSecretStore("")


# ---------------------------------------------------------------------------
# Resolver — multi-backend coexistence
# ---------------------------------------------------------------------------


def test_resolver_routes_by_prefix():
    register_secret_store(LocalSecretStore())
    fernet = FernetSecretStore(_gen_fernet_key().decode())
    register_secret_store(fernet)

    local_ref = LocalSecretStore().put("plain-value")
    fernet_ref = fernet.put("encrypted-value")

    assert resolve_secret(local_ref) == "plain-value"
    assert resolve_secret(fernet_ref) == "encrypted-value"


def test_resolver_returns_legacy_plaintext_with_warning(caplog):
    register_secret_store(LocalSecretStore())
    legacy = "postgresql://alice:pw@host/db"  # no prefix
    with caplog.at_level("WARNING"):
        result = resolve_secret(legacy)
    assert result == legacy
    assert any("legacy plaintext" in rec.message for rec in caplog.records)


def test_resolver_handles_none():
    register_secret_store(LocalSecretStore())
    assert resolve_secret(None) is None


# ---------------------------------------------------------------------------
# put_secret uses active backend
# ---------------------------------------------------------------------------


def test_put_secret_uses_active_backend():
    set_active_store(LocalSecretStore())
    ref = secret_store.put_secret("v")
    assert ref.startswith("local:")

    fernet = FernetSecretStore(_gen_fernet_key().decode())
    set_active_store(fernet)
    ref2 = secret_store.put_secret("v")
    assert ref2.startswith("fernet:")


# ---------------------------------------------------------------------------
# resolve_connection_dsn — service helper
# ---------------------------------------------------------------------------


def _conn(dsn=None, dsn_ref=None, conn_id=1):
    c = MagicMock()
    c.id = conn_id
    c.dsn = dsn
    c.dsn_ref = dsn_ref
    return c


def test_resolve_connection_dsn_prefers_dsn_ref():
    set_active_store(LocalSecretStore())
    ref = secret_store.put_secret("from-ref")
    c = _conn(dsn="from-legacy", dsn_ref=ref)
    assert resolve_connection_dsn(c) == "from-ref"


def test_resolve_connection_dsn_falls_back_to_legacy_dsn():
    set_active_store(LocalSecretStore())
    c = _conn(dsn="from-legacy", dsn_ref=None)
    assert resolve_connection_dsn(c) == "from-legacy"


def test_resolve_connection_dsn_raises_when_neither():
    set_active_store(LocalSecretStore())
    c = _conn(dsn=None, dsn_ref=None)
    with pytest.raises(SecretError):
        resolve_connection_dsn(c)


# ---------------------------------------------------------------------------
# Integration: service write produces dsn_ref, never plaintext
# ---------------------------------------------------------------------------


def test_register_writes_dsn_ref_not_plaintext(monkeypatch):
    """When discover_and_register runs, the resulting connection row should
    have dsn_ref populated and dsn=None. Verifies the put() path is wired."""
    set_active_store(LocalSecretStore())

    # Stub connector
    from app.services.readiness.connectors.base import (
        DiscoveredColumn,
        SampleResult,
        _CONNECTOR_REGISTRY,
        register_connector,
    )

    @register_connector("stub_secret")
    class _Stub:
        connector_type = "stub_secret"

        def __init__(self, dsn): pass
        def discover_schema(self, t):
            return [DiscoveredColumn(name="id", data_type="int4", nullable=False, ordinal_position=1)]
        def count(self, t): return 0
        def sample(self, t, s, *, order_by=None):
            return SampleResult(rows=[], total_rows=0, sample_size=0, sampling_strategy="full")
        def column_stats(self, t, c): return {}
        def last_modified(self, t, c): return None
        def primary_key_uniqueness(self, t, p): return (0, 0)
        def close(self): pass

    try:
        from app.services import connection_service

        # Mock DB — capture what gets added
        added: list = []
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        db.query.return_value.filter.return_value.delete.return_value = None
        db.query.return_value.filter.return_value.all.return_value = []

        def _add(obj):
            added.append(obj)
            if not hasattr(obj, "id") or obj.id is None:
                obj.id = len(added) + 100

        db.add.side_effect = _add
        db.flush.return_value = None
        db.commit.return_value = None
        db.refresh.return_value = None

        # Skip lineage call
        monkeypatch.setattr(
            "app.services.connection_service.lineage_service.register_import_lineage",
            lambda *a, **k: None,
        )

        connection_service.discover_and_register_dataset(
            db,
            connector_type="stub_secret",
            dsn="postgresql://alice:secret@host/db",
            source_table="t",
            dataset_name="ds_phase4",
            source_system="OMS",
        )

        # Find the DatasetSourceConnection that got added
        from app.models.dataset_source import DatasetSourceConnection

        sources = [a for a in added if isinstance(a, DatasetSourceConnection)]
        assert len(sources) == 1
        src = sources[0]
        assert src.dsn is None, f"Expected dsn=None, got {src.dsn!r}"
        assert src.dsn_ref is not None
        assert src.dsn_ref.startswith("local:")
        # Round-trip must give back the original
        assert resolve_secret(src.dsn_ref) == "postgresql://alice:secret@host/db"
    finally:
        _CONNECTOR_REGISTRY.pop("stub_secret", None)
