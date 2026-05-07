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

from app.core import secrets as secret_store
from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.dataset_source import DatasetSourceConnection
from app.models.operations import AIJobRun
from app.models.owner import Owner
from app.repositories import connection_repo
from app.schemas.connection import (
    ConnectionHealthResponse,
    ConnectionRead,
    ConnectionTestResponse,
    DiscoveredColumnPreview,
    LastCrawlSummary,
    ListTablesResponse,
    RegisterFromConnectionResponse,
    ResyncSchemaResponse,
    SchemaDiffEntry,
)
from app.services import audit_service, lineage_service
from app.services.catalog_service import slugify
from app.services.readiness.connectors import (
    Connector,
    ConnectorError,
    DiscoveredColumn,
    get_connector,
)
from app.services.readiness.connectors import csv_file  # noqa: F401 — register
from app.services.readiness.connectors import postgres  # noqa: F401 — register

log = logging.getLogger(__name__)


# Health status enum — kept as plain strings to match column type. Centralised
# so callers don't drift into typos.
HEALTH_OK = "ok"
HEALTH_FAILED = "failed"
HEALTH_UNAUTHORIZED = "unauthorized"
HEALTH_TIMEOUT = "timeout"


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


def list_tables(
    *, connector_type: str, dsn: str
) -> ListTablesResponse:
    """Probe a source and return its visible table list. Wraps errors into
    `ok=false` envelope so the wizard can show field-level validation —
    same contract as `test_connection`.
    """
    connector = None
    try:
        connector = get_connector(connector_type, dsn)
        tables = connector.list_tables()
    except ConnectorError as exc:
        return ListTablesResponse(
            ok=False,
            connector_type=connector_type,
            error=str(exc),
        )
    except Exception as exc:  # noqa: BLE001 — DB drivers raise zoo of errors
        log.warning("list_tables failed (%s): %s", connector_type, exc)
        return ListTablesResponse(
            ok=False,
            connector_type=connector_type,
            error=f"{type(exc).__name__}: {exc}",
        )
    finally:
        if connector is not None:
            try:
                connector.close()
            except Exception:  # noqa: BLE001
                pass

    return ListTablesResponse(
        ok=True,
        connector_type=connector_type,
        tables=tables,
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
    # Phase 4: store DSN as a secret reference, not plaintext.
    dsn_ref = secret_store.put_secret(dsn)
    src = (
        db.query(DatasetSourceConnection)
        .filter(DatasetSourceConnection.dataset_id == dataset.id)
        .first()
    )
    if src:
        src.connector_type = connector_type
        src.dsn = None              # clear legacy plaintext on re-register
        src.dsn_ref = dsn_ref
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
            dsn=None,
            dsn_ref=dsn_ref,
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

    # 8. Phase 8 — auto-fire scoring jobs. Both happen async; in eager-Celery
    #    mode (dev) they run inline so the response carries terminal results.
    assess_job_id, classify_job_id = _maybe_fire_auto_scoring(
        db, dataset_id=dataset.id, actor=f"register:{dataset.name}"
    )

    return RegisterFromConnectionResponse(
        dataset_id=dataset.id,
        dataset_name=dataset.name,
        columns_created=created,
        columns_updated=updated,
        connection_id=src.id,
        created_at=datetime.now(timezone.utc),
        assess_job_id=assess_job_id,
        classify_job_id=classify_job_id,
    )


def _maybe_fire_auto_scoring(
    db: Session, *, dataset_id: int, actor: str
) -> tuple[int | None, int | None]:
    """Fire readiness + (optional) classification on register.

    Gates:
      - readiness: AUTO_ASSESS_ON_REGISTER + no recent assessment (within
        AUTO_SCORE_SKIP_HOURS).
      - classification: AUTO_CLASSIFY_ON_REGISTER + OPENAI_API_KEY set + no
        recent classification.

    Returns (assess_job_id, classify_job_id) — None for any that didn't fire.
    Failures (e.g. eager task crashes) propagate as exceptions; ifre-raised
    they would roll the calling transaction. We isolate via try/except so
    the register call itself never breaks because of scoring trouble.
    """
    from datetime import timedelta

    from app.core.config import settings as cfg
    from app.models.readiness_v2 import ReadinessAssessmentV2
    from app.models.sensitivity import SensitivityClassification
    from app.workers.tasks import enqueue_assess, enqueue_classify

    now = datetime.now(timezone.utc)
    skip_window = now - timedelta(hours=cfg.AUTO_SCORE_SKIP_HOURS)

    assess_job_id: int | None = None
    classify_job_id: int | None = None

    if cfg.AUTO_ASSESS_ON_REGISTER:
        recent = (
            db.query(ReadinessAssessmentV2.id)
            .filter(
                ReadinessAssessmentV2.dataset_id == dataset_id,
                ReadinessAssessmentV2.computed_at > skip_window,
            )
            .first()
        )
        if recent is None:
            try:
                job = enqueue_assess(
                    db,
                    dataset_id=dataset_id,
                    profile_code=None,
                    computed_by=actor,
                )
                assess_job_id = job.id
            except Exception as exc:  # noqa: BLE001
                log.warning(
                    "Auto-assess fire failed for dataset %d: %s", dataset_id, exc
                )

    # classify_sensitivity has internal graceful LLM-fallback (rules-only) so
    # we don't gate on OPENAI_API_KEY — even without a key, rules detect VN PII
    # / payment / id signals meaningfully. Disable via AUTO_CLASSIFY_ON_REGISTER.
    if cfg.AUTO_CLASSIFY_ON_REGISTER:
        recent_cls = (
            db.query(SensitivityClassification.id)
            .filter(
                SensitivityClassification.dataset_id == dataset_id,
                SensitivityClassification.classified_at > skip_window,
            )
            .first()
        )
        if recent_cls is None:
            try:
                job = enqueue_classify(
                    db, dataset_id=dataset_id, computed_by=actor
                )
                classify_job_id = job.id
            except Exception as exc:  # noqa: BLE001
                log.warning(
                    "Auto-classify fire failed for dataset %d: %s",
                    dataset_id, exc,
                )

    return assess_job_id, classify_job_id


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


# ---- Phase 2 — lifecycle CRUD --------------------------------------------


# ---- Phase 6 — CSV upload helpers ---------------------------------------


def csv_dsn_from_path(path: str) -> str:
    """Encode a local file path as a `csv:///abs/path` DSN.

    On Windows the absolute path begins with a drive letter (`C:\\...`); we
    prefix with `/` so urlparse round-trips cleanly. The connector strips the
    leading slash on Windows paths.
    """
    import os as _os
    from urllib.parse import quote

    abs_path = _os.path.abspath(path)
    # Normalise separators so the DSN is portable across platforms
    abs_path = abs_path.replace("\\", "/")
    if not abs_path.startswith("/"):
        abs_path = "/" + abs_path
    return f"csv://{quote(abs_path, safe='/:')}"


def resolve_connection_dsn(conn: DatasetSourceConnection) -> str:
    """Get the plain DSN for a connection, regardless of where it's stored.

    Phase 4: prefer `dsn_ref` (secret store). Fall back to legacy plaintext
    `dsn` for un-migrated rows. After backfill those should be gone.
    """
    if conn.dsn_ref:
        plain = secret_store.resolve_secret(conn.dsn_ref)
        if plain is None:
            raise secret_store.SecretError(
                f"Connection {conn.id} dsn_ref resolved to None"
            )
        return plain
    if conn.dsn:
        return conn.dsn
    raise secret_store.SecretError(
        f"Connection {conn.id} has neither dsn_ref nor dsn"
    )


def _mask_dsn(dsn: str) -> str:
    """Strip password from a DSN for safe display.

    Best-effort — handles standard `scheme://user:pass@host/db` form. If the
    pattern doesn't match, returns the original string unchanged (better to
    show something than break the UI). Plaintext storage is still a Phase 4
    concern; this only protects the read path.
    """
    if "://" not in dsn:
        return dsn
    scheme, rest = dsn.split("://", 1)
    if "@" not in rest:
        return dsn
    creds, host_part = rest.rsplit("@", 1)
    if ":" not in creds:
        # `user@host` form — no password to mask
        return dsn
    user, _ = creds.split(":", 1)
    return f"{scheme}://{user}:***@{host_part}"


def to_read(
    conn: DatasetSourceConnection,
    db: Session | None = None,
) -> ConnectionRead:
    """Map ORM → Pydantic, masking DSN.

    Resolves the secret to mask its content (so the user sees a real-looking
    DSN with the password redacted), but never returns plaintext.

    `db` is optional — when supplied, populates `last_crawl` from the most
    recent `connection_crawl` AIJobRun. Callers without a session (rare) get
    None and the FE just hides the drift indicator.
    """
    try:
        plain = resolve_connection_dsn(conn)
        masked = _mask_dsn(plain)
    except secret_store.SecretError:
        masked = "<unresolvable>"

    last_crawl = _last_crawl_for_dataset(db, conn.dataset_id) if db is not None else None

    return ConnectionRead(
        id=conn.id,
        dataset_id=conn.dataset_id,
        dataset_name=conn.dataset.name if conn.dataset else "",
        connector_type=conn.connector_type,
        dsn_masked=masked,
        source_table=conn.source_table,
        primary_key_columns=conn.primary_key_columns,
        mandatory_columns=conn.mandatory_columns,
        freshness_column=conn.freshness_column,
        freshness_sla_days=conn.freshness_sla_days,
        sample_size_cap=conn.sample_size_cap,
        active=conn.active,
        last_health_check_at=conn.last_health_check_at,
        last_health_status=conn.last_health_status,
        last_health_error=conn.last_health_error,
        last_crawl=last_crawl,
        created_at=conn.created_at,
    )


def _last_crawl_for_dataset(db: Session, dataset_id: int) -> LastCrawlSummary | None:
    """Latest scheduled-crawl run for a dataset, if any.

    Reads from ai_job_runs (job_type='connection_crawl'). Returns None when no
    crawl has run — the FE renders this as "never crawled" / hides the drift
    badge entirely.
    """
    row = (
        db.query(AIJobRun)
        .filter(
            AIJobRun.dataset_id == dataset_id,
            AIJobRun.job_type == "connection_crawl",
            AIJobRun.completed_at.is_not(None),
        )
        .order_by(AIJobRun.id.desc())
        .first()
    )
    if row is None or row.result_json is None:
        return None

    rj = row.result_json
    # Failed crawls don't have count fields; they have {error, error_type}
    if row.status == "failed":
        return LastCrawlSummary(
            completed_at=row.completed_at,
            status="failed",
            drift_detected=False,
            columns_added=0,
            columns_removed=0,
            columns_type_changed=0,
            columns_nullable_changed=0,
        )

    return LastCrawlSummary(
        completed_at=row.completed_at,
        status=row.status,
        drift_detected=bool(rj.get("drift_detected", False)),
        columns_added=int(rj.get("columns_added", 0)),
        columns_removed=int(rj.get("columns_removed", 0)),
        columns_type_changed=int(rj.get("columns_type_changed", 0)),
        columns_nullable_changed=int(rj.get("columns_nullable_changed", 0)),
    )


def update_connection(
    db: Session,
    *,
    connection_id: int,
    actor_id: int,
    primary_key_columns: list[str] | None = None,
    mandatory_columns: list[str] | None = None,
    freshness_column: str | None = None,
    freshness_sla_days: int | None = None,
    sample_size_cap: int | None = None,
    active: bool | None = None,
) -> DatasetSourceConnection | None:
    """Patch editable fields. Returns None if connection_id not found.

    Uses sentinel-style: any field passed as `None` is left unchanged. To clear
    an array/text field explicitly, pass `[]` / `""` — but for arrays SQLA will
    coerce these to NULL anyway, so the practical clear path is via UI sending
    `null` (which currently can't be distinguished from "no change"). Phase 3
    will tighten this with a dedicated PATCH-with-Json-Merge-Patch semantics.
    """
    conn = connection_repo.get_connection(db, connection_id)
    if conn is None:
        return None

    changes: dict = {}
    if primary_key_columns is not None:
        changes["primary_key_columns"] = primary_key_columns
        conn.primary_key_columns = primary_key_columns
    if mandatory_columns is not None:
        changes["mandatory_columns"] = mandatory_columns
        conn.mandatory_columns = mandatory_columns
    if freshness_column is not None:
        changes["freshness_column"] = freshness_column
        conn.freshness_column = freshness_column
    if freshness_sla_days is not None:
        changes["freshness_sla_days"] = freshness_sla_days
        conn.freshness_sla_days = freshness_sla_days
    if sample_size_cap is not None:
        changes["sample_size_cap"] = sample_size_cap
        conn.sample_size_cap = sample_size_cap
    if active is not None:
        changes["active"] = active
        conn.active = active

    if changes:
        audit_service.log(
            db,
            actor_id=actor_id,
            action="update_connection",
            entity_type="dataset_source_connection",
            entity_id=conn.id,
            payload={"dataset_id": conn.dataset_id, "changes": changes},
        )
    db.commit()
    db.refresh(conn)
    return conn


def delete_connection(db: Session, *, connection_id: int, actor_id: int) -> bool:
    """Hard-delete (UNIQUE per dataset_id, easy to recreate).

    The dataset record itself is NOT deleted — only the live source link.
    Existing dataset_columns stay intact so downstream lineage references
    survive."""
    conn = connection_repo.get_connection(db, connection_id)
    if conn is None:
        return False
    audit_service.log(
        db,
        actor_id=actor_id,
        action="delete_connection",
        entity_type="dataset_source_connection",
        entity_id=conn.id,
        payload={
            "dataset_id": conn.dataset_id,
            "connector_type": conn.connector_type,
            "source_table": conn.source_table,
        },
    )
    db.delete(conn)
    db.commit()
    return True


# ---- Health check + resync schema ---------------------------------------


def _classify_error(exc: Exception) -> tuple[str, str]:
    """Map an exception to (status_code, human_msg).

    Heuristic — driver errors are noisy and inconsistent across PG/SF/BQ. We
    scan the message for known fragments. Falls back to FAILED with the raw
    error when nothing matches.
    """
    msg = str(exc)
    lower = msg.lower()
    if "timeout" in lower or "timed out" in lower:
        return HEALTH_TIMEOUT, msg
    if (
        "authentication" in lower
        or "permission denied" in lower
        or "access denied" in lower
        or "password" in lower
        or "unauthorized" in lower
        or "forbidden" in lower
    ):
        return HEALTH_UNAUTHORIZED, msg
    return HEALTH_FAILED, msg


def health_check(db: Session, *, connection_id: int) -> ConnectionHealthResponse | None:
    """Probe the source — `count(table)` is cheap and exercises auth + reachability.

    Persists the result to `last_health_*` columns so list views can render
    badges without re-probing. Returns None if connection not found."""
    conn = connection_repo.get_connection(db, connection_id)
    if conn is None:
        return None

    now = datetime.now(timezone.utc)
    status_code = HEALTH_OK
    error: str | None = None
    total: int | None = None

    connector: Connector | None = None
    try:
        plain_dsn = resolve_connection_dsn(conn)
        connector = get_connector(conn.connector_type, plain_dsn)
        total = connector.count(conn.source_table)
    except ConnectorError as exc:
        status_code, error = _classify_error(exc)
    except Exception as exc:  # noqa: BLE001 — DB drivers raise wide range
        log.warning("health_check failed for connection %d: %s", connection_id, exc)
        status_code, error = _classify_error(exc)
    finally:
        if connector is not None:
            try:
                connector.close()
            except Exception:  # noqa: BLE001
                pass

    conn.last_health_check_at = now
    conn.last_health_status = status_code
    conn.last_health_error = error
    db.commit()

    return ConnectionHealthResponse(
        connection_id=connection_id,
        status=status_code,
        error=error,
        total_rows=total,
        checked_at=now,
    )


def _build_diff(
    existing: list[DatasetColumn], discovered: list[DiscoveredColumn]
) -> tuple[list[SchemaDiffEntry], dict[str, int]]:
    """Compute schema diff. NEVER deletes — `removed` is informational only.

    Returns (entries, counters) where counters has keys: added, removed,
    type_changed, nullable_changed.
    """
    discovered_by_name = {c.name: c for c in discovered}
    existing_by_name = {c.column_name: c for c in existing}

    entries: list[SchemaDiffEntry] = []
    added = removed = type_changed = nullable_changed = 0

    for name, disc in discovered_by_name.items():
        if name not in existing_by_name:
            entries.append(
                SchemaDiffEntry(
                    column_name=name,
                    change="added",
                    after={"data_type": disc.data_type, "nullable": disc.nullable},
                )
            )
            added += 1
            continue
        ex = existing_by_name[name]
        if ex.data_type != disc.data_type:
            entries.append(
                SchemaDiffEntry(
                    column_name=name,
                    change="type_changed",
                    before={"data_type": ex.data_type, "nullable": ex.nullable},
                    after={"data_type": disc.data_type, "nullable": disc.nullable},
                )
            )
            type_changed += 1
        elif ex.nullable != disc.nullable:
            entries.append(
                SchemaDiffEntry(
                    column_name=name,
                    change="nullable_changed",
                    before={"data_type": ex.data_type, "nullable": ex.nullable},
                    after={"data_type": disc.data_type, "nullable": disc.nullable},
                )
            )
            nullable_changed += 1

    for name, ex in existing_by_name.items():
        if name not in discovered_by_name:
            entries.append(
                SchemaDiffEntry(
                    column_name=name,
                    change="removed",
                    before={"data_type": ex.data_type, "nullable": ex.nullable},
                )
            )
            removed += 1

    return entries, {
        "added": added,
        "removed": removed,
        "type_changed": type_changed,
        "nullable_changed": nullable_changed,
    }


def resync_schema(
    db: Session, *, connection_id: int, actor_id: int | None
) -> ResyncSchemaResponse | None:
    """Re-discover columns from live source, upsert + audit-log the diff.

    Removed columns are NOT deleted (FK cascade safety + steward-curated
    metadata preservation) — only reported in the diff payload.

    `actor_id=None` skips the audit-log write — used by the scheduled crawler,
    where the AIJobRun row already captures who/when/result. Audit log is
    reserved for human-initiated changes.
    """
    conn = connection_repo.get_connection(db, connection_id)
    if conn is None:
        return None

    connector = get_connector(conn.connector_type, resolve_connection_dsn(conn))
    try:
        discovered = connector.discover_schema(conn.source_table)
    finally:
        try:
            connector.close()
        except Exception:  # noqa: BLE001
            pass

    if not discovered:
        raise ConnectorError(
            f"No columns discovered for {conn.source_table!r} — table may have "
            f"been dropped or service account lost SELECT on information_schema"
        )

    existing_cols = (
        db.query(DatasetColumn)
        .filter(DatasetColumn.dataset_id == conn.dataset_id)
        .all()
    )
    diff, counts = _build_diff(existing_cols, discovered)

    # Upsert (same logic as discover_and_register's column path)
    _upsert_columns(db, conn.dataset_id, discovered)

    now = datetime.now(timezone.utc)
    conn.last_health_check_at = now
    conn.last_health_status = HEALTH_OK
    conn.last_health_error = None

    if actor_id is not None:
        audit_service.log(
            db,
            actor_id=actor_id,
            action="resync_connection_schema",
            entity_type="dataset_source_connection",
            entity_id=conn.id,
            payload={
                "dataset_id": conn.dataset_id,
                "counts": counts,
                "diff": [d.model_dump() for d in diff],
            },
        )
    db.commit()

    return ResyncSchemaResponse(
        connection_id=conn.id,
        dataset_id=conn.dataset_id,
        columns_added=counts["added"],
        columns_removed=counts["removed"],
        columns_type_changed=counts["type_changed"],
        columns_nullable_changed=counts["nullable_changed"],
        diff=diff,
        resynced_at=now,
    )
