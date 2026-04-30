"""Phase 4 acceptance tests — PSI math, snapshots, baseline manager, drift, ML measures."""
from __future__ import annotations

import math
import random
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.dataset import Dataset
from app.models.readiness_v2 import ReadinessProfile
from app.models.snapshot import ProfilingSnapshot
from app.models.user import User
from app.services.readiness import baseline_manager
from app.services.readiness.drift import (
    PSI_THRESHOLD_MILD,
    PSI_THRESHOLD_SEVERE,
    build_column_stats,
    classify_drift,
    is_numeric_type,
    psi_from_buckets,
    psi_from_histograms,
    psi_from_value_counts,
)
from app.services.readiness.measure_registry import MeasureResult
from app.services.readiness.measures.common import MeasureContext
from app.services.readiness.measures.ml import balance, drift, reproducibility, volume


# --- PSI math -------------------------------------------------------------


def test_psi_identical_buckets_zero() -> None:
    r = psi_from_buckets([10, 20, 30, 40], [10, 20, 30, 40])
    assert r.psi < 1e-5  # smoothing leaves tiny residue
    assert r.severity == "none"


def test_psi_proportional_scale_zero() -> None:
    """Same shape, different magnitude → PSI ~ 0."""
    r = psi_from_buckets([1, 2, 3, 4], [10, 20, 30, 40])
    assert r.psi < 1e-3
    assert r.severity == "none"


def test_psi_distribution_shift_severe() -> None:
    """Mass moved from one end to the other → severe."""
    base = [100, 100, 100, 100]
    curr = [10, 10, 10, 100 * 4]  # all mass piled on last bin
    r = psi_from_buckets(base, curr)
    assert r.psi > PSI_THRESHOLD_SEVERE
    assert r.severity == "severe"


def test_psi_handles_zero_bucket() -> None:
    """Empty bucket on one side shouldn't NaN/Inf."""
    r = psi_from_buckets([100, 0, 50], [50, 50, 50])
    assert math.isfinite(r.psi)


def test_psi_mismatched_bucket_count_raises() -> None:
    with pytest.raises(ValueError):
        psi_from_buckets([1, 2], [1, 2, 3])


def test_classify_drift_thresholds() -> None:
    assert classify_drift(0.05) == "none"
    assert classify_drift(0.15) == "mild"
    assert classify_drift(0.30) == "severe"


def test_psi_from_value_counts_categorical() -> None:
    base = {"A": 100, "B": 50}
    curr = {"A": 50, "B": 100}  # roles reversed
    r = psi_from_value_counts(base, curr)
    assert r.psi > 0.1


def test_psi_from_value_counts_new_category() -> None:
    base = {"A": 100, "B": 100}
    curr = {"A": 100, "B": 100, "C": 50}  # C is new
    r = psi_from_value_counts(base, curr)
    assert r.psi > 0


def test_psi_from_histograms_same_edges() -> None:
    base = {"bin_edges": [0, 1, 2, 3], "bin_counts": [10, 20, 30]}
    curr = {"bin_edges": [0, 1, 2, 3], "bin_counts": [30, 20, 10]}
    r = psi_from_histograms(base, curr)
    assert r.psi > 0.1


# --- Snapshot builder -----------------------------------------------------


def test_is_numeric_type_detects_common_sql_types() -> None:
    assert is_numeric_type("integer")
    assert is_numeric_type("BIGINT")
    assert is_numeric_type("numeric(10,2)")
    assert is_numeric_type("double precision")
    assert not is_numeric_type("varchar")
    assert not is_numeric_type("text")
    assert not is_numeric_type(None)


def test_build_column_stats_numeric() -> None:
    values = [random.gauss(0, 1) for _ in range(200)]
    stats = build_column_stats("price", "numeric", values, null_ratio=0.05)
    assert stats["type"] == "numeric"
    assert stats["null_ratio"] == 0.05
    assert "histogram" in stats
    assert len(stats["histogram"]["bin_edges"]) == 21  # 20 bins → 21 edges
    assert sum(stats["histogram"]["bin_counts"]) == len(values)


def test_build_column_stats_categorical() -> None:
    values = (["A"] * 50) + (["B"] * 30) + (["C"] * 20)
    stats = build_column_stats("status", "varchar", values)
    assert stats["type"] == "categorical"
    assert stats["distinct_count"] == 3
    assert stats["value_counts"]["A"] == 50


def test_build_column_stats_empty() -> None:
    stats = build_column_stats("x", "integer", [], null_ratio=1.0)
    assert stats["type"] == "unknown"
    assert stats["null_ratio"] == 1.0


def test_build_column_stats_degenerate_constant() -> None:
    """All values identical — should not div-by-zero in histogram."""
    stats = build_column_stats("x", "integer", [42] * 100)
    assert stats["type"] == "numeric"
    assert stats["histogram"]["bin_counts"][0] == 100


# --- Baseline manager (DB integration) ------------------------------------


def _seeded_session() -> Session:
    return SessionLocal()


@pytest.fixture
def session() -> Session:
    s = _seeded_session()
    yield s
    s.close()


def _make_snapshot(db: Session, dataset_id: int, sample_size: int = 100, when_offset_min: int = 0) -> ProfilingSnapshot:
    s = ProfilingSnapshot(
        dataset_id=dataset_id,
        total_rows=10_000,
        sample_size=sample_size,
        column_stats={
            "price": {
                "type": "numeric",
                "null_ratio": 0.0,
                "distinct_count": 50,
                "histogram": {"bin_edges": [0, 10, 20, 30], "bin_counts": [33, 33, 34]},
            },
            "status": {
                "type": "categorical",
                "null_ratio": 0.0,
                "distinct_count": 3,
                "value_counts": {"A": 50, "B": 30, "C": 20},
            },
        },
        captured_at=datetime.now(timezone.utc) + timedelta(minutes=when_offset_min),
    )
    db.add(s)
    db.flush()
    return s


def test_auto_baseline_promotes_third_snapshot(session: Session) -> None:
    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset in DB")

    # Cleanup any existing snapshots
    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()

    s1 = _make_snapshot(session, dataset.id, sample_size=80, when_offset_min=0)
    s2 = _make_snapshot(session, dataset.id, sample_size=100, when_offset_min=1)

    # 1st and 2nd: no baseline yet
    assert baseline_manager.maybe_auto_baseline(session, dataset.id) is None

    s3 = _make_snapshot(session, dataset.id, sample_size=120, when_offset_min=2)
    chosen = baseline_manager.maybe_auto_baseline(session, dataset.id)
    session.commit()
    assert chosen is not None
    # Median sample_size = 100 → s2 wins
    assert chosen.id == s2.id
    assert chosen.is_baseline is True
    assert "Auto-baseline" in chosen.baseline_promote_reason

    # Cleanup
    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()


def test_auto_baseline_idempotent(session: Session) -> None:
    """If baseline already exists, maybe_auto_baseline does nothing."""
    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset")

    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()

    for i in range(5):
        _make_snapshot(session, dataset.id, sample_size=100 + i, when_offset_min=i)
    first_call = baseline_manager.maybe_auto_baseline(session, dataset.id)
    session.commit()
    assert first_call is not None
    second_call = baseline_manager.maybe_auto_baseline(session, dataset.id)
    assert second_call is None  # already has baseline

    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()


def test_promote_baseline_demotes_existing(session: Session) -> None:
    dataset = session.query(Dataset).first()
    user = session.query(User).first()
    if not dataset or not user:
        pytest.skip("No dataset/user")

    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()

    s1 = _make_snapshot(session, dataset.id, when_offset_min=0)
    s2 = _make_snapshot(session, dataset.id, when_offset_min=1)
    s1.is_baseline = True
    session.commit()

    promoted = baseline_manager.promote_baseline(
        session, s2.id, user, "Lý do hợp lệ — cần dài đủ"
    )
    session.commit()
    session.refresh(s1)
    session.refresh(s2)
    assert promoted.id == s2.id and s2.is_baseline is True
    assert s1.is_baseline is False  # demoted

    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()


def test_promote_baseline_requires_reason(session: Session) -> None:
    dataset = session.query(Dataset).first()
    user = session.query(User).first()
    if not dataset or not user:
        pytest.skip("No dataset/user")
    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()
    s = _make_snapshot(session, dataset.id)
    session.commit()

    with pytest.raises(ValueError, match="reason required"):
        baseline_manager.promote_baseline(session, s.id, user, "")
    with pytest.raises(ValueError, match="reason required"):
        baseline_manager.promote_baseline(session, s.id, user, "x")  # too short

    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()


# --- ML measure compute ---------------------------------------------------


def test_volume_no_source_returns_zero() -> None:
    ds = MagicMock()
    ds.columns = []
    r = volume.compute_volume(MeasureContext(dataset=ds, source=None, connector=None))
    assert r.tier == 0


def test_volume_above_threshold_passes() -> None:
    ds = MagicMock()
    src = MagicMock()
    src.source_table = "t"
    conn = MagicMock()
    conn.count.return_value = 50_000
    r = volume.compute_volume(MeasureContext(dataset=ds, source=src, connector=conn))
    assert r.tier == 5
    assert r.raw_value["row_count"] == 50_000


def test_volume_below_threshold_fails() -> None:
    ds = MagicMock()
    src = MagicMock()
    src.source_table = "t"
    conn = MagicMock()
    conn.count.return_value = 500
    r = volume.compute_volume(MeasureContext(dataset=ds, source=src, connector=conn))
    assert r.tier == 0


def test_reproducibility_no_baseline(session: Session) -> None:
    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset")
    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()

    ds_loaded = session.get(Dataset, dataset.id)
    r = reproducibility.compute_reproducibility(MeasureContext(dataset=ds_loaded, source=None, connector=None))
    assert r.tier == 0


def test_reproducibility_with_baseline(session: Session) -> None:
    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset")
    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()

    s = _make_snapshot(session, dataset.id)
    s.is_baseline = True
    session.commit()

    ds_loaded = session.get(Dataset, dataset.id)
    r = reproducibility.compute_reproducibility(MeasureContext(dataset=ds_loaded, source=None, connector=None))
    assert r.tier == 5

    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()


def test_drift_no_baseline_returns_zero(session: Session) -> None:
    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset")
    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()
    ds_loaded = session.get(Dataset, dataset.id)
    r = drift.compute_drift_feature(MeasureContext(dataset=ds_loaded, source=None, connector=None))
    assert r.tier == 0
    assert "No baseline" in r.raw_value["reason"]


def test_drift_only_baseline_returns_perfect(session: Session) -> None:
    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset")
    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()
    s = _make_snapshot(session, dataset.id)
    s.is_baseline = True
    session.commit()
    ds_loaded = session.get(Dataset, dataset.id)
    r = drift.compute_drift_feature(MeasureContext(dataset=ds_loaded, source=None, connector=None))
    assert r.tier == 5

    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()


def test_drift_severe_when_distributions_differ(session: Session) -> None:
    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset")
    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()

    base = _make_snapshot(session, dataset.id, when_offset_min=0)
    base.is_baseline = True
    # Current snapshot with very different categorical distribution
    curr = ProfilingSnapshot(
        dataset_id=dataset.id,
        total_rows=10_000,
        sample_size=100,
        column_stats={
            "price": {
                "type": "numeric",
                "null_ratio": 0.0,
                "distinct_count": 50,
                "histogram": {"bin_edges": [0, 10, 20, 30], "bin_counts": [10, 10, 80]},  # piled on last bin
            },
            "status": {
                "type": "categorical",
                "null_ratio": 0.0,
                "distinct_count": 3,
                "value_counts": {"A": 5, "B": 5, "C": 90},  # was 50/30/20
            },
        },
        captured_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )
    session.add(curr)
    session.commit()

    ds_loaded = session.get(Dataset, dataset.id)
    r = drift.compute_drift_feature(MeasureContext(dataset=ds_loaded, source=None, connector=None))
    assert r.raw_value["average_psi"] > PSI_THRESHOLD_MILD
    assert r.tier <= 3

    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()


def test_balance_no_snapshot_returns_zero(session: Session) -> None:
    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset")
    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()
    ds_loaded = session.get(Dataset, dataset.id)
    r = balance.compute_balance(MeasureContext(dataset=ds_loaded, source=None, connector=None))
    assert r.tier == 0


def test_balance_balanced_distribution_high_tier(session: Session) -> None:
    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset")
    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()

    snap = ProfilingSnapshot(
        dataset_id=dataset.id,
        total_rows=1000,
        sample_size=100,
        column_stats={
            "label": {
                "type": "categorical",
                "null_ratio": 0.0,
                "distinct_count": 4,
                "value_counts": {"A": 25, "B": 25, "C": 25, "D": 25},  # perfect balance
            }
        },
        captured_at=datetime.now(timezone.utc),
    )
    session.add(snap)
    session.commit()

    ds_loaded = session.get(Dataset, dataset.id)
    r = balance.compute_balance(MeasureContext(dataset=ds_loaded, source=None, connector=None))
    assert r.tier == 5
    assert r.raw_value["normalized_entropy"] > 0.95

    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()


def test_balance_severe_imbalance_low_tier(session: Session) -> None:
    dataset = session.query(Dataset).first()
    if not dataset:
        pytest.skip("No dataset")
    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()

    snap = ProfilingSnapshot(
        dataset_id=dataset.id,
        total_rows=1000,
        sample_size=100,
        column_stats={
            "label": {
                "type": "categorical",
                "null_ratio": 0.0,
                "distinct_count": 4,
                "value_counts": {"A": 95, "B": 2, "C": 2, "D": 1},  # dominant class
            }
        },
        captured_at=datetime.now(timezone.utc),
    )
    session.add(snap)
    session.commit()

    ds_loaded = session.get(Dataset, dataset.id)
    r = balance.compute_balance(MeasureContext(dataset=ds_loaded, source=None, connector=None))
    assert r.raw_value["normalized_entropy"] < 0.5
    assert r.tier <= 2

    session.query(ProfilingSnapshot).filter_by(dataset_id=dataset.id).delete()
    session.commit()
