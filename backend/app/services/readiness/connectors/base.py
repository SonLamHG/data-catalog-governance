"""Connector contract — what every source-system connector must implement.

A connector is responsible for:
  1. `discover_schema(table)` — read schema from source (column name, type, nullable).
  2. `count(table)` — total row count (cheap, exact or approximate).
  3. `sample(table, size)` — return a sample of rows (stratified if possible).
  4. `column_stats(table, columns)` — per-column completeness, distinct count.
  5. `last_modified(table, column)` — freshness signal.

Heavy compute (e.g. distribution drift) happens in measure modules, NOT in the
connector — the connector just hands back data.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterator, Protocol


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


@dataclass(frozen=True)
class DiscoveredColumn:
    """Schema info pulled from a live source — feeds dataset_columns rows."""
    name: str
    data_type: str            # raw type as reported by source (varchar(255), int4, ...)
    nullable: bool
    ordinal_position: int     # 1-based, preserves source column order
    comment: str | None = None  # COMMENT ON COLUMN if present


class Connector(Protocol):
    """Source connector contract.

    Implementations: app.services.readiness.connectors.postgres.PostgresConnector
    """

    connector_type: str

    def __init__(self, dsn: str) -> None: ...

    def discover_schema(self, table: str) -> list[DiscoveredColumn]:
        """Introspect schema of `table` from the source's catalog.

        For Postgres: information_schema.columns + pg_catalog.col_description.
        For BigQuery: INFORMATION_SCHEMA.COLUMNS.
        Empty list if table not found (caller decides how to react).
        """
        ...

    def list_tables(self) -> list[str]:
        """Return all queryable tables in this connection.

        For Postgres: every base table outside `pg_catalog` / `information_schema`,
        as `schema.table`. CSV: a single-element list of the file's display name.
        Used by the wizard's table picker so users don't have to memorise
        schema/table names.
        """
        ...

    def count(self, table: str) -> int:
        """Exact row count of `table`."""
        ...

    def sample(self, table: str, size: int, *, order_by: str | None = None) -> SampleResult:
        """Sample at most `size` rows. If `order_by` is given, stratify by it
        (e.g. equal-spaced over `created_at` to cover time range)."""
        ...

    def iter_rows(self, table: str) -> Iterator[dict[str, Any]]:
        """Stream every row of `table` as {column: value} dicts.

        Used by the viewer data-download endpoint — must avoid loading the
        whole table into memory. Postgres uses a server-side cursor; CSV
        streams the file row by row.
        """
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
