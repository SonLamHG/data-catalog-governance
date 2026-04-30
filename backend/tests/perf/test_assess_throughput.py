"""Performance harness for v2 assess flow.

Capped at N datasets to keep CI time bounded. Reports mean/p50/p95.
Run manually: pytest tests/perf -v -m perf

The 1000-dataset target from the plan is a production-scale benchmark
that requires seeded data + dedicated load env. This harness demonstrates
the methodology — extend `_pick_dataset_ids` for true scale tests.
"""
from __future__ import annotations

import statistics
import time

import pytest
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.dataset import Dataset
from app.models.readiness_v2 import ReadinessAssessmentV2
from app.services.readiness.assess_service import assess as run_assess


pytestmark = pytest.mark.perf


# How many assess runs to time. Set via env var PERF_N for larger benches.
import os

PERF_N = int(os.environ.get("PERF_N", "20"))
PERF_TARGET_P95_MS = int(os.environ.get("PERF_TARGET_P95_MS", "30000"))  # 30s


def _pick_dataset_ids(db: Session, n: int) -> list[int]:
    rows = db.query(Dataset.id).order_by(Dataset.id).limit(n).all()
    return [r[0] for r in rows]


def _format_stats(latencies_ms: list[float]) -> str:
    n = len(latencies_ms)
    mean = statistics.mean(latencies_ms)
    p50 = statistics.median(latencies_ms)
    s = sorted(latencies_ms)
    p95_idx = max(0, int(0.95 * n) - 1)
    p95 = s[p95_idx]
    return (
        f"runs={n}  mean={mean:.0f}ms  p50={p50:.0f}ms  p95={p95:.0f}ms  "
        f"total={sum(latencies_ms)/1000:.1f}s"
    )


def test_assess_throughput_round_robin() -> None:
    """Run PERF_N assess calls (cycling through real datasets) and report timing."""
    db = SessionLocal()
    try:
        ids = _pick_dataset_ids(db, 20)
        if not ids:
            pytest.skip("No datasets in DB to bench")

        latencies_ms: list[float] = []
        created_ids: list[int] = []

        for i in range(PERF_N):
            ds_id = ids[i % len(ids)]
            t0 = time.perf_counter()
            assessment = run_assess(db, ds_id, computed_by=f"perf:{i}")
            db.commit()
            elapsed = (time.perf_counter() - t0) * 1000
            latencies_ms.append(elapsed)
            created_ids.append(assessment.id)

        report = _format_stats(latencies_ms)
        print(f"\n[PERF] assess throughput  {report}")

        # Assertion: p95 should not regress beyond target.
        s = sorted(latencies_ms)
        p95 = s[max(0, int(0.95 * len(s)) - 1)]
        assert p95 < PERF_TARGET_P95_MS, (
            f"p95 latency {p95:.0f}ms exceeds target {PERF_TARGET_P95_MS}ms — "
            "regression suspected"
        )
    finally:
        # Cleanup created assessments
        if created_ids:
            db.query(ReadinessAssessmentV2).filter(
                ReadinessAssessmentV2.id.in_(created_ids)
            ).delete(synchronize_session=False)
            db.commit()
        db.close()
