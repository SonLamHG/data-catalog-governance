from collections import deque
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session, joinedload

from app.models.lineage import LineageEdge


def create_edge(
    db: Session,
    *,
    source_dataset_id: int | None,
    source_system: str,
    target_dataset_id: int,
    source_reference: str | None = None,
    edge_type: str = "derived",
    confidence: float | None = None,
    run_id: UUID | None = None,
    job_namespace: str | None = None,
    job_name: str | None = None,
    created_by_id: int | None = None,
    transformation_sql: str | None = None,
    facets: dict | None = None,
) -> LineageEdge:
    edge = LineageEdge(
        source_dataset_id=source_dataset_id,
        source_system=source_system,
        source_reference=source_reference,
        target_dataset_id=target_dataset_id,
        edge_type=edge_type,
        confidence=confidence,
        run_id=run_id,
        job_namespace=job_namespace,
        job_name=job_name,
        created_by_id=created_by_id,
        transformation_sql=transformation_sql,
        facets=facets if facets is not None else {},
    )
    db.add(edge)
    db.flush()
    return edge


def get_by_id(db: Session, edge_id: int) -> LineageEdge | None:
    return (
        db.query(LineageEdge)
        .options(
            joinedload(LineageEdge.source_dataset),
            joinedload(LineageEdge.target_dataset),
            joinedload(LineageEdge.created_by),
        )
        .filter(LineageEdge.id == edge_id)
        .first()
    )


def get_incoming(db: Session, dataset_id: int) -> list[LineageEdge]:
    return (
        db.query(LineageEdge)
        .options(
            joinedload(LineageEdge.source_dataset),
            joinedload(LineageEdge.created_by),
        )
        .filter(LineageEdge.target_dataset_id == dataset_id)
        .order_by(LineageEdge.created_at.desc())
        .all()
    )


def get_outgoing(db: Session, dataset_id: int) -> list[LineageEdge]:
    return (
        db.query(LineageEdge)
        .options(
            joinedload(LineageEdge.target_dataset),
            joinedload(LineageEdge.created_by),
        )
        .filter(LineageEdge.source_dataset_id == dataset_id)
        .order_by(LineageEdge.created_at.desc())
        .all()
    )


def get_by_dataset(db: Session, dataset_id: int) -> tuple[list[LineageEdge], list[LineageEdge]]:
    return get_incoming(db, dataset_id), get_outgoing(db, dataset_id)


def edge_exists(
    db: Session,
    *,
    source_system: str,
    target_dataset_id: int,
    source_dataset_id: int | None = None,
    job_namespace: str | None = None,
    job_name: str | None = None,
) -> bool:
    """Dedup key: (source_dataset, target_dataset, source_system, job_namespace, job_name).

    Job context is part of the key so that the same dataset pair can have multiple
    edges from different jobs (e.g. one from import, one from manual registration).
    """
    query = db.query(LineageEdge).filter(
        LineageEdge.target_dataset_id == target_dataset_id,
        LineageEdge.source_system == source_system,
    )
    if source_dataset_id is not None:
        query = query.filter(LineageEdge.source_dataset_id == source_dataset_id)
    else:
        query = query.filter(LineageEdge.source_dataset_id.is_(None))
    if job_namespace is not None:
        query = query.filter(LineageEdge.job_namespace == job_namespace)
    if job_name is not None:
        query = query.filter(LineageEdge.job_name == job_name)
    return query.first() is not None


def has_path(db: Session, *, from_id: int, to_id: int, max_depth: int = 50) -> bool:
    """BFS downstream from `from_id` — returns True if reachable to `to_id`.

    Used for cycle detection: before inserting edge X→Y, call has_path(from=Y, to=X).
    Bounded by max_depth to avoid runaway on huge graphs.
    """
    if from_id == to_id:
        return True

    visited: set[int] = set()
    queue: deque[tuple[int, int]] = deque([(from_id, 0)])

    while queue:
        node_id, depth = queue.popleft()
        if depth >= max_depth:
            continue
        if node_id in visited:
            continue
        visited.add(node_id)

        # All datasets that this node flows into (i.e. node_id is source)
        rows = (
            db.query(LineageEdge.target_dataset_id)
            .filter(LineageEdge.source_dataset_id == node_id)
            .all()
        )
        for (target,) in rows:
            if target == to_id:
                return True
            if target not in visited:
                queue.append((target, depth + 1))

    return False


def delete_edge(db: Session, edge_id: int) -> bool:
    edge = db.get(LineageEdge, edge_id)
    if edge is None:
        return False
    db.delete(edge)
    db.flush()
    return True


# ---------------------------------------------------------------------------
# Multi-hop traversal — Postgres recursive CTE.
# ---------------------------------------------------------------------------


_UPSTREAM_CTE = text(
    """
    WITH RECURSIVE walk(edge_id, source_dataset_id, target_dataset_id, depth) AS (
        SELECT le.id, le.source_dataset_id, le.target_dataset_id, 1
        FROM lineage_edges le
        WHERE le.target_dataset_id = :start_id

        UNION ALL

        SELECT le.id, le.source_dataset_id, le.target_dataset_id, w.depth + 1
        FROM lineage_edges le
        INNER JOIN walk w ON le.target_dataset_id = w.source_dataset_id
        WHERE w.source_dataset_id IS NOT NULL
          AND w.depth < :max_depth
    )
    SELECT DISTINCT edge_id, depth FROM walk
    """
)


_DOWNSTREAM_CTE = text(
    """
    WITH RECURSIVE walk(edge_id, source_dataset_id, target_dataset_id, depth) AS (
        SELECT le.id, le.source_dataset_id, le.target_dataset_id, 1
        FROM lineage_edges le
        WHERE le.source_dataset_id = :start_id

        UNION ALL

        SELECT le.id, le.source_dataset_id, le.target_dataset_id, w.depth + 1
        FROM lineage_edges le
        INNER JOIN walk w ON le.source_dataset_id = w.target_dataset_id
        WHERE w.depth < :max_depth
    )
    SELECT DISTINCT edge_id, depth FROM walk
    """
)


def _hydrate_with_depth(
    db: Session, edge_depth_pairs: list[tuple[int, int]]
) -> list[tuple[LineageEdge, int]]:
    """Given (edge_id, depth) pairs, fetch hydrated edges in one query.

    Returns the same edge multiple times if it appears at different depths,
    with the minimum depth attached (BFS-correct distance from root).
    """
    if not edge_depth_pairs:
        return []

    # If the same edge_id appears multiple times (e.g. via two paths), keep the min depth
    min_depth: dict[int, int] = {}
    for eid, d in edge_depth_pairs:
        if eid not in min_depth or d < min_depth[eid]:
            min_depth[eid] = d

    edges = (
        db.query(LineageEdge)
        .options(
            joinedload(LineageEdge.source_dataset),
            joinedload(LineageEdge.target_dataset),
            joinedload(LineageEdge.created_by),
        )
        .filter(LineageEdge.id.in_(min_depth.keys()))
        .all()
    )
    return [(e, min_depth[e.id]) for e in edges]


def get_upstream_recursive(
    db: Session, dataset_id: int, max_depth: int = 5
) -> list[tuple[LineageEdge, int]]:
    """All edges in the upstream subgraph of `dataset_id`, up to `max_depth` hops.

    Returns list of (edge, depth) where depth=1 is direct neighbor.
    """
    rows = db.execute(_UPSTREAM_CTE, {"start_id": dataset_id, "max_depth": max_depth}).all()
    return _hydrate_with_depth(db, [(r.edge_id, r.depth) for r in rows])


def get_downstream_recursive(
    db: Session, dataset_id: int, max_depth: int = 5
) -> list[tuple[LineageEdge, int]]:
    """All edges in the downstream subgraph of `dataset_id`, up to `max_depth` hops."""
    rows = db.execute(_DOWNSTREAM_CTE, {"start_id": dataset_id, "max_depth": max_depth}).all()
    return _hydrate_with_depth(db, [(r.edge_id, r.depth) for r in rows])
