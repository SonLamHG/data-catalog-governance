"""CSV file connector — Phase 6 of Connector roadmap.

Pattern: each uploaded CSV becomes a `dataset_source_connections` row with
`connector_type='csv'`. The DSN encodes the on-disk path:
    csv:///absolute/path/to/file.csv
The `source_table` field carries the original filename for display only —
the connector ignores it and uses the path from the DSN.

Why a connector wrapper around a flat file:
  - Reuses every readiness measure (completeness, uniqueness, currentness, ...)
    without forking the assess pipeline.
  - Schema discovery + drift detection (Phase 5 crawler) work uniformly.
  - Future: swap local-FS path for S3/GCS by writing a sibling connector.

Implementation notes:
  - Stdlib `csv` only — keeps the dep tree small (matches the project's
    no-pandas-by-default stance in `services/readiness/drift/`).
  - Type inference is best-effort heuristic on a sample of the first N rows;
    PG-style type names returned (`int4`, `float8`, `timestamptz`, `text`).
  - All scans stream the file — no full load. Memory bound is the row width,
    not row count.
"""
from __future__ import annotations

import csv
import os
import random
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import unquote, urlparse

from app.services.readiness.connectors.base import (
    ColumnStats,
    ConnectorError,
    DiscoveredColumn,
    SampleResult,
    register_connector,
)


# Sniff up to N data rows for type inference. A few hundred is plenty for
# header types in practice and keeps the schema-discovery call O(1) wrt file
# size.
_TYPE_SNIFF_ROWS = 500


# ISO-ish datetime patterns we'll accept. fromisoformat in 3.11+ handles most
# variants; this list covers the common non-ISO formats we see in exports.
_DATETIME_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
)


def _parse_csv_dsn(dsn: str) -> Path:
    """`csv:///abs/path` → Path('/abs/path'). Rejects non-csv schemes."""
    parsed = urlparse(dsn)
    if parsed.scheme != "csv":
        raise ConnectorError(f"Not a csv DSN: {dsn!r}")
    # urllib drops the leading slash into `path` for csv:///foo → path='/foo'
    raw = unquote(parsed.path)
    if not raw:
        raise ConnectorError(f"CSV DSN missing path: {dsn!r}")
    p = Path(raw)
    # On Windows, urllib gives `/C:/...` — strip leading slash if the second
    # char is a drive letter colon.
    if os.name == "nt" and len(raw) >= 3 and raw[0] == "/" and raw[2] == ":":
        p = Path(raw[1:])
    return p


def _try_int(s: str) -> bool:
    if not s:
        return False
    try:
        int(s)
        return True
    except ValueError:
        return False


def _try_float(s: str) -> bool:
    if not s:
        return False
    try:
        float(s)
        return True
    except ValueError:
        return False


def _try_datetime(s: str) -> datetime | None:
    if not s:
        return None
    # Try fromisoformat first (covers most ISO variants in 3.11+).
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        pass
    for fmt in _DATETIME_FORMATS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _infer_type(values: list[str]) -> str:
    """Pick a PG-style type name from a sample of cell values.

    Order of preference: int4 → float8 → timestamptz → text. Empty cells are
    ignored (we treat them as NULL). All-empty column → text.
    """
    cleaned = [v for v in values if v != ""]
    if not cleaned:
        return "text"

    if all(_try_int(v) for v in cleaned):
        return "int4"
    if all(_try_float(v) for v in cleaned):
        return "float8"
    if all(_try_datetime(v) is not None for v in cleaned):
        return "timestamptz"
    return "text"


def _open_csv(path: Path):
    """Best-effort UTF-8-with-BOM-stripping open. Caller must close."""
    if not path.exists():
        raise ConnectorError(f"CSV file not found: {path}")
    return open(path, encoding="utf-8-sig", newline="")


def _detect_dialect(sample_text: str) -> csv.Dialect:
    """Sniff delimiter / quoting from a sample. Falls back to excel dialect."""
    try:
        return csv.Sniffer().sniff(sample_text, delimiters=",;\t|")
    except csv.Error:
        return csv.excel


def _iter_rows(path: Path) -> Iterator[dict[str, str]]:
    """Yield each data row as {column: value}. Streams — safe for large files."""
    with _open_csv(path) as f:
        sample = f.read(8192)
        f.seek(0)
        dialect = _detect_dialect(sample)
        reader = csv.DictReader(f, dialect=dialect)
        for row in reader:
            # csv.DictReader returns None values when extra columns appear
            # (rare); coerce to empty string so type checks don't blow up.
            yield {k: ("" if v is None else v) for k, v in row.items()}


def _read_header(path: Path) -> list[str]:
    with _open_csv(path) as f:
        sample = f.read(8192)
        f.seek(0)
        dialect = _detect_dialect(sample)
        reader = csv.reader(f, dialect=dialect)
        try:
            header = next(reader)
        except StopIteration:
            return []
    return [h.strip() for h in header]


@register_connector("csv")
class CSVFileConnector:
    """Treats a single CSV file as a queryable table."""

    connector_type = "csv"

    def __init__(self, dsn: str) -> None:
        self._path = _parse_csv_dsn(dsn)

    def list_tables(self) -> list[str]:
        """One file = one table. Return the filename for display."""
        return [self._path.name]

    # The Connector protocol takes a `table` argument so PG can route it to a
    # qualified name. CSV has only one table per connection — we ignore the
    # arg but still type it for protocol conformance.
    def discover_schema(self, table: str) -> list[DiscoveredColumn]:  # noqa: ARG002
        header = _read_header(self._path)
        if not header:
            return []

        # Sample rows for type inference
        samples: dict[str, list[str]] = {h: [] for h in header}
        nullable: dict[str, bool] = {h: False for h in header}
        for i, row in enumerate(_iter_rows(self._path)):
            if i >= _TYPE_SNIFF_ROWS:
                break
            for col in header:
                v = row.get(col, "")
                samples[col].append(v)
                if v == "":
                    nullable[col] = True

        out: list[DiscoveredColumn] = []
        for ordinal, col in enumerate(header, start=1):
            out.append(
                DiscoveredColumn(
                    name=col,
                    data_type=_infer_type(samples[col]),
                    nullable=nullable[col],
                    ordinal_position=ordinal,
                    comment=None,
                )
            )
        return out

    def count(self, table: str) -> int:  # noqa: ARG002
        n = 0
        with _open_csv(self._path) as f:
            sample = f.read(8192)
            f.seek(0)
            dialect = _detect_dialect(sample)
            reader = csv.reader(f, dialect=dialect)
            # Skip header
            try:
                next(reader)
            except StopIteration:
                return 0
            for _ in reader:
                n += 1
        return n

    def iter_rows(self, table: str) -> Iterator[dict[str, Any]]:  # noqa: ARG002
        """Stream every row of the file. Memory bound by row width, not count."""
        yield from _iter_rows(self._path)

    def sample(
        self,
        table: str,  # noqa: ARG002
        size: int,
        *,
        order_by: str | None = None,
    ) -> SampleResult:
        if size <= 0:
            raise ConnectorError(f"sample size must be positive: {size}")

        # Reservoir sampling — single pass, O(file size) reads, O(size) memory.
        # `order_by` is ignored: stratification needs random access; for CSV
        # the cost would be a full sort, so we accept random sampling instead.
        rows: list[dict[str, str]] = []
        total = 0
        for row in _iter_rows(self._path):
            total += 1
            if len(rows) < size:
                rows.append(row)
            else:
                j = random.randint(0, total - 1)
                if j < size:
                    rows[j] = row

        return SampleResult(
            rows=[dict(r) for r in rows],
            total_rows=total,
            sample_size=len(rows),
            sampling_strategy="full" if total <= size else "random",
        )

    def column_stats(
        self, table: str, columns: list[str]  # noqa: ARG002
    ) -> dict[str, ColumnStats]:
        if not columns:
            return {}

        nulls = {c: 0 for c in columns}
        nonnulls = {c: 0 for c in columns}
        seen: dict[str, set] = {c: set() for c in columns}

        for row in _iter_rows(self._path):
            for c in columns:
                v = row.get(c, "")
                if v == "":
                    nulls[c] += 1
                else:
                    nonnulls[c] += 1
                    # Cap distinct-set size so a high-cardinality column doesn't
                    # blow memory. ~10k distinct values is plenty for ratios.
                    if len(seen[c]) < 10_000:
                        seen[c].add(v)

        return {
            c: ColumnStats(
                column_name=c,
                null_count=nulls[c],
                non_null_count=nonnulls[c],
                # None signals "approximate / capped" to the caller — same
                # semantic as PG when COUNT(DISTINCT) is too expensive.
                distinct_count=(
                    len(seen[c]) if len(seen[c]) < 10_000 else None
                ),
            )
            for c in columns
        }

    def last_modified(self, table: str, column: str) -> datetime | None:  # noqa: ARG002
        """Find max parseable datetime in `column`. Skips unparseable cells."""
        latest: datetime | None = None
        for row in _iter_rows(self._path):
            v = row.get(column, "")
            if not v:
                continue
            parsed = _try_datetime(v)
            if parsed is None:
                continue
            # Normalise tz: naive → UTC for comparability
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            if latest is None or parsed > latest:
                latest = parsed
        return latest

    def primary_key_uniqueness(
        self, table: str, pk_columns: list[str]  # noqa: ARG002
    ) -> tuple[int, int]:
        if not pk_columns:
            raise ConnectorError("primary_key_uniqueness needs at least 1 column")

        seen: Counter = Counter()
        total = 0
        for row in _iter_rows(self._path):
            total += 1
            key = tuple(row.get(c, "") for c in pk_columns)
            seen[key] += 1
        return total, len(seen)

    def close(self) -> None:
        # No persistent handle — each method opens/closes the file.
        return
