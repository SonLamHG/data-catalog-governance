"""Connector contract — what every source-system connector must implement.

A connector is responsible for:
  1. `count(table)` — total row count (cheap, exact or approximate).
  2. `sample(table, size)` — return a sample of rows (stratified if possible).
  3. `column_stats(table, columns)` — per-column completeness, distinct count.
  4. `last_modified(table, column)` — freshness signal.

Heavy compute (e.g. distribution drift) happens in measure modules, NOT in the
connector — the connector just hands back data.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol


class ConnectorError(RuntimeError):
    """Raised when a connector cannot complete its operation."""


@dataclass(frozen=True)
class SampleResult:
    rows: list[dict[str, Any]]
    total_rows: int
    sample_size: int
    sampling_strategy: str  # "full" | "random" | "stratified"

    @property
    def is_sampled(self) -> bool:
        return self.sample_size < self.total_rows


@dataclass(frozen=True)
class ColumnStats:
    column_name: str
    null_count: int
    non_null_count: int
    distinct_count: int | None  # None if too expensive to compute
    sample_values: list[Any] = field(default_factory=list)

    @property
    def total_count(self) -> int:
        return self.null_count + self.non_null_count

    @property
    def null_ratio(self) -> float:
        if self.total_count == 0:
            return 0.0
        return self.null_count / self.total_count


class Connector(Protocol):
    """Source connector contract.

    Implementations: app.services.readiness.connectors.postgres.PostgresConnector
    """

    connector_type: str

    def __init__(self, dsn: str) -> None: ...

    def count(self, table: str) -> int:
        """Exact row count of `table`."""
        ...

    def sample(self, table: str, size: int, *, order_by: str | None = None) -> SampleResult:
        """Sample at most `size` rows. If `order_by` is given, stratify by it
        (e.g. equal-spaced over `created_at` to cover time range)."""
        ...

    def column_stats(self, table: str, columns: list[str]) -> dict[str, ColumnStats]:
        """Per-column null counts + distinct counts."""
        ...

    def last_modified(self, table: str, column: str) -> datetime | None:
        """Max value of `column` (freshness indicator). Returns None if unavailable."""
        ...

    def primary_key_uniqueness(self, table: str, pk_columns: list[str]) -> tuple[int, int]:
        """Returns (total_rows, unique_pk_count). 100% if equal."""
        ...

    def close(self) -> None:
        """Release resources."""
        ...


# --- Registry -------------------------------------------------------------

_CONNECTOR_REGISTRY: dict[str, type[Connector]] = {}


def register_connector(connector_type: str):
    """Class decorator to register a Connector implementation."""
    def deco(cls: type[Connector]) -> type[Connector]:
        if connector_type in _CONNECTOR_REGISTRY:
            raise ValueError(f"Connector type already registered: {connector_type}")
        _CONNECTOR_REGISTRY[connector_type] = cls
        return cls
    return deco


def get_connector(connector_type: str, dsn: str) -> Connector:
    """Factory: instantiate a connector by type."""
    cls = _CONNECTOR_REGISTRY.get(connector_type)
    if cls is None:
        raise ConnectorError(
            f"No connector registered for type {connector_type!r}. "
            f"Available: {list(_CONNECTOR_REGISTRY.keys())}"
        )
    return cls(dsn)


def available_connectors() -> list[str]:
    return list(_CONNECTOR_REGISTRY.keys())
