"""Column-level lineage repository.

Pure SQLAlchemy queries — business validation lives in the service layer.
"""

from sqlalchemy.orm import Session, joinedload

from app.models.lineage import ColumnLineageEdge


def create_column_edge(
    db: Session,
    *,
    lineage_edge_id: int,
    target_column_id: int,
    source_column_id: int | None = None,
    source_field_name: str | None = None,
    transformation_type: str = "identity",
    transformation_description: str | None = None,
) -> ColumnLineageEdge:
    edge = ColumnLineageEdge(
        lineage_edge_id=lineage_edge_id,
        target_column_id=target_column_id,
        source_column_id=source_column_id,
        source_field_name=source_field_name,
        transformation_type=transformation_type,
        transformation_description=transformation_description,
    )
    db.add(edge)
    db.flush()
    return edge


def get_by_lineage_edge(db: Session, lineage_edge_id: int) -> list[ColumnLineageEdge]:
    return (
        db.query(ColumnLineageEdge)
        .options(
            joinedload(ColumnLineageEdge.source_column),
            joinedload(ColumnLineageEdge.target_column),
        )
        .filter(ColumnLineageEdge.lineage_edge_id == lineage_edge_id)
        .order_by(ColumnLineageEdge.id)
        .all()
    )


def delete_by_lineage_edge(db: Session, lineage_edge_id: int) -> int:
    """Delete all column mappings for a given dataset-level edge. Returns count."""
    n = (
        db.query(ColumnLineageEdge)
        .filter(ColumnLineageEdge.lineage_edge_id == lineage_edge_id)
        .delete(synchronize_session=False)
    )
    db.flush()
    return n
