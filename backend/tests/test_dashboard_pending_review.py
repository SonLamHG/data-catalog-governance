"""Tests for get_dashboard_metrics pending-review counts.

Verifies the fix where pending counts are deduped by dataset_id and split
into separate readiness vs. sensitivity buckets — so re-running AI on the
same dataset does NOT inflate the queue depth shown to stewards.

Uses in-memory SQLite. Postgres JSONB columns are compiled as plain JSON
for the SQLite dialect so the ORM tables can be created without Postgres.
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

from app.models.dataset import Dataset
from app.models.governance import PolicyViolation
from app.models.readiness import ReadinessAssessment
from app.models.sensitivity import SensitivityClassification
from app.services.policy_service import get_dashboard_metrics


@compiles(JSONB, "sqlite")
def _compile_jsonb_as_json(_element, _compiler, **_kw):
    return "JSON"


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    # Create only the tables this test touches.
    Dataset.__table__.create(engine, checkfirst=True)
    ReadinessAssessment.__table__.create(engine, checkfirst=True)
    SensitivityClassification.__table__.create(engine, checkfirst=True)
    PolicyViolation.__table__.create(engine, checkfirst=True)
    with Session(engine) as session:
        yield session
        session.rollback()


def _ds(db: Session, id: int, name: str) -> Dataset:
    ds = Dataset(id=id, name=name, slug=name, source_system="WH")
    db.add(ds)
    db.flush()
    return ds


def _readiness(db: Session, dataset_id: int, status: str) -> None:
    db.add(ReadinessAssessment(
        dataset_id=dataset_id,
        overall_score=50.0,
        current_level="findable",
        confidence=0.8,
        review_status=status,
    ))
    db.flush()


def _sensitivity(db: Session, dataset_id: int, status: str, label: str = "internal") -> None:
    db.add(SensitivityClassification(
        dataset_id=dataset_id,
        label=label,
        confidence=0.8,
        explanation="t",
        model_version="v1",
        prompt_version="v1",
        review_status=status,
    ))
    db.flush()


def test_pending_counts_dedupe_repeated_runs_on_same_dataset(db: Session):
    """A dataset re-run through AI N times must count as 1 pending item, not N."""
    _ds(db, 1, "ds_a")
    # Same dataset, 3 pending readiness runs (e.g. AI re-ran nightly).
    for _ in range(3):
        _readiness(db, 1, "pending")
    # Same dataset, 2 pending sensitivity runs.
    for _ in range(2):
        _sensitivity(db, 1, "pending")

    m = get_dashboard_metrics(db)

    assert m["pending_readiness_review"] == 1
    assert m["pending_sensitivity_review"] == 1
    # Combined = distinct datasets across BOTH pools, so still 1.
    assert m["datasets_pending_review"] == 1


def test_pending_counts_split_by_pool(db: Session):
    """Readiness vs sensitivity pending must be reported separately."""
    _ds(db, 1, "ds_a")
    _ds(db, 2, "ds_b")
    _ds(db, 3, "ds_c")

    _readiness(db, 1, "pending")
    _readiness(db, 2, "pending")
    _sensitivity(db, 3, "pending")

    m = get_dashboard_metrics(db)

    assert m["pending_readiness_review"] == 2
    assert m["pending_sensitivity_review"] == 1
    # Combined distinct datasets across both pools = 3.
    assert m["datasets_pending_review"] == 3


def test_pending_counts_ignore_approved_and_rejected(db: Session):
    _ds(db, 1, "ds_a")
    _readiness(db, 1, "approved")
    _sensitivity(db, 1, "rejected")

    m = get_dashboard_metrics(db)

    assert m["pending_readiness_review"] == 0
    assert m["pending_sensitivity_review"] == 0
    assert m["datasets_pending_review"] == 0


def test_combined_does_not_double_count_dataset_with_both_pools_pending(db: Session):
    """Dataset with BOTH readiness + sensitivity pending counts ONCE in combined."""
    _ds(db, 1, "ds_a")
    _readiness(db, 1, "pending")
    _sensitivity(db, 1, "pending")

    m = get_dashboard_metrics(db)

    assert m["pending_readiness_review"] == 1
    assert m["pending_sensitivity_review"] == 1
    assert m["datasets_pending_review"] == 1
