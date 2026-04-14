"""Lineage service — source-to-destination lineage management."""

from sqlalchemy.orm import Session

from app.models.lineage import LineageEdge
from app.repositories import lineage_repo


def register_lineage(
    db: Session,
    *,
    source_system: str,
    source_reference: str | None = None,
    source_dataset_id: int | None = None,
    target_dataset_id: int,
    edge_type: str = "derived",
    confidence: float | None = None,
) -> LineageEdge:
    """Register a lineage edge. Skip if identical edge already exists."""
    if lineage_repo.edge_exists(
        db,
        source_system=source_system,
        target_dataset_id=target_dataset_id,
        source_dataset_id=source_dataset_id,
    ):
        return (
            db.query(LineageEdge)
            .filter(
                LineageEdge.target_dataset_id == target_dataset_id,
                LineageEdge.source_system == source_system,
            )
            .first()
        )

    return lineage_repo.create_edge(
        db,
        source_dataset_id=source_dataset_id,
        source_system=source_system,
        source_reference=source_reference,
        target_dataset_id=target_dataset_id,
        edge_type=edge_type,
        confidence=confidence,
    )


def get_lineage_for_dataset(
    db: Session, dataset_id: int
) -> tuple[list[LineageEdge], list[LineageEdge]]:
    """Return (incoming_edges, outgoing_edges) for a dataset."""
    return lineage_repo.get_by_dataset(db, dataset_id)


def register_import_lineage(db: Session, *, source_system: str, target_dataset_id: int) -> LineageEdge:
    """Auto-register lineage when importing: external system → dataset."""
    return register_lineage(
        db,
        source_system=source_system,
        source_dataset_id=None,
        source_reference=None,
        target_dataset_id=target_dataset_id,
        edge_type="derived",
    )
