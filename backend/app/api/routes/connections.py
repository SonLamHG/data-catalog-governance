"""Connection endpoints — Phase 1 of Connector roadmap.

  POST /connections/test          — try DSN, return schema preview, no persist
  POST /datasets/from-connection  — create or upsert dataset by introspecting source
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_role
from app.models.user import User
from app.schemas.connection import (
    ConnectionTestRequest,
    ConnectionTestResponse,
    RegisterFromConnectionRequest,
    RegisterFromConnectionResponse,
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
