"""DB queries for dataset_source_connections.

Phase 2 of the Connector roadmap. Service layer (`connection_service`) calls
into here for read/write; routes never touch SQLAlchemy directly.
"""
from __future__ import annotations

from sqlalchemy.orm import Session, joinedload

from app.models.dataset import Dataset
from app.models.dataset_source import DatasetSourceConnection


def list_connections(
    db: Session,
    *,
    active_only: bool = False,
    connector_type: str | None = None,
    health_status: str | None = None,
    dataset_id: int | None = None,
) -> list[DatasetSourceConnection]:
    """Return all connections, eager-loading the dataset for display name."""
    q = db.query(DatasetSourceConnection).options(
        joinedload(DatasetSourceConnection.dataset)
    )
    if active_only:
        q = q.filter(DatasetSourceConnection.active.is_(True))
    if connector_type:
        q = q.filter(DatasetSourceConnection.connector_type == connector_type)
    if health_status:
        q = q.filter(DatasetSourceConnection.last_health_status == health_status)
    if dataset_id is not None:
        q = q.filter(DatasetSourceConnection.dataset_id == dataset_id)
    return q.order_by(DatasetSourceConnection.id.desc()).all()


def get_connection(db: Session, connection_id: int) -> DatasetSourceConnection | None:
    return (
        db.query(DatasetSourceConnection)
        .options(joinedload(DatasetSourceConnection.dataset))
        .filter(DatasetSourceConnection.id == connection_id)
        .one_or_none()
    )


def get_by_dataset(db: Session, dataset_id: int) -> DatasetSourceConnection | None:
    """Each dataset has at most one connection (UNIQUE on dataset_id)."""
    return (
        db.query(DatasetSourceConnection)
        .filter(DatasetSourceConnection.dataset_id == dataset_id)
        .one_or_none()
    )


def dataset_exists(db: Session, dataset_id: int) -> bool:
    return db.query(Dataset.id).filter(Dataset.id == dataset_id).first() is not None
