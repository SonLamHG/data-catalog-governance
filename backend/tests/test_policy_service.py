"""Unit tests for policy_service violation rule engine.

Covers each rule in isolation, plus the detect_violations orchestrator
(idempotency + auto-resolve). External dependencies (DB) are mocked so
these tests do not require a running PostgreSQL instance.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from app.services.policy_service import (
    STALE_THRESHOLD_DAYS,
    _RuleCtx,
    _rule_missing_description_for_sensitive,
    _rule_missing_lineage_high_readiness,
    _rule_missing_owner_for_sensitive,
    _rule_pending_restricted_review,
    _rule_stale_active_dataset,
    _rule_unclassified_active_dataset,
    detect_violations,
    detect_violations_for_all,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ds(
    id: int = 1,
    name: str = "test_dataset",
    owner_id: int | None = 7,
    sensitivity_level: str | None = None,
    readiness_level: str | None = None,
    business_description: str | None = "A business description",
    status: str = "active",
    last_scanned_at: datetime | None = None,
):
    """Mock Dataset with the fields used by rules."""
    ds = MagicMock()
    ds.id = id
    ds.name = name
    ds.owner_id = owner_id
    ds.sensitivity_level = sensitivity_level
    ds.readiness_level = readiness_level
    ds.business_description = business_description
    ds.status = status
    ds.last_scanned_at = last_scanned_at
    return ds


def _classification(label: str = "internal", review_status: str = "approved"):
    c = MagicMock()
    c.label = label
    c.review_status = review_status
    return c


def _ctx(
    dataset,
    latest_sensitivity=None,
    latest_readiness=None,
    lineage_count: int = 0,
    now: datetime | None = None,
):
    return _RuleCtx(
        dataset=dataset,
        latest_sensitivity=latest_sensitivity,
        latest_readiness=latest_readiness,
        lineage_count=lineage_count,
        now=now or datetime.now(timezone.utc),
    )


def _existing_violation(violation_type: str, status: str = "open"):
    v = MagicMock()
    v.violation_type = violation_type
    v.status = status
    return v


class _QueryChain:
    """Stub mimicking SQLAlchemy's fluent query API for detect_violations.

    Returns pre-configured results by model class: sensitivity, readiness,
    lineage count, and existing violations.
    """

    def __init__(
        self,
        sensitivity=None,
        readiness=None,
        lineage_count: int = 0,
        existing_violations: list | None = None,
    ):
        self._sensitivity = sensitivity
        self._readiness = readiness
        self._lineage_count = lineage_count
        self._existing = existing_violations or []
        self._current_model = None

    def __call__(self, model):
        from app.models.governance import PolicyViolation
        from app.models.lineage import LineageEdge
        from app.models.readiness import ReadinessAssessment
        from app.models.sensitivity import SensitivityClassification

        self._current_model = model
        return self

    def filter(self, *_args, **_kwargs):
        return self

    def order_by(self, *_args, **_kwargs):
        return self

    def first(self):
        from app.models.readiness import ReadinessAssessment
        from app.models.sensitivity import SensitivityClassification

        if self._current_model is SensitivityClassification:
            return self._sensitivity
        if self._current_model is ReadinessAssessment:
            return self._readiness
        return None

    def count(self):
        return self._lineage_count

    def all(self):
        from app.models.governance import PolicyViolation

        if self._current_model is PolicyViolation:
            return list(self._existing)
        return []


# ---------------------------------------------------------------------------
# Rule: missing_owner_for_sensitive
# ---------------------------------------------------------------------------


class TestRuleMissingOwnerSensitive:
    def test_fires_for_restricted_without_owner(self):
        ds = _ds(owner_id=None, sensitivity_level="restricted")
        spec = _rule_missing_owner_for_sensitive(_ctx(ds))
        assert spec is not None
        assert spec.severity == "high"
        assert spec.violation_type == "missing_owner_for_sensitive"

    def test_fires_for_confidential_without_owner(self):
        ds = _ds(owner_id=None, sensitivity_level="confidential")
        spec = _rule_missing_owner_for_sensitive(_ctx(ds))
        assert spec is not None

    def test_does_not_fire_when_owner_present(self):
        ds = _ds(owner_id=42, sensitivity_level="restricted")
        assert _rule_missing_owner_for_sensitive(_ctx(ds)) is None

    def test_does_not_fire_for_internal(self):
        ds = _ds(owner_id=None, sensitivity_level="internal")
        assert _rule_missing_owner_for_sensitive(_ctx(ds)) is None

    def test_does_not_fire_for_public(self):
        ds = _ds(owner_id=None, sensitivity_level="public")
        assert _rule_missing_owner_for_sensitive(_ctx(ds)) is None

    def test_does_not_fire_when_sensitivity_unclassified(self):
        ds = _ds(owner_id=None, sensitivity_level=None)
        assert _rule_missing_owner_for_sensitive(_ctx(ds)) is None


# ---------------------------------------------------------------------------
# Rule: unclassified_sensitivity
# ---------------------------------------------------------------------------


class TestRuleUnclassifiedActive:
    def test_fires_for_active_dataset_without_classification(self):
        ds = _ds(status="active")
        spec = _rule_unclassified_active_dataset(_ctx(ds, latest_sensitivity=None))
        assert spec is not None
        assert spec.severity == "medium"

    def test_does_not_fire_if_classification_exists(self):
        ds = _ds(status="active")
        assert _rule_unclassified_active_dataset(
            _ctx(ds, latest_sensitivity=_classification("internal"))
        ) is None

    def test_does_not_fire_for_draft_status(self):
        ds = _ds(status="draft")
        assert _rule_unclassified_active_dataset(_ctx(ds)) is None


# ---------------------------------------------------------------------------
# Rule: restricted_pending_review
# ---------------------------------------------------------------------------


class TestRulePendingRestrictedReview:
    def test_fires_when_restricted_pending(self):
        ds = _ds()
        cls = _classification(label="restricted", review_status="pending")
        spec = _rule_pending_restricted_review(_ctx(ds, latest_sensitivity=cls))
        assert spec is not None
        assert spec.severity == "high"

    def test_does_not_fire_when_approved(self):
        ds = _ds()
        cls = _classification(label="restricted", review_status="approved")
        assert _rule_pending_restricted_review(_ctx(ds, latest_sensitivity=cls)) is None

    def test_does_not_fire_for_confidential_pending(self):
        ds = _ds()
        cls = _classification(label="confidential", review_status="pending")
        assert _rule_pending_restricted_review(_ctx(ds, latest_sensitivity=cls)) is None

    def test_does_not_fire_without_classification(self):
        ds = _ds()
        assert _rule_pending_restricted_review(_ctx(ds, latest_sensitivity=None)) is None


# ---------------------------------------------------------------------------
# Rule: stale_metadata
# ---------------------------------------------------------------------------


class TestRuleStaleMetadata:
    def test_fires_when_last_scanned_is_none_and_active(self):
        ds = _ds(status="active", last_scanned_at=None)
        spec = _rule_stale_active_dataset(_ctx(ds))
        assert spec is not None
        assert spec.severity == "low"

    def test_fires_when_last_scanned_older_than_threshold(self):
        now = datetime.now(timezone.utc)
        old = now - timedelta(days=STALE_THRESHOLD_DAYS + 5)
        ds = _ds(status="active", last_scanned_at=old)
        spec = _rule_stale_active_dataset(_ctx(ds, now=now))
        assert spec is not None

    def test_does_not_fire_when_recently_scanned(self):
        now = datetime.now(timezone.utc)
        recent = now - timedelta(days=STALE_THRESHOLD_DAYS - 1)
        ds = _ds(status="active", last_scanned_at=recent)
        assert _rule_stale_active_dataset(_ctx(ds, now=now)) is None

    def test_does_not_fire_for_non_active_dataset(self):
        ds = _ds(status="draft", last_scanned_at=None)
        assert _rule_stale_active_dataset(_ctx(ds)) is None

    def test_does_not_fire_for_archived_even_if_stale(self):
        ds = _ds(status="archived", last_scanned_at=None)
        assert _rule_stale_active_dataset(_ctx(ds)) is None


# ---------------------------------------------------------------------------
# Rule: missing_lineage_high_readiness
# ---------------------------------------------------------------------------


class TestRuleMissingLineage:
    def test_fires_when_trustworthy_without_lineage(self):
        ds = _ds(readiness_level="trustworthy")
        spec = _rule_missing_lineage_high_readiness(_ctx(ds, lineage_count=0))
        assert spec is not None
        assert spec.severity == "medium"

    def test_fires_when_safe_without_lineage(self):
        ds = _ds(readiness_level="safe")
        assert _rule_missing_lineage_high_readiness(_ctx(ds, lineage_count=0)) is not None

    def test_does_not_fire_when_lineage_exists(self):
        ds = _ds(readiness_level="trustworthy")
        assert _rule_missing_lineage_high_readiness(_ctx(ds, lineage_count=2)) is None

    def test_does_not_fire_at_findable_level(self):
        ds = _ds(readiness_level="findable")
        assert _rule_missing_lineage_high_readiness(_ctx(ds, lineage_count=0)) is None


# ---------------------------------------------------------------------------
# Rule: missing_description_for_sensitive
# ---------------------------------------------------------------------------


class TestRuleMissingDescriptionSensitive:
    def test_fires_for_confidential_without_description(self):
        ds = _ds(sensitivity_level="confidential", business_description=None)
        spec = _rule_missing_description_for_sensitive(_ctx(ds))
        assert spec is not None
        assert spec.severity == "low"

    def test_fires_for_restricted_with_empty_description(self):
        ds = _ds(sensitivity_level="restricted", business_description="   ")
        assert _rule_missing_description_for_sensitive(_ctx(ds)) is not None

    def test_does_not_fire_when_description_present(self):
        ds = _ds(sensitivity_level="restricted", business_description="Real description")
        assert _rule_missing_description_for_sensitive(_ctx(ds)) is None

    def test_does_not_fire_for_internal(self):
        ds = _ds(sensitivity_level="internal", business_description=None)
        assert _rule_missing_description_for_sensitive(_ctx(ds)) is None


# ---------------------------------------------------------------------------
# detect_violations orchestrator (integration with mocked DB)
# ---------------------------------------------------------------------------


class TestDetectViolations:
    def _make_db(
        self,
        dataset,
        sensitivity=None,
        readiness=None,
        lineage_count: int = 0,
        existing_violations: list | None = None,
    ):
        db = MagicMock()
        db.get.return_value = dataset
        db.query.side_effect = _QueryChain(
            sensitivity=sensitivity,
            readiness=readiness,
            lineage_count=lineage_count,
            existing_violations=existing_violations or [],
        )
        return db

    def test_raises_when_dataset_not_found(self):
        db = MagicMock()
        db.get.return_value = None
        with pytest.raises(ValueError, match="not found"):
            detect_violations(db, dataset_id=999)

    def test_creates_violations_for_fired_rules(self):
        ds = _ds(
            sensitivity_level="restricted",
            owner_id=None,          # → missing_owner_for_sensitive (high)
            business_description=None,  # → missing_description_for_sensitive (low)
            last_scanned_at=None,   # → stale_metadata (low)
        )
        # Classification exists so unclassified_sensitivity doesn't fire
        cls = _classification(label="restricted", review_status="approved")
        db = self._make_db(ds, sensitivity=cls)

        result = detect_violations(db, 1)

        created_types = {v.violation_type for v in result["created"]}
        assert "missing_owner_for_sensitive" in created_types
        assert "missing_description_for_sensitive" in created_types
        assert "stale_metadata" in created_types
        assert result["resolved"] == []
        assert db.add.call_count == len(result["created"])

    def test_idempotent_no_duplicates_on_rerun(self):
        ds = _ds(
            sensitivity_level="restricted",
            owner_id=None,
            business_description="ok",
            last_scanned_at=datetime.now(timezone.utc),
        )
        cls = _classification(label="restricted", review_status="approved")
        existing = [_existing_violation("missing_owner_for_sensitive")]
        db = self._make_db(ds, sensitivity=cls, existing_violations=existing)

        result = detect_violations(db, 1)

        assert result["created"] == []
        assert len(result["unchanged"]) == 1
        assert result["resolved"] == []
        db.add.assert_not_called()

    def test_auto_resolves_violations_when_rule_stops_firing(self):
        ds = _ds(
            sensitivity_level="restricted",
            owner_id=42,                 # owner now set → missing_owner_for_sensitive no longer fires
            business_description="ok",
            last_scanned_at=datetime.now(timezone.utc),
        )
        cls = _classification(label="restricted", review_status="approved")
        existing = [_existing_violation("missing_owner_for_sensitive")]
        db = self._make_db(ds, sensitivity=cls, existing_violations=existing)

        result = detect_violations(db, 1)

        assert len(result["resolved"]) == 1
        assert result["resolved"][0].status == "resolved"
        assert result["created"] == []

    def test_returns_structured_result(self):
        ds = _ds(
            sensitivity_level="internal",
            owner_id=1,
            business_description="desc",
            last_scanned_at=datetime.now(timezone.utc),
        )
        cls = _classification(label="internal", review_status="approved")
        db = self._make_db(ds, sensitivity=cls)

        result = detect_violations(db, 1)

        assert set(result.keys()) == {"dataset_id", "created", "resolved", "unchanged"}
        assert result["dataset_id"] == 1

    def test_flush_called_after_detection(self):
        ds = _ds(
            sensitivity_level="restricted",
            owner_id=None,
            business_description="ok",
            last_scanned_at=datetime.now(timezone.utc),
        )
        cls = _classification(label="restricted", review_status="approved")
        db = self._make_db(ds, sensitivity=cls)

        detect_violations(db, 1)

        db.flush.assert_called_once()


# ---------------------------------------------------------------------------
# detect_violations_for_all
# ---------------------------------------------------------------------------


class TestDetectViolationsForAll:
    def test_returns_summary_totals(self):
        ds1 = _ds(id=1, sensitivity_level="internal", owner_id=1, last_scanned_at=datetime.now(timezone.utc))
        ds2 = _ds(id=2, sensitivity_level="internal", owner_id=2, last_scanned_at=datetime.now(timezone.utc))

        db = MagicMock()
        db.query.return_value.all.return_value = [ds1, ds2]

        with patch(
            "app.services.policy_service.detect_violations",
            return_value={"dataset_id": 1, "created": [], "resolved": [], "unchanged": []},
        ) as mock_detect:
            totals = detect_violations_for_all(db)

        assert totals["datasets_scanned"] == 2
        assert mock_detect.call_count == 2

    def test_aggregates_counts(self):
        datasets = [_ds(id=i) for i in range(1, 4)]
        db = MagicMock()
        db.query.return_value.all.return_value = datasets

        side_effects = [
            {"dataset_id": 1, "created": [MagicMock(), MagicMock()], "resolved": [], "unchanged": []},
            {"dataset_id": 2, "created": [], "resolved": [MagicMock()], "unchanged": [MagicMock()]},
            {"dataset_id": 3, "created": [MagicMock()], "resolved": [], "unchanged": []},
        ]

        with patch(
            "app.services.policy_service.detect_violations",
            side_effect=side_effects,
        ):
            totals = detect_violations_for_all(db)

        assert totals["datasets_scanned"] == 3
        assert totals["created"] == 3
        assert totals["resolved"] == 1
        assert totals["unchanged"] == 1
