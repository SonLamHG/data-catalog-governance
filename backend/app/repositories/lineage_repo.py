from sqlalchemy.orm import Session, joinedload

from app.models.lineage import LineageEdge


def create_edge(
    db: Session,
    *,
    source_dataset_id: int | None,
    source_system: str,
    source_reference: str | None = None,
    target_dataset_id: int,
    edge_type: str = "derived",
    confidence: float | None = None,
) -> LineageEdge:
    edge = LineageEdge(
        source_dataset_id=source_dataset_id,
        source_system=source_system,
        source_reference=source_reference,
        target_dataset_id=target_dataset_id,
        edge_type=edge_type,
        confidence=confidence,
    )
    db.add(edge)
    db.flush()
    return edge


def get_incoming(db: Session, dataset_id: int) -> list[LineageEdge]:
    return (
        db.query(LineageEdge)
        .options(joinedload(LineageEdge.source_dataset))
        .filter(LineageEdge.target_dataset_id == dataset_id)
        .order_by(LineageEdge.created_at.desc())
        .all()
    )


def get_outgoing(db: Session, dataset_id: int) -> list[LineageEdge]:
    return (
        db.query(LineageEdge)
        .options(joinedload(LineageEdge.target_dataset))
        .filter(LineageEdge.source_dataset_id == dataset_id)
        .order_by(LineageEdge.created_at.desc())
        .all()
    )


def get_by_dataset(db: Session, dataset_id: int) -> tuple[list[LineageEdge], list[LineageEdge]]:
    incoming = get_incoming(db, dataset_id)
    outgoing = get_outgoing(db, dataset_id)
    return incoming, outgoing


def edge_exists(
    db: Session,
    *,
    source_system: str,
    target_dataset_id: int,
    source_dataset_id: int | None = None,
) -> bool:
    query = db.query(LineageEdge).filter(
        LineageEdge.target_dataset_id == target_dataset_id,
        LineageEdge.source_system == source_system,
    )
    if source_dataset_id is not None:
        query = query.filter(LineageEdge.source_dataset_id == source_dataset_id)
    else:
        query = query.filter(LineageEdge.source_dataset_id.is_(None))
    return query.first() is not None
