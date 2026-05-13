"""Postgres source connector.

Read-only operations on a remote Postgres. Uses SQLAlchemy core to avoid
needing the full ORM for ad-hoc queries.

Sampling strategy: TABLESAMPLE SYSTEM if rows >> sample_size, else random
ORDER BY md5() for small tables. Stratified-by-column when caller supplies
`order_by` — uses NTILE-based bucketing for even time coverage.

Identifiers (table/column names) are quoted. We DO NOT take user-supplied
table names from API requests — names come from `dataset_source_connections`
which is admin-managed. Still, defensive quoting prevents injection if that
trust ever erodes.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.services.readiness.connectors.base import (
    ColumnStats,
    Connector,
    ConnectorError,
    DiscoveredColumn,
    SampleResult,
    register_connector,
)


def _quote_ident(name: str) -> str:
    """Defensive double-quote of Postgres identifier. Bans embedded quotes."""
    if '"' in name or "\x00" in name:
        raise ConnectorError(f"Invalid identifier (contains quote/null): {name!r}")
    return f'"{name}"'


def _quote_qualified(table: str) -> str:
    """Quote a possibly-schema-qualified table name (`schema.table`)."""
    parts = table.split(".")
    if len(parts) == 1:
        return _quote_ident(parts[0])
    if len(parts) == 2:
        return f"{_quote_ident(parts[0])}.{_quote_ident(parts[1])}"
    raise ConnectorError(f"Invalid table identifier: {table!r}")


def _split_schema_table(table: str) -> tuple[str, str]:
    """Return (schema, table) — defaults to 'public' if unqualified."""
    parts = table.split(".")
    if len(parts) == 1:
        return "public", parts[0]
    if len(parts) == 2:
        return parts[0], parts[1]
    raise ConnectorError(f"Invalid table identifier: {table!r}")


@register_connector("postgres")
class PostgresConnector:
    connector_type = "postgres"

    def __init__(self, dsn: str) -> None:
        # pool_pre_ping=True so transient broken connections recover; small pool
        # since profiling jobs are short-lived.
        self._engine: Engine = create_engine(
            dsn,
            pool_size=2,
            max_overflow=2,
            pool_pre_ping=True,
            pool_recycle=300,
            connect_args={"options": "-c statement_timeout=60000"},  # 60s cap
        )

    def list_tables(self) -> list[str]:
        """Enumerate base tables visible to the connecting role.

        Filters out PG system schemas. Returns `schema.table`. Order: schema
        then table name, so the wizard dropdown is alphabetical-friendly.
        """
        sql = """
            SELECT table_schema || '.' || table_name AS qualified
            FROM information_schema.tables
            WHERE table_schema NOT IN (
                'pg_catalog', 'information_schema', 'pg_toast'
            )
              AND table_type = 'BASE TABLE'
            ORDER BY table_schema, table_name
        """
        with self._engine.connect() as conn:
            return [row[0] for row in conn.execute(text(sql)).all()]

    def discover_schema(self, table: str) -> list[DiscoveredColumn]:
        """Read column metadata from information_schema + pg_catalog.

        Comments come from `pg_catalog.col_description(oid, attnum)`. We join
        on `pg_class` to resolve the oid for the target relation.
        """
        schema, table_name = _split_schema_table(table)
        # Bind names as parameters — never interpolate into SQL string.
        sql = """
            SELECT
                c.column_name,
                c.data_type,
                c.udt_name,
                c.character_maximum_length,
                c.is_nullable,
                c.ordinal_position,
                pgd.description AS comment
            FROM information_schema.columns c
            LEFT JOIN pg_catalog.pg_class pgc
                ON pgc.relname = c.table_name
                AND pgc.relnamespace = (
                    SELECT oid FROM pg_catalog.pg_namespace WHERE nspname = c.table_schema
                )
            LEFT JOIN pg_catalog.pg_description pgd
                ON pgd.objoid = pgc.oid AND pgd.objsubid = c.ordinal_position
            WHERE c.table_schema = :schema AND c.table_name = :table
            ORDER BY c.ordinal_position
        """
        with self._engine.connect() as conn:
            rows = conn.execute(text(sql), {"schema": schema, "table": table_name}).mappings().all()

        out: list[DiscoveredColumn] = []
        for r in rows:
            # Render type as user expects: "varchar(255)", "int4", "timestamptz".
            # information_schema's `data_type` is verbose ("character varying");
            # `udt_name` is the short Postgres name. Prefer udt_name + length.
            udt = r["udt_name"]
            length = r["character_maximum_length"]
            if length is not None and udt in ("varchar", "bpchar", "char"):
                rendered = f"{udt}({length})"
            else:
                rendered = udt or r["data_type"]
            out.append(
                DiscoveredColumn(
                    name=r["column_name"],
                    data_type=rendered,
                    nullable=r["is_nullable"] == "YES",
                    ordinal_position=int(r["ordinal_position"]),
                    comment=r["comment"],
                )
            )
        return out

    def count(self, table: str) -> int:
        sql = f"SELECT COUNT(*) AS n FROM {_quote_qualified(table)}"
        with self._engine.connect() as conn:
            return int(conn.execute(text(sql)).scalar_one())

    def iter_rows(self, table: str) -> Iterator[dict[str, Any]]:
        """Stream all rows with a server-side cursor.

        `stream_results=True` + yield_per keeps memory bounded regardless of
        table size. Connection stays open for the lifetime of the generator —
        caller must drain or close.
        """
        sql = f"SELECT * FROM {_quote_qualified(table)}"
        with self._engine.connect().execution_options(stream_results=True) as conn:
            result = conn.execute(text(sql)).yield_per(1000)
            cols = list(result.keys())
            for row in result:
                yield dict(zip(cols, row))

    def sample(
        self,
        table: str,
        size: int,
        *,
        order_by: str | None = None,
    ) -> SampleResult:
        if size <= 0:
            raise ConnectorError(f"sample size must be positive: {size}")

        total = self.count(table)
        if total == 0:
            return SampleResult(rows=[], total_rows=0, sample_size=0, sampling_strategy="full")

        qtable = _quote_qualified(table)

        if total <= size:
            sql = f"SELECT * FROM {qtable}"
            strategy = "full"
        elif order_by:
            qcol = _quote_ident(order_by)
            # NTILE-based stratification: divide table into `size` buckets by
            # order_by, take 1 row per bucket. Even coverage of time range.
            sql = (
                f"WITH bucketed AS ("
                f"  SELECT *, NTILE(:n) OVER (ORDER BY {qcol}) AS _bucket "
                f"  FROM {qtable}"
                f"), picked AS ("
                f"  SELECT *, ROW_NUMBER() OVER (PARTITION BY _bucket ORDER BY random()) AS _rn "
                f"  FROM bucketed"
                f") SELECT * FROM picked WHERE _rn = 1"
            )
            strategy = "stratified"
        else:
            # System sampling is fast for large tables; falls back to random
            # selection within sampled blocks. Over-sample 10× and floor the
            # ratio at 1% — TABLESAMPLE SYSTEM picks whole pages, so a tiny
            # ratio on a small/medium table easily rounds to zero pages and
            # returns no rows. The floor keeps the page count reliably > 0.
            ratio = min(100.0, max(1.0, (size / total) * 100.0 * 10))
            sql = (
                f"SELECT * FROM {qtable} TABLESAMPLE SYSTEM ({ratio}) "
                f"ORDER BY random() LIMIT :n"
            )
            strategy = "random"

        with self._engine.connect() as conn:
            result = conn.execute(text(sql), {"n": size})
            cols = list(result.keys())
            rows = [
                {c: v for c, v in zip(cols, row) if not c.startswith("_")}
                for row in result
            ]
            # Defence-in-depth: on huge tables, even the floored ratio can
            # round to zero pages. If TABLESAMPLE came back empty, fall back
            # to plain ORDER BY random() so preview never silently shows 0
            # rows on a non-empty table.
            if not rows and strategy == "random":
                fallback_sql = f"SELECT * FROM {qtable} ORDER BY random() LIMIT :n"
                result = conn.execute(text(fallback_sql), {"n": size})
                cols = list(result.keys())
                rows = [
                    {c: v for c, v in zip(cols, row) if not c.startswith("_")}
                    for row in result
                ]

        return SampleResult(
            rows=rows,
            total_rows=total,
            sample_size=len(rows),
            sampling_strategy=strategy,
        )

    def column_stats(self, table: str, columns: list[str]) -> dict[str, ColumnStats]:
        if not columns:
            return {}

        qtable = _quote_qualified(table)
        # Build one query computing null + non-null counts per column.
        # distinct_count via approx (HyperLogLog) too expensive — exact is
        # fine for sample-sized tables; production cap on COUNT(DISTINCT) for
        # very large columns happens at the caller level.
        select_parts: list[str] = []
        for col in columns:
            qcol = _quote_ident(col)
            select_parts.append(
                f"COUNT(*) FILTER (WHERE {qcol} IS NULL) AS {_quote_ident(f'{col}__null')}, "
                f"COUNT(*) FILTER (WHERE {qcol} IS NOT NULL) AS {_quote_ident(f'{col}__nonnull')}, "
                f"COUNT(DISTINCT {qcol}) AS {_quote_ident(f'{col}__distinct')}"
            )
        sql = f"SELECT {', '.join(select_parts)} FROM {qtable}"

        with self._engine.connect() as conn:
            row = conn.execute(text(sql)).mappings().one()

        out: dict[str, ColumnStats] = {}
        for col in columns:
            out[col] = ColumnStats(
                column_name=col,
                null_count=int(row[f"{col}__null"]),
                non_null_count=int(row[f"{col}__nonnull"]),
                distinct_count=int(row[f"{col}__distinct"]),
            )
        return out

    def last_modified(self, table: str, column: str) -> datetime | None:
        qtable = _quote_qualified(table)
        qcol = _quote_ident(column)
        sql = f"SELECT MAX({qcol}) AS m FROM {qtable}"
        try:
            with self._engine.connect() as conn:
                value = conn.execute(text(sql)).scalar_one_or_none()
        except Exception as exc:  # noqa: BLE001 — wrap any SQL error
            raise ConnectorError(f"last_modified failed: {exc}") from exc
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        # Some Postgres types come back as strings under odd configs
        try:
            return datetime.fromisoformat(str(value))
        except ValueError:
            return None

    def primary_key_uniqueness(self, table: str, pk_columns: list[str]) -> tuple[int, int]:
        if not pk_columns:
            raise ConnectorError("primary_key_uniqueness needs at least 1 column")
        qtable = _quote_qualified(table)
        qcols = ", ".join(_quote_ident(c) for c in pk_columns)
        sql = (
            f"SELECT COUNT(*) AS total, COUNT(DISTINCT ({qcols})) AS uniq "
            f"FROM {qtable}"
        )
        with self._engine.connect() as conn:
            row = conn.execute(text(sql)).mappings().one()
        return int(row["total"]), int(row["uniq"])

    def close(self) -> None:
        self._engine.dispose()
