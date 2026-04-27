"""Lineage service — OpenLineage-aligned source-to-destination lineage management."""

from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.models.dataset import DatasetColumn
from app.models.lineage import ColumnLineageEdge, LineageEdge
from app.repositories import column_lineage_repo, lineage_repo
from app.schemas.enums import ColumnTransformationType, LineageEdgeType


class LineageCycleError(ValueError):
    """Raised when a proposed edge would create a cycle in the dataset graph."""


class ColumnLineageValidationError(ValueError):
    """Raised when a column mapping references columns not belonging to the edge endpoints."""


def register_lineage(
    db: Session,
    *,
    source_system: str,
    target_dataset_id: int,
    source_dataset_id: int | None = None,
    source_reference: str | None = None,
    edge_type: LineageEdgeType | str = LineageEdgeType.derived,
    confidence: float | None = None,
    run_id: UUID | None = None,
    job_namespace: str | None = None,
    job_name: str | None = None,
    created_by_id: int | None = None,
    transformation_sql: str | None = None,
    facets: dict | None = None,
) -> LineageEdge:
    """Register a lineage edge with OpenLineage context.

    - Skip if an identical edge (per dedup key) already exists.
    - Reject if it would create a cycle in the internal dataset graph.
    - Auto-generate `run_id` if not provided.
    """
    if source_dataset_id is not None and source_dataset_id == target_dataset_id:
        raise LineageCycleError("source_dataset_id and target_dataset_id must differ")

    if source_dataset_id is not None:
        # Cycle check: if there's already a path target → source, then adding source→target closes a cycle.
        if lineage_repo.has_path(db, from_id=target_dataset_id, to_id=source_dataset_id):
            raise LineageCycleError(
                f"Edge {source_dataset_id}->{target_dataset_id} would create a cycle"
            )

    edge_type_value = edge_type.value if isinstance(edge_type, LineageEdgeType) else edge_type

    if lineage_repo.edge_exists(
        db,
        source_system=source_system,
        target_dataset_id=target_dataset_id,
        source_dataset_id=source_dataset_id,
        job_namespace=job_namespace,
        job_name=job_name,
    ):
        return (
            db.query(LineageEdge)
            .filter(
                LineageEdge.target_dataset_id == target_dataset_id,
                LineageEdge.source_system == source_system,
                LineageEdge.source_dataset_id.is_(source_dataset_id) if source_dataset_id is None
                else LineageEdge.source_dataset_id == source_dataset_id,
            )
            .first()
        )

    return lineage_repo.create_edge(
        db,
        source_dataset_id=source_dataset_id,
        source_system=source_system,
        source_reference=source_reference,
        target_dataset_id=target_dataset_id,
        edge_type=edge_type_value,
        confidence=confidence,
        run_id=run_id or uuid4(),
        job_namespace=job_namespace,
        job_name=job_name,
        created_by_id=created_by_id,
        transformation_sql=transformation_sql,
        facets=facets,
    )


def get_lineage_for_dataset(
    db: Session, dataset_id: int
) -> tuple[list[LineageEdge], list[LineageEdge]]:
    """Return (incoming_edges, outgoing_edges) for a dataset."""
    return lineage_repo.get_by_dataset(db, dataset_id)


def register_import_lineage(
    db: Session,
    *,
    source_system: str,
    target_dataset_id: int,
    import_job_id: int | None = None,
) -> LineageEdge:
    """Auto-register lineage when importing: external system → dataset.

    Sets OpenLineage Job/Run context so the edge can be emitted as a valid
    OpenLineage event later. Cross-references the originating ImportJob via
    `facets.run.parent_job_id` so we can reconstruct full run history.
    """
    facets: dict | None = None
    if import_job_id is not None:
        facets = {"run": {"parent_job_id": import_job_id, "parent_job_type": "import_job"}}

    return register_lineage(
        db,
        source_system=source_system,
        source_dataset_id=None,
        source_reference=None,
        target_dataset_id=target_dataset_id,
        edge_type=LineageEdgeType.derived,
        job_namespace="ai20k.import",
        job_name="csv_import",
        facets=facets,
    )


# ---------------------------------------------------------------------------
# Column-level lineage
# ---------------------------------------------------------------------------


def register_column_lineage(
    db: Session,
    *,
    lineage_edge_id: int,
    mappings: list[dict],
    replace_existing: bool = False,
) -> list[ColumnLineageEdge]:
    """Bulk-register column-level lineage mappings under a parent dataset edge.

    Each mapping dict must contain:
      - target_column_id (int) — must belong to the parent edge's target dataset
      - exactly one of source_column_id (int) or source_field_name (str)
      - transformation_type (ColumnTransformationType | str), default 'identity'
      - transformation_description (str | None)
    """
    edge = db.get(LineageEdge, lineage_edge_id)
    if edge is None:
        raise ValueError(f"Lineage edge {lineage_edge_id} not found")

    target_col_ids = [m["target_column_id"] for m in mappings]
    source_col_ids = [m["source_column_id"] for m in mappings if m.get("source_column_id") is not None]

    # Verify target columns belong to the parent edge's target dataset
    target_cols = (
        db.query(DatasetColumn).filter(DatasetColumn.id.in_(target_col_ids)).all()
    )
    by_id = {c.id: c for c in target_cols}
    for cid in target_col_ids:
        col = by_id.get(cid)
        if col is None:
            raise ColumnLineageValidationError(f"target_column_id={cid} not found")
        if col.dataset_id != edge.target_dataset_id:
            raise ColumnLineageValidationError(
                f"target_column_id={cid} does not belong to dataset {edge.target_dataset_id}"
            )

    # Verify source columns (if internal source on the parent edge) belong to source dataset
    if source_col_ids:
        if edge.source_dataset_id is None:
            raise ColumnLineageValidationError(
                "Parent edge has no source_dataset; use source_field_name for external sources"
            )
        source_cols = (
            db.query(DatasetColumn).filter(DatasetColumn.id.in_(source_col_ids)).all()
        )
        by_id = {c.id: c for c in source_cols}
        for cid in source_col_ids:
            col = by_id.get(cid)
            if col is None:
                raise ColumnLineageValidationError(f"source_column_id={cid} not found")
            if col.dataset_id != edge.source_dataset_id:
                raise ColumnLineageValidationError(
                    f"source_column_id={cid} does not belong to dataset {edge.source_dataset_id}"
                )

    if replace_existing:
        column_lineage_repo.delete_by_lineage_edge(db, lineage_edge_id)

    created: list[ColumnLineageEdge] = []
    for m in mappings:
        ttype = m.get("transformation_type", ColumnTransformationType.identity)
        ttype_value = ttype.value if isinstance(ttype, ColumnTransformationType) else ttype
        created.append(
            column_lineage_repo.create_column_edge(
                db,
                lineage_edge_id=lineage_edge_id,
                target_column_id=m["target_column_id"],
                source_column_id=m.get("source_column_id"),
                source_field_name=m.get("source_field_name"),
                transformation_type=ttype_value,
                transformation_description=m.get("transformation_description"),
            )
        )
    return created


# ---------------------------------------------------------------------------
# Multi-hop traversal
# ---------------------------------------------------------------------------


def get_upstream(
    db: Session, dataset_id: int, max_depth: int = 5
) -> list[tuple[LineageEdge, int]]:
    return lineage_repo.get_upstream_recursive(db, dataset_id, max_depth=max_depth)


def get_downstream(
    db: Session, dataset_id: int, max_depth: int = 5
) -> list[tuple[LineageEdge, int]]:
    return lineage_repo.get_downstream_recursive(db, dataset_id, max_depth=max_depth)
