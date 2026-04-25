"""Lineage CRUD endpoints — OpenLineage-aligned.

POST/PATCH/DELETE need data_steward or admin. Reads are open to authenticated users.
Manual edges get `job_namespace='ai20k.manual'`, `job_name='manual_registration'`,
and `created_by_id` set from the JWT.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_role
from app.models.dataset import Dataset
from app.models.lineage import ColumnLineageEdge, LineageEdge
from app.models.user import User
from app.repositories import column_lineage_repo, lineage_repo
from app.schemas.lineage import (
    ColumnLineageBulkCreate,
    ColumnLineageEdgeRead,
    LineageEdge as LineageEdgeSchema,
    LineageEdgeCreate,
    LineageEdgeUpdate,
    LineageGraphNode,
    LineageGraphResponse,
)
from app.services import audit_service, lineage_service, openlineage_builder
from app.services.lineage_service import (
    ColumnLineageValidationError,
    LineageCycleError,
)

router = APIRouter(prefix="/lineage", tags=["lineage"])


def _to_schema(edge: LineageEdge) -> LineageEdgeSchema:
    return LineageEdgeSchema(
        id=edge.id,
        source_dataset_id=edge.source_dataset_id,
        source_dataset_name=edge.source_dataset.name if edge.source_dataset else None,
        source_system=edge.source_system,
        source_reference=edge.source_reference,
        target_dataset_id=edge.target_dataset_id,
        target_dataset_name=edge.target_dataset.name if edge.target_dataset else None,
        edge_type=edge.edge_type,
        confidence=edge.confidence,
        run_id=edge.run_id,
        job_namespace=edge.job_namespace,
        job_name=edge.job_name,
        created_by_id=edge.created_by_id,
        created_by_name=edge.created_by.full_name if edge.created_by else None,
        transformation_sql=edge.transformation_sql,
        facets=edge.facets or {},
        created_at=edge.created_at,
    )


@router.post("", response_model=LineageEdgeSchema, status_code=status.HTTP_201_CREATED)
def create_lineage_edge(
    body: LineageEdgeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    target = db.get(Dataset, body.target_dataset_id)
    if target is None:
        raise HTTPException(status_code=404, detail="target_dataset_id not found")
    if body.source_dataset_id is not None and db.get(Dataset, body.source_dataset_id) is None:
        raise HTTPException(status_code=404, detail="source_dataset_id not found")

    try:
        edge = lineage_service.register_lineage(
            db,
            source_system=body.source_system,
            target_dataset_id=body.target_dataset_id,
            source_dataset_id=body.source_dataset_id,
            source_reference=body.source_reference,
            edge_type=body.edge_type,
            confidence=body.confidence,
            transformation_sql=body.transformation_sql,
            job_namespace=body.job_namespace or "ai20k.manual",
            job_name=body.job_name or "manual_registration",
            created_by_id=current_user.id,
            facets=body.facets,
        )
    except LineageCycleError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    audit_service.log(
        db,
        actor_id=current_user.id,
        action="create_lineage",
        entity_type="lineage_edge",
        entity_id=edge.id,
        payload={
            "source_dataset_id": edge.source_dataset_id,
            "target_dataset_id": edge.target_dataset_id,
            "source_system": edge.source_system,
            "edge_type": edge.edge_type,
        },
    )
    db.commit()
    return _to_schema(lineage_repo.get_by_id(db, edge.id))


@router.get("/{edge_id}", response_model=LineageEdgeSchema)
def get_lineage_edge(
    edge_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    edge = lineage_repo.get_by_id(db, edge_id)
    if edge is None:
        raise HTTPException(status_code=404, detail="Lineage edge not found")
    return _to_schema(edge)


@router.patch("/{edge_id}", response_model=LineageEdgeSchema)
def update_lineage_edge(
    edge_id: int,
    body: LineageEdgeUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    edge = db.get(LineageEdge, edge_id)
    if edge is None:
        raise HTTPException(status_code=404, detail="Lineage edge not found")

    update_data = body.model_dump(exclude_unset=True)
    if "edge_type" in update_data and update_data["edge_type"] is not None:
        edge.edge_type = update_data["edge_type"].value
    if "confidence" in update_data:
        edge.confidence = update_data["confidence"]
    if "transformation_sql" in update_data:
        edge.transformation_sql = update_data["transformation_sql"]
    if "facets" in update_data and update_data["facets"] is not None:
        edge.facets = update_data["facets"]

    db.flush()
    audit_service.log(
        db,
        actor_id=current_user.id,
        action="update_lineage",
        entity_type="lineage_edge",
        entity_id=edge.id,
        payload=update_data,
    )
    db.commit()
    return _to_schema(lineage_repo.get_by_id(db, edge.id))


@router.delete("/{edge_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lineage_edge(
    edge_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    edge = db.get(LineageEdge, edge_id)
    if edge is None:
        raise HTTPException(status_code=404, detail="Lineage edge not found")

    audit_service.log(
        db,
        actor_id=current_user.id,
        action="delete_lineage",
        entity_type="lineage_edge",
        entity_id=edge_id,
        payload={
            "source_dataset_id": edge.source_dataset_id,
            "target_dataset_id": edge.target_dataset_id,
            "source_system": edge.source_system,
        },
    )
    lineage_repo.delete_edge(db, edge_id)
    db.commit()


# ---------------------------------------------------------------------------
# P1 — Column-level lineage
# ---------------------------------------------------------------------------


def _column_to_schema(m: ColumnLineageEdge) -> ColumnLineageEdgeRead:
    return ColumnLineageEdgeRead(
        id=m.id,
        lineage_edge_id=m.lineage_edge_id,
        source_column_id=m.source_column_id,
        source_column_name=m.source_column.column_name if m.source_column else None,
        source_field_name=m.source_field_name,
        target_column_id=m.target_column_id,
        target_column_name=m.target_column.column_name if m.target_column else None,
        transformation_type=m.transformation_type,
        transformation_description=m.transformation_description,
        created_at=m.created_at,
    )


@router.get("/{edge_id}/columns", response_model=list[ColumnLineageEdgeRead])
def list_column_mappings(
    edge_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if db.get(LineageEdge, edge_id) is None:
        raise HTTPException(status_code=404, detail="Lineage edge not found")
    mappings = column_lineage_repo.get_by_lineage_edge(db, edge_id)
    return [_column_to_schema(m) for m in mappings]


@router.post(
    "/{edge_id}/columns",
    response_model=list[ColumnLineageEdgeRead],
    status_code=status.HTTP_201_CREATED,
)
def create_column_mappings(
    edge_id: int,
    body: ColumnLineageBulkCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin", "data_steward")),
):
    try:
        created = lineage_service.register_column_lineage(
            db,
            lineage_edge_id=edge_id,
            mappings=[m.model_dump() for m in body.mappings],
            replace_existing=body.replace_existing,
        )
    except ColumnLineageValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    audit_service.log(
        db,
        actor_id=current_user.id,
        action="create_column_lineage",
        entity_type="lineage_edge",
        entity_id=edge_id,
        payload={"count": len(created), "replace_existing": body.replace_existing},
    )
    db.commit()

    # Refresh with relationships
    refreshed = column_lineage_repo.get_by_lineage_edge(db, edge_id)
    created_ids = {c.id for c in created}
    return [_column_to_schema(m) for m in refreshed if m.id in created_ids]


# ---------------------------------------------------------------------------
# P1 — OpenLineage event
# ---------------------------------------------------------------------------


@router.get("/{edge_id}/openlineage-event")
def get_openlineage_event(
    edge_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    edge = lineage_repo.get_by_id(db, edge_id)
    if edge is None:
        raise HTTPException(status_code=404, detail="Lineage edge not found")
    return openlineage_builder.build_run_event(db, edge)


# ---------------------------------------------------------------------------
# P1 — Multi-hop traversal
# ---------------------------------------------------------------------------

MAX_TRAVERSAL_DEPTH = 10


def _build_graph_response(
    *,
    direction: str,
    root_dataset_id: int,
    edge_depth_pairs: list[tuple[LineageEdge, int]],
    max_depth: int,
) -> LineageGraphResponse:
    """Convert (edge, depth) list into a graph response with deduplicated nodes."""
    node_map: dict[str, LineageGraphNode] = {}

    # Always include the root dataset as a node (depth=0)
    # (edge_depth_pairs may be empty; we still want to return the root)
    edge_schemas: list[LineageEdgeSchema] = []
    for edge, depth in edge_depth_pairs:
        # Source side
        if edge.source_dataset_id is not None:
            src_key = f"ds:{edge.source_dataset_id}"
            if src_key not in node_map:
                node_map[src_key] = LineageGraphNode(
                    key=src_key,
                    dataset_id=edge.source_dataset_id,
                    name=edge.source_dataset.name if edge.source_dataset else f"dataset_{edge.source_dataset_id}",
                    source_system=edge.source_dataset.source_system if edge.source_dataset else None,
                    is_root=(edge.source_dataset_id == root_dataset_id),
                    depth=depth if direction == "upstream" else max(0, depth - 1),
                )
        else:
            sys_key = f"sys:{edge.source_system}"
            if sys_key not in node_map:
                node_map[sys_key] = LineageGraphNode(
                    key=sys_key,
                    dataset_id=None,
                    name=edge.source_reference or edge.source_system,
                    source_system=edge.source_system,
                    is_root=False,
                    depth=depth,
                )

        # Target side
        tgt_key = f"ds:{edge.target_dataset_id}"
        if tgt_key not in node_map:
            node_map[tgt_key] = LineageGraphNode(
                key=tgt_key,
                dataset_id=edge.target_dataset_id,
                name=edge.target_dataset.name if edge.target_dataset else f"dataset_{edge.target_dataset_id}",
                source_system=edge.target_dataset.source_system if edge.target_dataset else None,
                is_root=(edge.target_dataset_id == root_dataset_id),
                depth=depth - 1 if direction == "upstream" else depth,
            )

        edge_schemas.append(
            LineageEdgeSchema(
                id=edge.id,
                source_dataset_id=edge.source_dataset_id,
                source_dataset_name=edge.source_dataset.name if edge.source_dataset else None,
                source_system=edge.source_system,
                source_reference=edge.source_reference,
                target_dataset_id=edge.target_dataset_id,
                target_dataset_name=edge.target_dataset.name if edge.target_dataset else None,
                edge_type=edge.edge_type,
                confidence=edge.confidence,
                run_id=edge.run_id,
                job_namespace=edge.job_namespace,
                job_name=edge.job_name,
                created_by_id=edge.created_by_id,
                created_by_name=edge.created_by.full_name if edge.created_by else None,
                transformation_sql=edge.transformation_sql,
                facets=edge.facets or {},
                created_at=edge.created_at,
            )
        )

    # Ensure root node is present
    root_key = f"ds:{root_dataset_id}"
    if root_key not in node_map:
        # No edges found — still return root node with depth=0
        # We need to fetch the dataset name for display
        pass  # caller will inject below

    return LineageGraphResponse(
        root_dataset_id=root_dataset_id,
        direction=direction,
        max_depth=max_depth,
        nodes=list(node_map.values()),
        edges=edge_schemas,
    )


# Multi-hop traversal endpoints live under `/datasets/{id}/lineage/...` —
# see `app.api.routes.datasets` for those routes; they call into
# `lineage_service.get_upstream` / `get_downstream` and `build_graph_response`.


def build_graph_response(
    *,
    direction: str,
    root_dataset_id: int,
    edge_depth_pairs: list[tuple[LineageEdge, int]],
    max_depth: int,
    db: Session | None = None,
) -> LineageGraphResponse:
    """Public entrypoint for routes that build a multi-hop graph response."""
    response = _build_graph_response(
        direction=direction,
        root_dataset_id=root_dataset_id,
        edge_depth_pairs=edge_depth_pairs,
        max_depth=max_depth,
    )
    if db is not None:
        _inject_root_node_if_missing(db, response, root_dataset_id)
    return response


def _inject_root_node_if_missing(
    db: Session, response: LineageGraphResponse, dataset_id: int
) -> None:
    root_key = f"ds:{dataset_id}"
    if any(n.key == root_key for n in response.nodes):
        return
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        return
    response.nodes.insert(
        0,
        LineageGraphNode(
            key=root_key,
            dataset_id=ds.id,
            name=ds.name,
            source_system=ds.source_system,
            is_root=True,
            depth=0,
        ),
    )
