"""Phase 1 acceptance tests — measures, aggregator, assess service, API.

Strategy:
- Pure unit tests for each measure (no DB) using mocks.
- Aggregator tests with synthetic measure rows.
- Integration test for assess service against real seeded DB.
- API smoke tests via FastAPI TestClient.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.main import app
from app.models.dataset import Dataset
from app.models.readiness_v2 import (
    ReadinessAssessmentV2,
    ReadinessMeasure,
    ReadinessProfile,
)
from app.services.readiness.aggregator import PerMeasureRow, aggregate
from app.services.readiness.assess_service import assess as run_assess
from app.services.readiness.connectors.base import ColumnStats
from app.services.readiness.measure_registry import MeasureResult, get_measure
from app.services.readiness.measures.common import (
    MeasureContext,
    days_to_score,
    days_to_tier,
    score_to_tier,
)
from app.services.readiness.measures.documentation import findable, understandable
from app.services.readiness.measures.quality import (
    completeness,
    currentness,
    uniqueness,
)


# --- Test helpers ---------------------------------------------------------


def _mock_dataset(
    *,
    name: str = "ds_test",
    slug: str | None = "ds_test",
    business_description: str | None = None,
    description: str | None = None,
    columns: list | None = None,
    tags: list | None = None,
    last_scanned_at: datetime | None = None,
):
    ds = MagicMock(spec=Dataset)
    ds.name = name
    ds.slug = slug
    ds.business_description = business_description
    ds.description = description
    ds.last_scanned_at = last_scanned_at
    ds.columns = columns or []
    ds.tags = tags or []
    ds.sensitivity_level = None
    return ds


def _mock_column(name: str, description: str | None = None, nullable: bool = True):
    c = MagicMock()
    c.column_name = name
    c.description = description
    c.nullable = nullable
    return c


def _mock_tag(tag: str):
    t = MagicMock()
    t.tag = tag
    return t


# --- Common helpers tests -------------------------------------------------


def test_score_to_tier_thresholds() -> None:
    th = {"1": 20, "2": 40, "3": 60, "4": 80, "5": 95}
    assert score_to_tier(0, th) == 0
    assert score_to_tier(19, th) == 0
    assert score_to_tier(20, th) == 1
    assert score_to_tier(50, th) == 2
    assert score_to_tier(80, th) == 4
    assert score_to_tier(100, th) == 5


def test_days_to_tier_inverse() -> None:
    th = {"5": 7, "4": 30, "3": 90, "2": 180, "1": 365}
    assert days_to_tier(3, th) == 5
    assert days_to_tier(7, th) == 5
    assert days_to_tier(8, th) == 4
    assert days_to_tier(180, th) == 2
    assert days_to_tier(400, th) == 0


def test_days_to_score_within_sla() -> None:
    assert days_to_score(0, 30) == 100
    assert days_to_score(30, 30) == 100
    # Past SLA decays linearly
    assert 0 < days_to_score(60, 30) < 100
    assert days_to_score(120, 30) == 0


# --- Pillar B: Findable ---------------------------------------------------


def test_findable_identifier_pass() -> None:
    ds = _mock_dataset(slug="ecom_orders", name="ecom_orders")
    ctx = MeasureContext(dataset=ds, source=None, connector=None)
    r = findable.compute_identifier(ctx)
    assert r.tier == 5 and r.score == 100


def test_findable_identifier_missing_slug() -> None:
    ds = _mock_dataset(slug="", name="ecom_orders")
    ctx = MeasureContext(dataset=ds, source=None, connector=None)
    r = findable.compute_identifier(ctx)
    assert r.tier == 0 and r.score == 0


def test_findable_indexed_5_tags() -> None:
    ds = _mock_dataset(tags=[_mock_tag(f"t{i}") for i in range(5)])
    ctx = MeasureContext(dataset=ds, source=None, connector=None)
    r = findable.compute_indexed(ctx)
    assert r.score == 100 and r.tier == 5


def test_findable_indexed_3_tags() -> None:
    ds = _mock_dataset(tags=[_mock_tag(f"t{i}") for i in range(3)])
    ctx = MeasureContext(dataset=ds, source=None, connector=None)
    r = findable.compute_indexed(ctx)
    assert 50 < r.score <= 100  # 60% of full
    assert r.tier >= 3


def test_findable_indexed_no_tags() -> None:
    ds = _mock_dataset(tags=[])
    ctx = MeasureContext(dataset=ds, source=None, connector=None)
    r = findable.compute_indexed(ctx)
    assert r.score == 0 and r.tier == 0


# --- Pillar B: Understandable ---------------------------------------------


def test_business_desc_long_distinct() -> None:
    ds = _mock_dataset(
        business_description="Đây là dataset chứa lịch sử đơn hàng e-commerce với chi tiết khách hàng.",
        description="orders log",
    )
    ctx = MeasureContext(dataset=ds, source=None, connector=None)
    r = understandable.compute_business_desc(ctx)
    assert r.tier == 5 and r.score == 100


def test_business_desc_too_short() -> None:
    ds = _mock_dataset(business_description="ngắn")
    ctx = MeasureContext(dataset=ds, source=None, connector=None)
    r = understandable.compute_business_desc(ctx)
    assert r.tier == 0


def test_column_docs_full_coverage() -> None:
    cols = [_mock_column(f"col_{i}", description="A meaningful description here") for i in range(5)]
    ds = _mock_dataset(columns=cols)
    ctx = MeasureContext(dataset=ds, source=None, connector=None)
    r = understandable.compute_column_docs(ctx)
    assert r.tier == 5 and r.score == 100


def test_column_docs_partial_coverage() -> None:
    cols = [
        _mock_column("a", description="docced enough"),
        _mock_column("b", description="docced enough"),
        _mock_column("c", description=None),
        _mock_column("d", description="x"),  # too short
    ]
    ds = _mock_dataset(columns=cols)
    ctx = MeasureContext(dataset=ds, source=None, connector=None)
    r = understandable.compute_column_docs(ctx)
    # 2/4 = 50%
    assert r.score == 50.0
    assert r.tier == 2


def test_column_docs_no_columns() -> None:
    ds = _mock_dataset(columns=[])
    ctx = MeasureContext(dataset=ds, source=None, connector=None)
    r = understandable.compute_column_docs(ctx)
    assert r.tier == 0 and r.score == 0


# --- Pillar A: Completeness (mocked connector) ----------------------------


def _mock_connector_with_stats(stats: dict[str, ColumnStats]):
    c = MagicMock()
    c.column_stats.return_value = stats
    return c


def _mock_source(*, mandatory_columns=None, primary_key_columns=None,
                 freshness_column=None, freshness_sla_days=None,
                 source_table="test_table"):
    s = MagicMock()
    s.mandatory_columns = mandatory_columns
    s.primary_key_columns = primary_key_columns
    s.freshness_column = freshness_column
    s.freshness_sla_days = freshness_sla_days
    s.source_table = source_table
    return s


def test_completeness_record_no_source() -> None:
    ds = _mock_dataset()
    ctx = MeasureContext(dataset=ds, source=None, connector=None)
    r = completeness.compute_record(ctx)
    assert r.tier == 0 and r.score == 0


def test_completeness_record_full() -> None:
    ds = _mock_dataset(columns=[_mock_column("a"), _mock_column("b")])
    src = _mock_source(mandatory_columns=["a", "b"])
    conn = _mock_connector_with_stats({
        "a": ColumnStats("a", null_count=0, non_null_count=100, distinct_count=50),
        "b": ColumnStats("b", null_count=0, non_null_count=100, distinct_count=80),
    })
    r = completeness.compute_record(MeasureContext(dataset=ds, source=src, connector=conn))
    assert r.score == 100 and r.tier == 5


def test_completeness_record_partial() -> None:
    ds = _mock_dataset(columns=[_mock_column("a"), _mock_column("b")])
    src = _mock_source(mandatory_columns=["a", "b"])
    conn = _mock_connector_with_stats({
        "a": ColumnStats("a", null_count=10, non_null_count=90, distinct_count=50),  # 90%
        "b": ColumnStats("b", null_count=20, non_null_count=80, distinct_count=80),  # 80%
    })
    r = completeness.compute_record(MeasureContext(dataset=ds, source=src, connector=conn))
    # 0.9 * 0.8 = 0.72
    assert abs(r.score - 72.0) < 0.01
    assert r.tier == 3


def test_completeness_attribute_average() -> None:
    ds = _mock_dataset(columns=[_mock_column("a"), _mock_column("b")])
    src = _mock_source()
    conn = _mock_connector_with_stats({
        "a": ColumnStats("a", null_count=0, non_null_count=100, distinct_count=50),  # 100%
        "b": ColumnStats("b", null_count=50, non_null_count=50, distinct_count=80),   # 50%
    })
    r = completeness.compute_attribute(MeasureContext(dataset=ds, source=src, connector=conn))
    assert r.score == 75.0  # avg
    assert r.tier == 3


# --- Pillar A: Uniqueness -------------------------------------------------


def test_uniqueness_pk_no_pk_columns() -> None:
    ds = _mock_dataset()
    src = _mock_source(primary_key_columns=None)
    conn = MagicMock()
    r = uniqueness.compute_pk(MeasureContext(dataset=ds, source=src, connector=conn))
    assert r.tier == 0


def test_uniqueness_pk_perfect() -> None:
    ds = _mock_dataset()
    src = _mock_source(primary_key_columns=["id"])
    conn = MagicMock()
    conn.primary_key_uniqueness.return_value = (1000, 1000)
    r = uniqueness.compute_pk(MeasureContext(dataset=ds, source=src, connector=conn))
    assert r.score == 100 and r.tier == 5


def test_uniqueness_pk_with_duplicates() -> None:
    ds = _mock_dataset()
    src = _mock_source(primary_key_columns=["id"])
    conn = MagicMock()
    conn.primary_key_uniqueness.return_value = (1000, 700)  # 30% duplicate
    r = uniqueness.compute_pk(MeasureContext(dataset=ds, source=src, connector=conn))
    assert r.score == 70.0
    assert r.tier == 3


# --- Pillar A: Currentness ------------------------------------------------


def test_currentness_fresh() -> None:
    ds = _mock_dataset()
    src = _mock_source(freshness_column="updated_at", freshness_sla_days=30)
    conn = MagicMock()
    conn.last_modified.return_value = datetime.now(timezone.utc) - timedelta(days=2)
    r = currentness.compute_freshness(MeasureContext(dataset=ds, source=src, connector=conn))
    assert r.score == 100 and r.tier == 5


def test_currentness_stale() -> None:
    ds = _mock_dataset()
    src = _mock_source(freshness_column="updated_at", freshness_sla_days=30)
    conn = MagicMock()
    conn.last_modified.return_value = datetime.now(timezone.utc) - timedelta(days=200)
    r = currentness.compute_freshness(MeasureContext(dataset=ds, source=src, connector=conn))
    assert r.score < 50
    assert r.tier <= 2


def test_currentness_fallback_to_metadata() -> None:
    """When no source connection but catalog has last_scanned_at."""
    ds = _mock_dataset(last_scanned_at=datetime.now(timezone.utc) - timedelta(days=5))
    ctx = MeasureContext(dataset=ds, source=None, connector=None)
    r = currentness.compute_freshness(ctx)
    assert r.tier == 5  # within default SLA 30d


# --- Aggregator -----------------------------------------------------------


@dataclass
class _M:
    code: str
    pillar: str
    is_hard_veto: bool = False
    veto_condition: dict | None = None


def _row(code, pillar, score, tier, *, is_hard_veto=False, veto_cond=None):
    measure = _M(code=code, pillar=pillar, is_hard_veto=is_hard_veto, veto_condition=veto_cond)
    return PerMeasureRow(measure=measure, result=MeasureResult(tier=tier, score=score))


def _profile(pillar_weights=None, measure_weights=None):
    p = MagicMock()
    p.pillar_weights = pillar_weights or {"A": 0.5, "B": 0.5}
    p.measure_weights = measure_weights or {}
    return p


def test_aggregator_weakest_link() -> None:
    rows = [
        _row("a1", "A", 90, 5),
        _row("b1", "B", 50, 2),  # weakest
    ]
    ds = MagicMock()
    ds.sensitivity_level = "public"
    agg = aggregate(rows, _profile(), ds)
    # Pillar tier = min within pillar, overall = min across pillars
    assert agg.tier == 2
    assert agg.pillar_scores["A"].tier == 5
    assert agg.pillar_scores["B"].tier == 2


def test_aggregator_weighted_score() -> None:
    rows = [
        _row("a1", "A", 100, 5),
        _row("b1", "B", 50, 2),
    ]
    ds = MagicMock()
    ds.sensitivity_level = "public"
    agg = aggregate(rows, _profile({"A": 0.5, "B": 0.5}), ds)
    # equal weights → (100+50)/2 = 75
    assert abs(agg.score - 75.0) < 0.01


def test_aggregator_measure_weight_boost() -> None:
    rows = [
        _row("a1", "A", 100, 5),
        _row("a2", "A", 0, 0),
    ]
    ds = MagicMock()
    ds.sensitivity_level = "public"
    p = _profile({"A": 1.0}, {"a1": 3.0})  # boost a1 3x
    agg = aggregate(rows, p, ds)
    # weighted: (100*3 + 0*1) / (3+1) = 75
    assert abs(agg.pillar_scores["A"].score - 75.0) < 0.01


def test_aggregator_veto_failure_zeroes_tier() -> None:
    rows = [
        _row("a1", "A", 100, 5),
        _row("d1", "D", 0, 0, is_hard_veto=True, veto_cond={}),  # fails veto
    ]
    ds = MagicMock()
    ds.sensitivity_level = "public"
    p = _profile({"A": 0.5, "D": 0.5})
    agg = aggregate(rows, p, ds)
    assert agg.tier == 0
    assert "d1" in agg.veto_failed


def test_aggregator_veto_sensitivity_scope_skipped() -> None:
    """Veto with sensitivity scope only fires for matching sensitivity."""
    rows = [
        _row("a1", "A", 100, 5),
        _row(
            "d1", "D", 0, 0,
            is_hard_veto=True,
            veto_cond={"applies_to_sensitivity": ["restricted"]},
        ),
    ]
    ds = MagicMock()
    ds.sensitivity_level = "public"  # not in scope → veto skipped
    p = _profile({"A": 0.5, "D": 0.5})
    agg = aggregate(rows, p, ds)
    assert agg.veto_failed == []
    # No veto, so tier = min(pillar_tiers populated) = min(5, 0) = 0
    # (D pillar tier is 0 since the d1 measure has tier=0)
    assert agg.tier == 0  # weakest-link still kicks in


# --- Integration: assess_service end-to-end -------------------------------


def _seeded_session() -> Session:
    return SessionLocal()


def test_assess_service_creates_assessment_with_15_results():
    """End-to-end: pick first dataset in DB, assess with default profile.

    Asserts persisted shape — no specific tier expected since dataset has
    no source connection (most measures will be tier 0 with reason).
    """
    db = _seeded_session()
    try:
        # Find any dataset
        ds = db.query(Dataset).first()
        if ds is None:
            pytest.skip("No dataset in DB to assess")

        before = db.query(ReadinessAssessmentV2).filter_by(dataset_id=ds.id).count()
        assessment = run_assess(db, ds.id, computed_by="test")
        db.commit()
        db.refresh(assessment)

        after = db.query(ReadinessAssessmentV2).filter_by(dataset_id=ds.id).count()
        assert after == before + 1

        # Should have one result per active measure (Phase 0 seeded 15)
        n_measures = db.query(ReadinessMeasure).filter_by(active=True).count()
        assert len(assessment.measure_results) == n_measures

        # Pillar scores cover all 5 pillars
        assert set(assessment.pillar_scores.keys()) >= {"A", "B", "C", "D", "E"}

        # Profile resolved to default
        prof = db.query(ReadinessProfile).filter_by(id=assessment.profile_id).one()
        assert prof.is_default is True
    finally:
        # Cleanup: rollback would lose the commit; explicitly delete the test row.
        db.query(ReadinessAssessmentV2).filter_by(id=assessment.id).delete()
        db.commit()
        db.close()


# --- API smoke tests via TestClient ---------------------------------------


@pytest.fixture
def auth_token() -> str:
    """Login as steward to get a JWT for protected endpoints."""
    client = TestClient(app)
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "steward@example.com", "password": "password123"},
    )
    if r.status_code != 200:
        pytest.skip(f"Cannot login (DB not seeded with users?): {r.status_code}")
    return r.json()["access_token"]


def test_api_list_profiles(auth_token: str) -> None:
    client = TestClient(app)
    r = client.get(
        "/api/v1/readiness/profiles",
        headers={"Authorization": f"Bearer {auth_token}"},
    )
    assert r.status_code == 200
    profiles = r.json()
    assert len(profiles) == 4
    codes = {p["code"] for p in profiles}
    assert codes == {"ml_training", "ml_inference", "analytics_bi", "exploration"}


def test_api_list_measures_pillar_filter(auth_token: str) -> None:
    client = TestClient(app)
    r = client.get(
        "/api/v1/readiness/measures?pillar=A",
        headers={"Authorization": f"Bearer {auth_token}"},
    )
    assert r.status_code == 200
    measures = r.json()
    assert len(measures) == 4
    assert all(m["pillar"] == "A" for m in measures)


def test_api_assess_endpoint_e2e(auth_token: str) -> None:
    """POST assess → expect 200 + assessment shape."""
    client = TestClient(app)
    r = client.post(
        "/api/v1/readiness/datasets/1/assess",
        headers={"Authorization": f"Bearer {auth_token}"},
        json={"profile_code": "analytics_bi"},
    )
    if r.status_code == 404:
        pytest.skip("Dataset 1 doesn't exist in DB")
    assert r.status_code == 200, r.text

    assessment = r.json()
    assert "tier" in assessment and 0 <= assessment["tier"] <= 5
    assert "score" in assessment
    assert assessment["profile_code"] == "analytics_bi"
    assert "pillar_scores" in assessment
    assert set(assessment["pillar_scores"].keys()) >= {"A", "B", "C", "D", "E"}
    assert len(assessment["measure_results"]) == 18

    # Cleanup
    db = SessionLocal()
    try:
        db.query(ReadinessAssessmentV2).filter_by(id=assessment["id"]).delete()
        db.commit()
    finally:
        db.close()


def test_api_assess_invalid_profile(auth_token: str) -> None:
    client = TestClient(app)
    r = client.post(
        "/api/v1/readiness/datasets/1/assess",
        headers={"Authorization": f"Bearer {auth_token}"},
        json={"profile_code": "ghost_profile"},
    )
    # 404 because route treats both "Dataset not found" and "Profile not found" as 404
    assert r.status_code == 404
    assert "Profile not found" in r.text or "Dataset" in r.text


def test_api_assess_requires_steward(auth_token: str) -> None:
    """Non-steward should get 403."""
    client = TestClient(app)
    # Login as viewer instead
    r_login = client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@example.com", "password": "password123"},
    )
    if r_login.status_code != 200:
        pytest.skip("No viewer user seeded")
    viewer_token = r_login.json()["access_token"]
    r = client.post(
        "/api/v1/readiness/datasets/1/assess",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert r.status_code == 403
