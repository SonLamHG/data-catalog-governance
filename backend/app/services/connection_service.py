"""Connection service: test live source + register dataset from a connection.

Phase 1 of the Connector roadmap. Adds two operations the catalog needs to
populate `datasets` + `dataset_columns` directly from a live source instead of
forcing admin to hand-author a `columns.csv`.

  - test_connection(): connect, count rows, discover schema. No persistence.
  - discover_and_register_dataset(): full upsert path —
      1. ensure connector is reachable
      2. discover schema
      3. upsert Owner (if owner_team given)
      4. upsert Dataset + DatasetColumn rows from discovered schema
      5. upsert DatasetSourceConnection so future readiness scans can profile
      6. register import lineage (source_system → dataset)

Phase 2 will add CRUD for the connection itself; Phase 4 moves DSN to vault.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.dataset_source import DatasetSourceConnection
from app.models.owner import Owner
from app.schemas.connection import (
    ConnectionTestResponse,
    DiscoveredColumnPreview,
    RegisterFromConnectionResponse,
)
from app.services import lineage_service
from app.services.catalog_service import slugify
from app.services.readiness.connectors import (
    ConnectorError,
    DiscoveredColumn,
    get_connector,
)
from app.services.readiness.connectors import postgres  # noqa: F401 — register

log = logging.getLogger(__name__)


def test_connection(
    *, connector_type: str, dsn: str, source_table: str
) -> ConnectionTestResponse:
    """Try to connect, count rows, discover schema. Never raises — wraps errors
    into the response so the FE can surface them as field-level validation."""
    connector = None
    try:
        connector = get_connector(connector_type, dsn)
        total = connector.count(source_table)
        cols = connector.discover_schema(source_table)
    except ConnectorError as exc:
        return ConnectionTestResponse(
            ok=False,
            connector_type=connector_type,
            source_table=source_table,
            error=str(exc),
        )
    except Exception as exc:  # noqa: BLE001 — DB drivers raise zoo of errors
        log.warning("test_connection failed (%s): %s", connector_type, exc)
        return ConnectionTestResponse(
            ok=False,
            connector_type=connector_type,
            source_table=source_table,
            error=f"{type(exc).__name__}: {exc}",
        )
    finally:
        if connector is not None:
            try:
                connector.close()
            except Exception:  # noqa: BLE001 — close is best-effort
                pass

    return ConnectionTestResponse(
        ok=True,
        connector_type=connector_type,
        source_table=source_table,
        total_rows=total,
        columns=[
            DiscoveredColumnPreview(
                name=c.name,
                data_type=c.data_type,
                nullable=c.nullable,
                ordinal_position=c.ordinal_position,
                comment=c.comment,
            )
            for c in cols
        ],
    )


def discover_and_register_dataset(
    db: Session,
    *,
    connector_type: str,
    dsn: str,
    source_table: str,
    dataset_name: str,
    description: str | None = None,
    business_description: str | None = None,
    source_system: str,
    owner_team: str | None = None,
    tags: list[str] | None = None,
    primary_key_columns: list[str] | None = None,
    mandatory_columns: list[str] | None = None,
    freshness_column: str | None = None,
    freshness_sla_days: int | None = None,
) -> RegisterFromConnectionResponse:
    """Create or update a dataset by introspecting the live source.

    Idempotent: re-running with the same `dataset_name` upserts columns
    (matched on column_name) and replaces tags. The `dataset_source_connections`
    row is unique per dataset_id, so it gets overwritten too.
    """
    # 1. Connect + discover before touching DB — fail fast if source unreachable
    connector = get_connector(connector_type, dsn)
    try:
        discovered = connector.discover_schema(source_table)
    finally:
        try:
            connector.close()
        except Exception:  # noqa: BLE001
            pass

    if not discovered:
        raise ConnectorError(
            f"No columns discovered for {source_table!r} — table may not exist "
            f"or service account lacks SELECT on information_schema"
        )

    # 2. Upsert owner
    owner = None
    if owner_team:
        owner = db.query(Owner).filter(Owner.name == owner_team).first()
        if not owner:
            owner = Owner(name=owner_team, type="team")
            db.add(owner)
            db.flush()

    # 3. Upsert dataset
    dataset = db.query(Dataset).filter(Dataset.name == dataset_name).first()
    if dataset:
        if description is not None:
            dataset.description = description
        if business_description is not None:
            dataset.business_description = business_description
        dataset.source_system = source_system
        if owner is not None:
            dataset.owner_id = owner.id
    else:
        dataset = Dataset(
            name=dataset_name,
            slug=slugify(dataset_name),
            description=description,
            business_description=business_description,
            source_system=source_system,
            owner_id=owner.id if owner else None,
            status="active",
        )
        db.add(dataset)
    db.flush()

    # 4. Tags — replace
    db.query(DatasetTag).filter(DatasetTag.dataset_id == dataset.id).delete()
    for tag in tags or []:
        tag = tag.strip()
        if tag:
            db.add(DatasetTag(dataset_id=dataset.id, tag=tag))

    # 5. Columns — upsert by (dataset_id, column_name) to preserve column id
    #    (column_lineage_edges has FK on dataset_columns.id without cascade,
    #    so DELETE+INSERT would break lineage references).
    created, updated = _upsert_columns(db, dataset.id, discovered)

    # 6. dataset_source_connections — upsert (UNIQUE on dataset_id)
    src = (
        db.query(DatasetSourceConnection)
        .filter(DatasetSourceConnection.dataset_id == dataset.id)
        .first()
    )
    if src:
        src.connector_type = connector_type
        src.dsn = dsn
        src.source_table = source_table
        src.primary_key_columns = primary_key_columns
        src.mandatory_columns = mandatory_columns
        src.freshness_column = freshness_column
        src.freshness_sla_days = freshness_sla_days
        src.active = True
    else:
        src = DatasetSourceConnection(
            dataset_id=dataset.id,
            connector_type=connector_type,
            dsn=dsn,
            source_table=source_table,
            primary_key_columns=primary_key_columns,
            mandatory_columns=mandatory_columns,
            freshness_column=freshness_column,
            freshness_sla_days=freshness_sla_days,
            active=True,
        )
        db.add(src)
    db.flush()

    # 7. Lineage: source_system → dataset (no import_job_id since this isn't CSV)
    try:
        lineage_service.register_import_lineage(
            db,
            source_system=source_system,
            target_dataset_id=dataset.id,
            import_job_id=None,
        )
    except Exception as exc:  # noqa: BLE001 — lineage is best-effort here
        log.warning("Lineage registration failed for %s: %s", dataset_name, exc)

    db.commit()
    db.refresh(dataset)
    db.refresh(src)

    return RegisterFromConnectionResponse(
        dataset_id=dataset.id,
        dataset_name=dataset.name,
        columns_created=created,
        columns_updated=updated,
        connection_id=src.id,
        created_at=datetime.now(timezone.utc),
    )


def _upsert_columns(
    db: Session, dataset_id: int, discovered: list[DiscoveredColumn]
) -> tuple[int, int]:
    """Upsert dataset_columns rows. Returns (created_count, updated_count).

    Discovered columns missing from `discovered` are NOT deleted — Phase 2
    schema-drift detection will surface those as warnings, not silent removal.
    """
    existing = {
        c.column_name: c
        for c in db.query(DatasetColumn).filter(DatasetColumn.dataset_id == dataset_id).all()
    }
    created = 0
    updated = 0
    for col in discovered:
        existing_col = existing.get(col.name)
        if existing_col is None:
            db.add(
                DatasetColumn(
                    dataset_id=dataset_id,
                    column_name=col.name,
                    data_type=col.data_type,
                    nullable=col.nullable,
                    description=col.comment,
                )
            )
            created += 1
        else:
            existing_col.data_type = col.data_type
            existing_col.nullable = col.nullable
            # Only overwrite description if source has a comment AND existing is empty.
            # Steward-curated descriptions should not be clobbered by re-discovery.
            if col.comment and not existing_col.description:
                existing_col.description = col.comment
            updated += 1
    return created, updated
