"""Dataset lifecycle operations beyond simple CRUD.

Initial scope: delete_dataset — remove a dataset and every FK-child cleanly.

The Dataset table has both PG-level CASCADE FKs (dataset_columns, tags,
source_connection, dpia, readiness_v2, snapshots) and unconstrained FKs
(lineage edges, legacy readiness, sensitivity classifications, audit job
rows, policy violations) that must be deleted manually first.

We also unlink the underlying CSV file when the dataset is backed by the
csv connector — best-effort, log on failure (don't block the catalog
delete just because a file vanished).
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import TypedDict

from sqlalchemy.orm import Session

from app.models.dataset import Dataset, DatasetColumn
from app.models.dataset_source import DatasetSourceConnection
from app.models.governance import PolicyViolation
from app.models.lineage import ColumnLineageEdge, LineageEdge
from app.models.operations import AIJobRun
from app.models.readiness import ReadinessAssessment
from app.models.sensitivity import SensitivityClassification
from app.services import audit_service

log = logging.getLogger(__name__)


class DeleteImpact(TypedDict):
    """Counts returned to the caller — useful for audit and FE confirmation UI."""
    columns: int
    source_connection_removed: bool
    lineage_edges: int
    column_lineage_edges: int
    readiness_assessments: int
    sensitivity_classifications: int
    policy_violations: int
    ai_job_runs: int
    csv_file_unlinked: bool


def delete_dataset(
    db: Session,
    *,
    dataset_id: int,
    actor_id: int,
    reason: str | None = None,
) -> DeleteImpact | None:
    """Delete a dataset and every dependent row.

    Returns DeleteImpact on success with counts of removed rows, or None if
    the dataset doesn't exist.

    Order matters because not all FKs cascade at the PG level — we delete
    unconstrained children first, then issue `db.delete(dataset)` which
    triggers PG CASCADE for the rest.
    """
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        return None

    # Snapshot the connection BEFORE we touch anything — we need its
    # connector_type + dsn to decide CSV cleanup later, and the row will be
    # CASCADE-deleted along with the dataset.
    src = (
        db.query(DatasetSourceConnection)
        .filter_by(dataset_id=dataset_id)
        .one_or_none()
    )
    csv_path: Path | None = None
    if src and src.connector_type == "csv":
        # Lazy import to avoid pulling the connector module on every dataset op
        try:
            from app.services.connection_service import resolve_connection_dsn
            from app.services.readiness.connectors.csv_file import _parse_csv_dsn

            plain = resolve_connection_dsn(src)
            csv_path = _parse_csv_dsn(plain)
        except Exception as exc:  # noqa: BLE001 — CSV unlink is best-effort
            log.warning(
                "Could not resolve CSV path for dataset %d: %s",
                dataset_id, exc,
            )

    # Get column ids upfront — we need them for ColumnLineageEdge cleanup
    # AFTER which the dataset_columns will themselves be cascade-deleted.
    column_ids = [
        c.id
        for c in db.query(DatasetColumn.id)
        .filter(DatasetColumn.dataset_id == dataset_id)
        .all()
    ]

    impact: DeleteImpact = {
        "columns": len(column_ids),
        "source_connection_removed": src is not None,
        "lineage_edges": 0,
        "column_lineage_edges": 0,
        "readiness_assessments": 0,
        "sensitivity_classifications": 0,
        "policy_violations": 0,
        "ai_job_runs": 0,
        "csv_file_unlinked": False,
    }

    # --- 1. ColumnLineageEdge — FK to dataset_columns(id) without cascade.
    #     Must remove before dataset_columns get cascade-deleted by db.delete.
    if column_ids:
        impact["column_lineage_edges"] = (
            db.query(ColumnLineageEdge)
            .filter(
                (ColumnLineageEdge.source_column_id.in_(column_ids))
                | (ColumnLineageEdge.target_column_id.in_(column_ids))
            )
            .delete(synchronize_session=False)
        )

    # --- 2. LineageEdge — FK to datasets(id), no cascade.
    impact["lineage_edges"] = (
        db.query(LineageEdge)
        .filter(
            (LineageEdge.source_dataset_id == dataset_id)
            | (LineageEdge.target_dataset_id == dataset_id)
        )
        .delete(synchronize_session=False)
    )

    # --- 3. Legacy v1 readiness — no cascade on dataset_id (v2 has one).
    #     Dimension scores cascade via assessment FK.
    impact["readiness_assessments"] = (
        db.query(ReadinessAssessment)
        .filter(ReadinessAssessment.dataset_id == dataset_id)
        .delete(synchronize_session=False)
    )

    # --- 4. Sensitivity classifications — no cascade.
    impact["sensitivity_classifications"] = (
        db.query(SensitivityClassification)
        .filter(SensitivityClassification.dataset_id == dataset_id)
        .delete(synchronize_session=False)
    )

    # --- 5. Policy violations — no cascade.
    impact["policy_violations"] = (
        db.query(PolicyViolation)
        .filter(PolicyViolation.dataset_id == dataset_id)
        .delete(synchronize_session=False)
    )

    # --- 6. Background job rows — no cascade. Worker that's mid-flight will
    #     find a missing job_id and return {status: 'missing_job'} (handled).
    impact["ai_job_runs"] = (
        db.query(AIJobRun)
        .filter(AIJobRun.dataset_id == dataset_id)
        .delete(synchronize_session=False)
    )

    # --- 7. Audit log BEFORE the delete so the actor link still resolves.
    audit_service.log(
        db,
        actor_id=actor_id,
        action="delete_dataset",
        entity_type="dataset",
        entity_id=dataset_id,
        payload={
            "name": dataset.name,
            "source_system": dataset.source_system,
            "reason": reason,
            "impact": dict(impact),
        },
    )

    # --- 8. Drop the dataset itself. PG CASCADE handles:
    #         dataset_columns, dataset_tags, dataset_source_connections,
    #         dpia_assessments, readiness_assessments_v2 (+ its measure
    #         results via cascade), profiling_snapshots.
    db.delete(dataset)
    db.commit()

    # --- 9. CSV file unlink — only after DB commit succeeds. If we unlink
    #     first and the commit fails (rollback), we'd lose the file with
    #     the catalog row still pointing at it.
    if csv_path is not None and csv_path.exists():
        try:
            csv_path.unlink()
            impact["csv_file_unlinked"] = True
            log.info("Unlinked CSV %s for deleted dataset %d", csv_path, dataset_id)
        except OSError as exc:
            log.warning(
                "Failed to unlink CSV %s for deleted dataset %d: %s",
                csv_path, dataset_id, exc,
            )

    return impact
