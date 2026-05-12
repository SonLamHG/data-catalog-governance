"""Orchestrator: run all measures for (dataset, profile), aggregate, persist.

Phase 1: synchronous in-request compute. Phase 4 will move heavy scans to
Celery; for now sample-based profiling on metadata + small-table queries
fits well under the 30s API budget.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session, joinedload

from app.models.dataset import Dataset
from app.models.dataset_source import DatasetSourceConnection
from app.models.readiness_v2 import (
    ReadinessAssessmentV2,
    ReadinessMeasure,
    ReadinessMeasureResult,
    ReadinessProfile,
)
from app.models.snapshot import ProfilingSnapshot
from app.services.readiness import baseline_manager
from app.services.readiness.aggregator import PerMeasureRow, aggregate
from app.services.readiness.connectors.base import ConnectorError
from app.services.readiness.drift import build_column_stats, is_numeric_type
from app.services.readiness.measure_registry import MeasureResult
from app.services.readiness.measures import COMPUTE_FNS
from app.services.readiness.measures.common import MeasureContext

log = logging.getLogger(__name__)


# Maps V2 tier (0-5) to V1 readiness level enum used by the dataset list view.
# The list endpoint reads `dataset.readiness_level` directly; this keeps the
# UI in sync with the V2 assessment without requiring a schema migration.
_TIER_TO_LEVEL = {
    0: "not_assessed",
    1: "findable",
    2: "understandable",
    3: "accessible",
    4: "trustworthy",
    5: "safe",
}


def assess(
    db: Session,
    dataset_id: int,
    profile_code: str | None = None,
    *,
    computed_by: str = "system",
) -> ReadinessAssessmentV2:
    """Run a v2 readiness assessment.

    Steps:
      1. Load dataset (with columns, tags) + active source connection.
      2. Load profile (default if not specified).
      3. Build connector if source exists.
      4. For each active measure: invoke its compute fn (or fallback if no impl).
      5. Aggregate via aggregator.
      6. Persist assessment + per-measure results.

    Returns the persisted ReadinessAssessmentV2 (eagerly-loaded).
    """
    dataset = (
        db.query(Dataset)
        .options(joinedload(Dataset.columns), joinedload(Dataset.tags))
        .filter_by(id=dataset_id)
        .one_or_none()
    )
    if dataset is None:
        raise ValueError(f"Dataset {dataset_id} not found")

    profile = _resolve_profile(db, profile_code)
    source = (
        db.query(DatasetSourceConnection)
        .filter_by(dataset_id=dataset_id, active=True)
        .one_or_none()
    )

    connector = None
    if source is not None:
        try:
            # Lazy imports avoid pulling the connector layer at module import.
            from app.services.connection_service import resolve_connection_dsn
            from app.services.readiness.connectors import get_connector
            from app.services.readiness.connectors import csv_file  # noqa: F401 — register
            from app.services.readiness.connectors import postgres  # noqa: F401 — register

            connector = get_connector(source.connector_type, resolve_connection_dsn(source))
        except ConnectorError as exc:
            log.warning("Connector unavailable for dataset %d: %s", dataset_id, exc)
            connector = None
        except Exception as exc:  # noqa: BLE001 — DSN resolution can fail too
            log.warning("DSN resolution failed for dataset %d: %s", dataset_id, exc)
            connector = None

    ctx = MeasureContext(dataset=dataset, source=source, connector=connector)

    # ---- Run all measures -----------------------------------------------
    measures = (
        db.query(ReadinessMeasure)
        .filter_by(active=True)
        .order_by(ReadinessMeasure.pillar, ReadinessMeasure.code)
        .all()
    )

    rows: list[PerMeasureRow] = []
    raw_results: list[tuple[ReadinessMeasure, MeasureResult]] = []
    for measure in measures:
        compute_fn = COMPUTE_FNS.get(measure.code)
        if compute_fn is None:
            # Phase 1: not all 15 essential measures have compute yet
            # (Pillars C/D/E land in Phases 2-4). Insert tier=0 placeholder.
            result = MeasureResult(
                tier=0,
                score=0.0,
                raw_value={"reason": f"compute fn not implemented in Phase 1 for {measure.code}"},
                method_used=measure.method,
            )
        else:
            try:
                result = compute_fn(ctx)
            except Exception as exc:  # noqa: BLE001 — guard the orchestrator
                log.exception("Measure %s failed for dataset %d", measure.code, dataset_id)
                result = MeasureResult(
                    tier=0,
                    score=0.0,
                    raw_value={"reason": f"compute error: {type(exc).__name__}: {exc}"},
                    method_used="computed",
                )

        rows.append(PerMeasureRow(measure=measure, result=result))
        raw_results.append((measure, result))

    # ---- Aggregate -------------------------------------------------------
    agg = aggregate(rows, profile, dataset)

    # ---- Persist ---------------------------------------------------------
    # `reviewing` is the initial state: an assessment that just computed
    # immediately opens the review gate (Steward/DQO sees Approve/Reject).
    # `computed` remains in the lifecycle enum as a recovery state for
    # interrupted assess runs but is not used as the default entry point.
    assessment = ReadinessAssessmentV2(
        dataset_id=dataset_id,
        profile_id=profile.id,
        tier=agg.tier,
        score=round(agg.score, 2),
        veto_failed=agg.veto_failed or None,
        pillar_scores={k: v.as_dict() for k, v in agg.pillar_scores.items()},
        state="reviewing",
        computed_at=datetime.now(timezone.utc),
        computed_by=computed_by,
    )
    db.add(assessment)
    db.flush()  # need assessment.id for FK on results

    for measure, result in raw_results:
        db.add(
            ReadinessMeasureResult(
                assessment_id=assessment.id,
                measure_id=measure.id,
                tier=result.tier,
                score=round(result.score, 2),
                raw_value=result.raw_value or None,
                evidence=result.evidence,
                method_used=result.method_used,
            )
        )

    # Backfill denormalized readiness fields read by the dataset list view.
    dataset.readiness_score = round(agg.score, 2)
    dataset.readiness_level = _TIER_TO_LEVEL.get(agg.tier, "not_assessed")
    db.flush()

    # ---- Snapshot capture (Phase 4) -------------------------------------
    # If we have a connector, take a sample and record per-column stats. This
    # feeds drift detection. No raw data is persisted — only summary stats.
    if connector is not None and source is not None:
        try:
            _capture_snapshot(db, dataset, source, connector, assessment.id)
            baseline_manager.maybe_auto_baseline(db, dataset_id)
        except Exception:  # noqa: BLE001
            log.exception("Snapshot capture failed for dataset %d", dataset_id)

    if connector is not None:
        try:
            connector.close()
        except Exception:  # noqa: BLE001 — close is best-effort
            log.exception("Connector close failed")

    return assessment


def _capture_snapshot(
    db: Session,
    dataset: Dataset,
    source: DatasetSourceConnection,
    connector,
    assessment_id: int,
) -> ProfilingSnapshot:
    """Sample once and store per-column distribution stats."""
    sample_size_cap = source.sample_size_cap or 100_000
    sample = connector.sample(source.source_table, sample_size_cap)

    columns = list(dataset.columns or [])
    col_stats: dict[str, dict] = {}
    for col in columns:
        values = [
            row[col.column_name]
            for row in sample.rows
            if col.column_name in row and row[col.column_name] is not None
        ]
        null_count = sample.sample_size - len(values)
        null_ratio = null_count / sample.sample_size if sample.sample_size else 0.0
        col_stats[col.column_name] = build_column_stats(
            col.column_name,
            col.data_type,
            values,
            null_ratio=null_ratio,
        )

    snapshot = ProfilingSnapshot(
        dataset_id=dataset.id,
        assessment_id=assessment_id,
        total_rows=sample.total_rows,
        sample_size=sample.sample_size,
        column_stats=col_stats,
        is_baseline=False,  # baseline_manager decides later
    )
    db.add(snapshot)
    db.flush()
    return snapshot


def _resolve_profile(db: Session, code: str | None) -> ReadinessProfile:
    if code is None:
        prof = db.query(ReadinessProfile).filter_by(is_default=True, active=True).first()
        if prof is None:
            raise ValueError("No default profile configured")
        return prof
    prof = db.query(ReadinessProfile).filter_by(code=code, active=True).one_or_none()
    if prof is None:
        raise ValueError(f"Profile not found or inactive: {code}")
    return prof
