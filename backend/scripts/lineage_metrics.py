"""Lineage health metrics — single-page report from the live DB.

Usage:  python -m scripts.lineage_metrics

Reports:
  1. Coverage:    % datasets with lineage, internal vs external edges, chain depth
  2. Audit/Quality: % edges with agent/sql/confidence, edge_type distribution
  3. Column-level:  total mappings, edges with col lineage, transformation types
  4. OpenLineage:   % with run_id/job_namespace/job_name (compliance signal)
  5. Job/Run:       distribution by namespace.name

These are point-in-time KPIs you can track over time to see whether lineage
quality is improving (e.g. % with agent should rise as users move from
auto-import edges to manually curated ones).
"""

from __future__ import annotations

import sys
from collections import Counter

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.dataset import Dataset
from app.models.lineage import ColumnLineageEdge, LineageEdge


def _pct(numer: int, denom: int) -> str:
    if denom == 0:
        return "n/a"
    return f"{numer / denom * 100:.1f}%"


def _section(title: str) -> None:
    print(f"\n=== {title} ===")


def main() -> int:
    db: Session = SessionLocal()
    try:
        # ------------------------------------------------------------------
        # Coverage
        # ------------------------------------------------------------------
        total_datasets = db.query(func.count(Dataset.id)).scalar() or 0
        total_edges = db.query(func.count(LineageEdge.id)).scalar() or 0
        internal_edges = (
            db.query(func.count(LineageEdge.id))
            .filter(LineageEdge.source_dataset_id.isnot(None))
            .scalar()
            or 0
        )
        external_edges = total_edges - internal_edges

        # Datasets that are a target of at least one edge
        datasets_with_incoming = (
            db.query(func.count(func.distinct(LineageEdge.target_dataset_id))).scalar() or 0
        )
        # Datasets that are source of at least one edge
        datasets_with_outgoing = (
            db.query(func.count(func.distinct(LineageEdge.source_dataset_id)))
            .filter(LineageEdge.source_dataset_id.isnot(None))
            .scalar()
            or 0
        )
        # Orphans — present in datasets but referenced by no edge
        all_referenced_ids = set(
            r[0]
            for r in db.query(LineageEdge.target_dataset_id).distinct().all()
        ) | set(
            r[0]
            for r in db.query(LineageEdge.source_dataset_id)
            .filter(LineageEdge.source_dataset_id.isnot(None))
            .distinct()
            .all()
        )
        all_dataset_ids = {row[0] for row in db.query(Dataset.id).all()}
        orphans = all_dataset_ids - all_referenced_ids

        # Max upstream chain length via recursive CTE
        max_chain = db.execute(
            text(
                """
                WITH RECURSIVE walk(id, depth) AS (
                  SELECT target_dataset_id, 1 FROM lineage_edges
                  WHERE source_dataset_id IS NOT NULL
                  UNION ALL
                  SELECT le.target_dataset_id, w.depth + 1
                  FROM lineage_edges le INNER JOIN walk w ON le.source_dataset_id = w.id
                  WHERE w.depth < 20
                )
                SELECT COALESCE(MAX(depth), 0) FROM walk
                """
            )
        ).scalar() or 0

        _section("Coverage")
        print(f"Total datasets:              {total_datasets}")
        print(
            f"Datasets w/ incoming lineage: {datasets_with_incoming} "
            f"({_pct(datasets_with_incoming, total_datasets)})"
        )
        print(f"Datasets w/ outgoing lineage: {datasets_with_outgoing}")
        print(f"Orphan datasets:              {len(orphans)}")
        print(f"Total edges:                  {total_edges}")
        print(f"  Internal (DS -> DS):          {internal_edges}")
        print(f"  External (system -> DS):      {external_edges}")
        print(f"Max upstream chain length:    {max_chain} hops")

        # ------------------------------------------------------------------
        # Audit / Quality
        # ------------------------------------------------------------------
        with_agent = (
            db.query(func.count(LineageEdge.id))
            .filter(LineageEdge.created_by_id.isnot(None))
            .scalar()
            or 0
        )
        with_sql = (
            db.query(func.count(LineageEdge.id))
            .filter(LineageEdge.transformation_sql.isnot(None))
            .scalar()
            or 0
        )
        with_conf = (
            db.query(func.count(LineageEdge.id))
            .filter(LineageEdge.confidence.isnot(None))
            .scalar()
            or 0
        )
        edge_types = Counter(
            r[0]
            for r in db.query(LineageEdge.edge_type).all()
        )

        _section("Audit / Quality")
        print(
            f"Edges w/ agent (created_by):     {with_agent} "
            f"({_pct(with_agent, total_edges)})"
        )
        print(
            f"Edges w/ transformation_sql:     {with_sql} "
            f"({_pct(with_sql, total_edges)})"
        )
        print(
            f"Edges w/ confidence score:       {with_conf} "
            f"({_pct(with_conf, total_edges)})"
        )
        print("Edge type distribution:")
        for etype, count in edge_types.most_common():
            print(f"  {etype:<15} {count:>4}  ({_pct(count, total_edges)})")

        # ------------------------------------------------------------------
        # Column-level
        # ------------------------------------------------------------------
        total_col_edges = db.query(func.count(ColumnLineageEdge.id)).scalar() or 0
        edges_with_col = (
            db.query(func.count(func.distinct(ColumnLineageEdge.lineage_edge_id))).scalar()
            or 0
        )
        col_types = Counter(
            r[0] for r in db.query(ColumnLineageEdge.transformation_type).all()
        )

        _section("Column-level lineage")
        print(f"Total column mappings:        {total_col_edges}")
        print(
            f"Edges w/ column lineage:      {edges_with_col} "
            f"({_pct(edges_with_col, total_edges)})"
        )
        if edges_with_col > 0:
            print(f"Avg mappings per such edge:   {total_col_edges / edges_with_col:.1f}")
        if col_types:
            print("Transformation type distribution:")
            for ttype, count in col_types.most_common():
                print(f"  {ttype:<15} {count:>4}")

        # ------------------------------------------------------------------
        # OpenLineage compliance signals
        # ------------------------------------------------------------------
        with_run = (
            db.query(func.count(LineageEdge.id))
            .filter(LineageEdge.run_id.isnot(None))
            .scalar()
            or 0
        )
        with_ns = (
            db.query(func.count(LineageEdge.id))
            .filter(LineageEdge.job_namespace.isnot(None))
            .scalar()
            or 0
        )
        with_jn = (
            db.query(func.count(LineageEdge.id))
            .filter(LineageEdge.job_name.isnot(None))
            .scalar()
            or 0
        )

        _section("OpenLineage compliance signals")
        print(
            f"Edges w/ run_id:              {with_run} ({_pct(with_run, total_edges)})"
        )
        print(
            f"Edges w/ job_namespace:       {with_ns} ({_pct(with_ns, total_edges)})"
        )
        print(
            f"Edges w/ job_name:            {with_jn} ({_pct(with_jn, total_edges)})"
        )

        # ------------------------------------------------------------------
        # Job/Run distribution
        # ------------------------------------------------------------------
        jobs = Counter(
            (r[0] or "—", r[1] or "—")
            for r in db.query(LineageEdge.job_namespace, LineageEdge.job_name).all()
        )
        _section("Job / Run distribution")
        for (ns, name), count in jobs.most_common():
            print(f"  {ns}.{name:<25} {count:>4}")

        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
