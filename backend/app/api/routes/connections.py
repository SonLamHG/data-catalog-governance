"""Connection endpoints — Phase 1 + 2 of Connector roadmap.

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
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_role
from app.models.user import User
from app.repositories import connection_repo
from app.schemas.connection import (
    ConnectionHealthResponse,
    ConnectionRead,
    ConnectionTestRequest,
    ConnectionTestResponse,
    ConnectionUpdateRequest,
    RegisterFromConnectionRequest,
    RegisterFromConnectionResponse,
    ResyncSchemaResponse,
)
from app.services import connection_service
from app.services.readiness.connectors import ConnectorError

router = APIRouter(prefix="/connections", tags=["connections"])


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
