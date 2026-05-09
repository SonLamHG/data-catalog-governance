"""Secret store abstraction — Phase 4 of Connector roadmap.

The catalog stores DSNs (and potentially other secrets later). Phase 1-3
stored them plaintext, deferring this to "Phase 4 vault". This module is that
vault.

Design:
  - Refs are prefix-tagged strings (e.g. "fernet:gAAAA...") — multiple backends
    coexist in the same DB column. Lets us add new backends (Vault, AWS SM)
    without a migration.
  - One "active" backend handles `put` (the writer). Many "registered" backends
    handle `get` based on which prefix matches.
  - Plain (un-prefixed) values are accepted as legacy fallback — the resolver
    returns them as-is and logs a deprecation warning. Backfill script clears
    these once migrated.

To add a new backend (e.g. AWS Secrets Manager):
  1. Subclass `SecretStore`, set `prefix = "awssm:"`
  2. `register_secret_store(YourClass(...))`
  3. Set `SECRET_STORE_BACKEND=awssm` to make it the writer

`local` backend stores values inline with prefix `local:`. Looks like
plaintext but with the prefix tag, so the resolver routes correctly. Makes
dev/test trivial — no key management — while keeping the same put/get flow
as production.
"""
from __future__ import annotations

import logging
from typing import Protocol

from app.core.config import settings

log = logging.getLogger(__name__)


class SecretError(RuntimeError):
    """Raised when a secret can't be put or got."""


class SecretStore(Protocol):
    """Pluggable backend for secret storage.

    `prefix` MUST end with `:`. The resolver routes refs starting with this
    prefix to this backend's `get`.
    """
    prefix: str

    def put(self, value: str) -> str:
        """Store `value`, return a ref string starting with `self.prefix`."""
        ...

    def get(self, ref: str) -> str:
        """Resolve a ref previously returned by put() (or by another node
        running the same backend with the same key/config)."""
        ...


# --- Local: passthrough with prefix tag ----------------------------------


class LocalSecretStore:
    """Default backend: stores the raw value with a `local:` prefix tag.

    Provides NO encryption — purely a development convenience so the put/get
    interface works without setting up a key. **Do not use in production.**
    """
    prefix = "local:"

    def put(self, value: str) -> str:
        return f"{self.prefix}{value}"

    def get(self, ref: str) -> str:
        if not ref.startswith(self.prefix):
            raise SecretError(f"LocalSecretStore got non-local ref: {ref[:20]}...")
        return ref[len(self.prefix):]


# --- Fernet: symmetric encryption (AES-128-CBC + HMAC) -------------------


class FernetSecretStore:
    """Symmetric encryption backend. Key from `FERNET_KEY` env var.

    Generate a key:
        python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

    Rotation: bring up new key, decrypt-and-re-encrypt all rows, then retire
    old key. (Multi-key rotation via MultiFernet is supported by upstream lib;
    we don't expose it yet — Phase 5 hardening.)
    """
    prefix = "fernet:"

    def __init__(self, key: str) -> None:
        if not key:
            raise SecretError(
                "FERNET_KEY is empty — required when SECRET_STORE_BACKEND=fernet"
            )
        # Lazy import: cryptography is installed but optional for `local`-only
        # deployments to keep import time small.
        from cryptography.fernet import Fernet

        self._fernet = Fernet(key.encode() if isinstance(key, str) else key)

    def put(self, value: str) -> str:
        token = self._fernet.encrypt(value.encode("utf-8")).decode("ascii")
        return f"{self.prefix}{token}"

    def get(self, ref: str) -> str:
        if not ref.startswith(self.prefix):
            raise SecretError(f"FernetSecretStore got non-fernet ref: {ref[:20]}...")
        from cryptography.fernet import InvalidToken

        token = ref[len(self.prefix):].encode("ascii")
        try:
            return self._fernet.decrypt(token).decode("utf-8")
        except InvalidToken as exc:
            raise SecretError(
                "Fernet decrypt failed — wrong key, corrupted data, or token "
                "from a different deployment"
            ) from exc


# --- Registry + resolver --------------------------------------------------


_REGISTRY: list[SecretStore] = []
_ACTIVE: SecretStore | None = None


def register_secret_store(store: SecretStore) -> None:
    """Make a backend available to the resolver. Idempotent on prefix."""
    for existing in _REGISTRY:
        if existing.prefix == store.prefix:
            return
    _REGISTRY.append(store)


def set_active_store(store: SecretStore) -> None:
    """The backend that handles `put_secret()` for new writes."""
    global _ACTIVE
    _ACTIVE = store
    register_secret_store(store)


def get_active_store() -> SecretStore:
    if _ACTIVE is None:
        _bootstrap_from_settings()
    assert _ACTIVE is not None
    return _ACTIVE


def put_secret(value: str) -> str:
    """Store `value` via the active backend, return a ref."""
    return get_active_store().put(value)


def resolve_secret(ref: str | None) -> str | None:
    """Look up a ref. Returns None for None.

    Routing: longest matching prefix wins. Plain (un-prefixed) values are
    returned as-is with a deprecation warning — used for un-migrated legacy
    rows. After backfill those should be gone.
    """
    if ref is None:
        return None
    # Lazy bootstrap so import order doesn't matter
    if not _REGISTRY:
        _bootstrap_from_settings()
    for store in sorted(_REGISTRY, key=lambda s: -len(s.prefix)):
        if ref.startswith(store.prefix):
            return store.get(ref)
    log.warning(
        "resolve_secret: no backend matched prefix; treating as legacy plaintext "
        "(run scripts/migrate_dsn_to_secret.py to migrate)"
    )
    return ref


def _bootstrap_from_settings() -> None:
    """Initialise the registry + active store from app settings.

    Always registers `local` (so legacy `local:`-prefixed refs read on a
    fernet-deployment node still work). Always registers `fernet` if key is
    available, even when not active — same reason: read compat for migrated
    rows.
    """
    register_secret_store(LocalSecretStore())
    if settings.FERNET_KEY:
        try:
            register_secret_store(FernetSecretStore(settings.FERNET_KEY))
        except SecretError as exc:
            log.warning("Could not register Fernet backend: %s", exc)

    backend = (settings.SECRET_STORE_BACKEND or "local").lower()
    if backend == "fernet":
        if not settings.FERNET_KEY:
            raise SecretError(
                "SECRET_STORE_BACKEND=fernet but FERNET_KEY is empty"
            )
        set_active_store(FernetSecretStore(settings.FERNET_KEY))
    else:
        set_active_store(LocalSecretStore())


def _reset_registry_for_tests() -> None:
    """ONLY for test fixtures — wipes registered backends so a fresh bootstrap
    can use a different SECRET_STORE_BACKEND env."""
    global _ACTIVE
    _REGISTRY.clear()
    _ACTIVE = None
