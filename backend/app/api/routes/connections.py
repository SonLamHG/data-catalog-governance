"""Connection endpoints — Phases 1, 2, 6 of Connector roadmap.

Phase 1:
  POST /connections/test          — try DSN, return schema preview, no persist
  POST /datasets/from-connection  — create or upsert dataset by introspecting source

Phase 2:
  GET    /connections             — list (admin/steward)
  GET    /connections/{id}        — detail
  PATCH  /connections/{id}        — edit profiling config + active flag
  DELETE /connections/{id}        — drop the live link (dataset stays)
  POST   /connections/{id}/health — probe + persist last_health_*
  POST   /connections/{id}/resync — re-discover schema + audit-log diff

Phase 6:
  POST /datasets/upload-csv  — upload a CSV file, register it as a dataset
                                with connector_type='csv'
"""
import os
import re
import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_role
from app.core.config import settings
from app.models.user import User
from app.repositories import connection_repo
from app.schemas.connection import (
    ConnectionHealthResponse,
    ConnectionRead,
    ConnectionTestRequest,
    ConnectionTestResponse,
    ConnectionUpdateRequest,
    ListTablesRequest,
    ListTablesResponse,
    RegisterFromConnectionRequest,
    RegisterFromConnectionResponse,
    ResyncSchemaResponse,
    UploadCsvResponse,
)
from app.services import connection_service
from app.services.readiness.connectors import ConnectorError

router = APIRouter(prefix="/connections", tags=["connections"])


@router.post("/list-tables", response_model=ListTablesResponse)
def list_source_tables(
    payload: ListTablesRequest,
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Step-1 wizard helper: enumerate tables visible at this DSN so the user
    picks from a dropdown instead of typing schema/table by memory.

    Errors come back as `ok=false` envelope (consistent with /test).
    """
    return connection_service.list_tables(
        connector_type=payload.connector_type,
        dsn=payload.dsn,
    )


@router.post("/test", response_model=ConnectionTestResponse)
def test_connection(
    payload: ConnectionTestRequest,
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Probe a source: connect, count, discover schema. Never persists.

    Errors don't 500 — they come back as `{ok: false, error: "..."}` so the
    wizard can show field-level validation without a network failure UI.
    """
    return connection_service.test_connection(
        connector_type=payload.connector_type,
        dsn=payload.dsn,
        source_table=payload.source_table,
    )


# ---- Phase 2 — lifecycle endpoints --------------------------------------


@router.get("", response_model=list[ConnectionRead])
def list_connections(
    active_only: bool = Query(False),
    connector_type: str | None = Query(None),
    health_status: str | None = Query(None, description="ok | failed | unauthorized | timeout"),
    dataset_id: int | None = Query(None, description="Return only the connection for this dataset (0 or 1 row)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    rows = connection_repo.list_connections(
        db,
        active_only=active_only,
        connector_type=connector_type,
        health_status=health_status,
        dataset_id=dataset_id,
    )
    return [connection_service.to_read(r, db) for r in rows]


@router.get("/{connection_id}", response_model=ConnectionRead)
def get_connection(
    connection_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    conn = connection_repo.get_connection(db, connection_id)
    if conn is None:
        raise HTTPException(status_code=404, detail="Connection not found")
    return connection_service.to_read(conn, db)


@router.patch("/{connection_id}", response_model=ConnectionRead)
def patch_connection(
    connection_id: int,
    payload: ConnectionUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    conn = connection_service.update_connection(
        db,
        connection_id=connection_id,
        actor_id=current_user.id,
        primary_key_columns=payload.primary_key_columns,
        mandatory_columns=payload.mandatory_columns,
        freshness_column=payload.freshness_column,
        freshness_sla_days=payload.freshness_sla_days,
        sample_size_cap=payload.sample_size_cap,
        active=payload.active,
    )
    if conn is None:
        raise HTTPException(status_code=404, detail="Connection not found")
    return connection_service.to_read(conn, db)


@router.delete("/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_connection(
    connection_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    ok = connection_service.delete_connection(
        db, connection_id=connection_id, actor_id=current_user.id
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Connection not found")


@router.post("/{connection_id}/health", response_model=ConnectionHealthResponse)
def check_health(
    connection_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """On-demand probe. Updates `last_health_*` on the connection row."""
    result = connection_service.health_check(db, connection_id=connection_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Connection not found")
    return result


@router.post("/{connection_id}/resync", response_model=ResyncSchemaResponse)
def resync(
    connection_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Re-introspect schema + upsert dataset_columns. Reports a diff (added,
    removed, type_changed, nullable_changed) and audit-logs it.

    Removed columns are NOT deleted — see service docstring.
    """
    try:
        result = connection_service.resync_schema(
            db, connection_id=connection_id, actor_id=current_user.id
        )
    except ConnectorError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Connection not found")
    return result


# Mounted under the datasets path even though it's in the connections router,
# because UX-wise the endpoint creates a *dataset* — keeping it grouped with
# the rest of /datasets in Swagger is more discoverable than hiding it under
# /connections.
dataset_router = APIRouter(prefix="/datasets", tags=["datasets"])


@dataset_router.post(
    "/from-connection",
    response_model=RegisterFromConnectionResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_from_connection(
    payload: RegisterFromConnectionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Create or upsert a dataset by introspecting a live source's schema.

    Idempotent: same `dataset_name` re-runs upsert columns + connection.
    """
    try:
        return connection_service.discover_and_register_dataset(
            db,
            connector_type=payload.connector_type,
            dsn=payload.dsn,
            source_table=payload.source_table,
            dataset_name=payload.dataset_name,
            description=payload.description,
            business_description=payload.business_description,
            source_system=payload.source_system,
            owner_team=payload.owner_team,
            tags=payload.tags,
            primary_key_columns=payload.primary_key_columns,
            mandatory_columns=payload.mandatory_columns,
            freshness_column=payload.freshness_column,
            freshness_sla_days=payload.freshness_sla_days,
        )
    except ConnectorError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


# ---- Phase 6 — CSV upload -----------------------------------------------


_SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")


def _safe_filename(name: str) -> str:
    """Strip everything that isn't alnum/dot/dash/underscore. Keeps extension."""
    base = os.path.basename(name or "upload.csv")
    cleaned = _SAFE_NAME_RE.sub("_", base)
    return cleaned[:120] or "upload.csv"


@dataset_router.post(
    "/upload-csv",
    response_model=UploadCsvResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_csv_dataset(
    file: UploadFile = File(...),
    dataset_name: str = Form(...),
    source_system: str = Form("CSV_UPLOAD"),
    description: str | None = Form(None),
    business_description: str | None = Form(None),
    owner_team: str | None = Form(None),
    tags: str | None = Form(None, description="Comma-separated tag list"),
    primary_key_columns: str | None = Form(None, description="Comma-separated"),
    mandatory_columns: str | None = Form(None, description="Comma-separated"),
    freshness_column: str | None = Form(None),
    freshness_sla_days: int | None = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    """Persist an uploaded CSV under CSV_UPLOAD_DIR, register it as a dataset
    backed by the `csv` connector. Schema is auto-discovered from the file
    header + a sample of rows for type inference.

    Filename collisions are avoided with a UUID prefix; the original name is
    stored as `source_table` for display.
    """
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted")

    upload_dir = Path(settings.CSV_UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)

    safe_name = _safe_filename(file.filename)
    stored_name = f"{uuid.uuid4().hex}__{safe_name}"
    stored_path = (upload_dir / stored_name).resolve()
    # Defence-in-depth: make sure the resolved path stays inside upload_dir
    # (sanitised filename should already prevent traversal).
    if upload_dir.resolve() not in stored_path.parents:
        raise HTTPException(status_code=400, detail="Invalid filename")

    bytes_written = 0
    with open(stored_path, "wb") as out:
        while True:
            chunk = file.file.read(64 * 1024)
            if not chunk:
                break
            bytes_written += len(chunk)
            if bytes_written > settings.CSV_UPLOAD_MAX_BYTES:
                out.close()
                stored_path.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=413,
                    detail=(
                        f"File exceeds limit of "
                        f"{settings.CSV_UPLOAD_MAX_BYTES // (1024 * 1024)} MB"
                    ),
                )
            out.write(chunk)

    def _csv_split(s: str | None) -> list[str] | None:
        if not s:
            return None
        items = [p.strip() for p in s.split(",") if p.strip()]
        return items or None

    try:
        result = connection_service.discover_and_register_dataset(
            db,
            connector_type="csv",
            dsn=connection_service.csv_dsn_from_path(str(stored_path)),
            source_table=safe_name,  # display only; connector ignores it
            dataset_name=dataset_name,
            description=description,
            business_description=business_description,
            source_system=source_system,
            owner_team=owner_team,
            tags=_csv_split(tags) or [],
            primary_key_columns=_csv_split(primary_key_columns),
            mandatory_columns=_csv_split(mandatory_columns),
            freshness_column=freshness_column,
            freshness_sla_days=freshness_sla_days,
        )
    except ConnectorError as exc:
        # Clean up the file if registration fails — no orphan storage
        stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc))

    return UploadCsvResponse(
        dataset_id=result.dataset_id,
        dataset_name=result.dataset_name,
        connection_id=result.connection_id,
        columns_created=result.columns_created,
        file_size_bytes=bytes_written,
        stored_path=str(stored_path),
        created_at=result.created_at,
        assess_job_id=result.assess_job_id,
        classify_job_id=result.classify_job_id,
    )
