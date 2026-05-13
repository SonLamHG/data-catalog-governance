"""Governance Policy Service.

Responsibilities:
  - Dashboard aggregation metrics
  - Policy violation detection (rule engine)
  - Idempotent rule evaluation: open violations are auto-resolved when the
    triggering condition no longer holds.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

from sqlalchemy import distinct, func, select, union
from sqlalchemy.orm import Session

from app.models.dataset import Dataset
from app.models.governance import PolicyViolation
from app.models.lineage import LineageEdge
from app.models.readiness import ReadinessAssessment
from app.models.sensitivity import SensitivityClassification
from app.models.policy_rule import PolicyRule

STALE_THRESHOLD_DAYS = 90
SENSITIVE_LABELS: tuple[str, ...] = ("confidential", "restricted")
HIGH_READINESS_LEVELS: tuple[str, ...] = ("trustworthy", "safe")


# ---------------------------------------------------------------------------
# Dashboard metrics
# ---------------------------------------------------------------------------


def get_dashboard_metrics(db: Session) -> dict:
    """Aggregate governance dashboard metrics."""
    total = db.query(Dataset).count()

    by_source = dict(
        db.query(Dataset.source_system, func.count())
        .group_by(Dataset.source_system)
        .all()
    )

    by_sensitivity = dict(
        db.query(Dataset.sensitivity_level, func.count())
        .filter(Dataset.sensitivity_level.isnot(None))
        .group_by(Dataset.sensitivity_level)
        .all()
    )

    by_readiness = dict(
        db.query(Dataset.readiness_level, func.count())
        .filter(Dataset.readiness_level.isnot(None))
        .group_by(Dataset.readiness_level)
        .all()
    )

    avg_score = db.query(func.avg(Dataset.readiness_score)).scalar()

    missing_desc = db.query(Dataset).filter(
        (Dataset.business_description.is_(None)) | (Dataset.business_description == "")
    ).count()
    missing_owner = db.query(Dataset).filter(Dataset.owner_id.is_(None)).count()

    # Pending review counts — deduped by dataset_id so a dataset re-run
    # through AI multiple times still counts as ONE pending item per pool.
    # This is the number a steward cares about ("how many datasets need
    # me to touch them"), not the raw record count.
    pending_readiness = db.query(
        func.count(distinct(ReadinessAssessment.dataset_id))
    ).filter(ReadinessAssessment.review_status == "pending").scalar() or 0

    pending_sensitivity = db.query(
        func.count(distinct(SensitivityClassification.dataset_id))
    ).filter(SensitivityClassification.review_status == "pending").scalar() or 0

    # Combined: distinct datasets across BOTH pools (a dataset with both
    # readiness + sensitivity pending counts once here, not twice).
    readiness_ids = select(ReadinessAssessment.dataset_id.label("dataset_id")).where(
        ReadinessAssessment.review_status == "pending"
    )
    sensitivity_ids = select(SensitivityClassification.dataset_id.label("dataset_id")).where(
        SensitivityClassification.review_status == "pending"
    )
    pending_union = union(readiness_ids, sensitivity_ids).subquery()
    pending_review = db.query(func.count(distinct(pending_union.c.dataset_id))).scalar() or 0

    violations_count = db.query(PolicyViolation).filter(
        PolicyViolation.status == "open"
    ).count()

    return {
        "total_datasets": total,
        "datasets_by_source": by_source,
        "datasets_by_sensitivity": by_sensitivity,
        "datasets_by_readiness_level": by_readiness,
        "avg_readiness_score": round(avg_score, 1) if avg_score else None,
        "datasets_missing_description": missing_desc,
        "datasets_missing_owner": missing_owner,
        "datasets_pending_review": pending_review,
        "pending_readiness_review": pending_readiness,
        "pending_sensitivity_review": pending_sensitivity,
        "recent_violations_count": violations_count,
    }


# ---------------------------------------------------------------------------
# Violation detection — rule engine
# ---------------------------------------------------------------------------


@dataclass
class _RuleCtx:
    """Pre-computed context passed to each rule — avoids N+1 queries."""

    dataset: Dataset
    latest_sensitivity: SensitivityClassification | None
    latest_readiness: ReadinessAssessment | None
    lineage_count: int
    now: datetime


@dataclass
class _ViolationSpec:
    """Outcome of a rule firing — not yet persisted."""

    violation_type: str
    severity: str  # low | medium | high | critical
    message: str


def _rule_missing_owner_for_sensitive(ctx: _RuleCtx) -> _ViolationSpec | None:
    ds = ctx.dataset
    if ds.sensitivity_level in SENSITIVE_LABELS and not ds.owner_id:
        return _ViolationSpec(
            violation_type="missing_owner_for_sensitive",
            severity="high",
            message=(
                f"Dataset '{ds.name}' được phân loại '{ds.sensitivity_level}' "
                "nhưng chưa có owner/data steward. Cần chỉ định người chịu "
                "trách nhiệm trước khi cho phép truy cập."
            ),
        )
    return None


def _rule_unclassified_active_dataset(ctx: _RuleCtx) -> _ViolationSpec | None:
    ds = ctx.dataset
    if ds.status == "active" and ctx.latest_sensitivity is None:
        return _ViolationSpec(
            violation_type="unclassified_sensitivity",
            severity="medium",
            message=(
                f"Dataset '{ds.name}' đang active nhưng chưa được phân loại "
                "sensitivity. Chạy AI classification để xác định mức nhạy cảm."
            ),
        )
    return None


def _rule_pending_restricted_review(ctx: _RuleCtx) -> _ViolationSpec | None:
    ds = ctx.dataset
    cls = ctx.latest_sensitivity
    if cls is not None and cls.label == "restricted" and cls.review_status == "pending":
        return _ViolationSpec(
            violation_type="restricted_pending_review",
            severity="high",
            message=(
                f"Dataset '{ds.name}' phân loại 'restricted' nhưng đang "
                "chờ review. Data steward cần phê duyệt trước khi cho phép "
                "sử dụng cho AI/ML pipelines."
            ),
        )
    return None


def _rule_stale_active_dataset(ctx: _RuleCtx) -> _ViolationSpec | None:
    ds = ctx.dataset
    if ds.status != "active":
        return None
    threshold = ctx.now - timedelta(days=STALE_THRESHOLD_DAYS)
    last_scan = ds.last_scanned_at
    if last_scan is None or last_scan < threshold:
        return _ViolationSpec(
            violation_type="stale_metadata",
            severity="low",
            message=(
                f"Dataset '{ds.name}' chưa được scan trong "
                f"{STALE_THRESHOLD_DAYS}+ ngày. Cập nhật metadata để đảm bảo "
                "catalog phản ánh đúng thực tế."
            ),
        )
    return None


def _rule_missing_lineage_high_readiness(ctx: _RuleCtx) -> _ViolationSpec | None:
    ds = ctx.dataset
    if ds.readiness_level in HIGH_READINESS_LEVELS and ctx.lineage_count == 0:
        return _ViolationSpec(
            violation_type="missing_lineage_high_readiness",
            severity="medium",
            message=(
                f"Dataset '{ds.name}' đạt readiness '{ds.readiness_level}' "
                "nhưng không có lineage. Đăng ký lineage source-to-destination "
                "để xác minh provenance."
            ),
        )
    return None


def _rule_missing_description_for_sensitive(ctx: _RuleCtx) -> _ViolationSpec | None:
    ds = ctx.dataset
    has_desc = bool(ds.business_description and ds.business_description.strip())
    if ds.sensitivity_level in SENSITIVE_LABELS and not has_desc:
        return _ViolationSpec(
            violation_type="missing_description_for_sensitive",
            severity="low",
            message=(
                f"Dataset '{ds.name}' ở mức '{ds.sensitivity_level}' nhưng "
                "chưa có business description. Bổ sung mô tả để người dùng "
                "hiểu đúng phạm vi dữ liệu nhạy cảm."
            ),
        )
    return None


VIOLATION_RULES: list[Callable[[_RuleCtx], _ViolationSpec | None]] = [
    _rule_missing_owner_for_sensitive,
    _rule_unclassified_active_dataset,
    _rule_pending_restricted_review,
    _rule_stale_active_dataset,
    _rule_missing_lineage_high_readiness,
    _rule_missing_description_for_sensitive,
]


def _build_context(db: Session, dataset: Dataset) -> _RuleCtx:
    latest_sensitivity = (
        db.query(SensitivityClassification)
        .filter(SensitivityClassification.dataset_id == dataset.id)
        .order_by(SensitivityClassification.classified_at.desc())
        .first()
    )
    latest_readiness = (
        db.query(ReadinessAssessment)
        .filter(ReadinessAssessment.dataset_id == dataset.id)
        .order_by(ReadinessAssessment.assessed_at.desc())
        .first()
    )
    lineage_count = (
        db.query(LineageEdge)
        .filter(LineageEdge.target_dataset_id == dataset.id)
        .count()
    )
    return _RuleCtx(
        dataset=dataset,
        latest_sensitivity=latest_sensitivity,
        latest_readiness=latest_readiness,
        lineage_count=lineage_count,
        now=datetime.now(timezone.utc),
    )


def detect_violations(db: Session, dataset_id: int) -> dict:
    """Evaluate all rules against a dataset and reconcile with open violations.

    Idempotent:
      - If a rule fires and there is already an open violation of that type,
        the violation is preserved (kept in "unchanged").
      - If a rule no longer fires but an open violation of that type exists,
        that violation is auto-resolved (status → "resolved").
      - Newly-firing rules create new PolicyViolation rows.

    Flushes but does not commit — caller owns the transaction.

    Raises:
        ValueError: if dataset_id does not exist.
    """
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise ValueError(f"Dataset {dataset_id} not found")

    ctx = _build_context(db, dataset)

    # Load rule config from DB (optional). If table empty or missing, fall back to defaults.
    rule_configs: dict[str, PolicyRule] = {}
    try:
        rows = db.query(PolicyRule).all()
        rule_configs = {r.name: r for r in rows}
    except Exception:
        # If policy_rules table doesn't exist yet, ignore and proceed with built-in rules.
        rule_configs = {}

    fired_by_type: dict[str, _ViolationSpec] = {}
    for rule in VIOLATION_RULES:
        spec = rule(ctx)
        if spec is None:
            continue
        cfg = rule_configs.get(spec.violation_type)
        if cfg and not cfg.enabled:
            # rule disabled by admin
            continue
        # allow severity override from config
        if cfg and cfg.severity:
            spec.severity = cfg.severity
        fired_by_type[spec.violation_type] = spec

    existing_open = (
        db.query(PolicyViolation)
        .filter(
            PolicyViolation.dataset_id == dataset_id,
            PolicyViolation.status == "open",
        )
        .all()
    )
    existing_by_type = {v.violation_type: v for v in existing_open}

    created: list[PolicyViolation] = []
    resolved: list[PolicyViolation] = []
    unchanged: list[PolicyViolation] = []

    for vtype, violation in existing_by_type.items():
        if vtype not in fired_by_type:
            violation.status = "resolved"
            resolved.append(violation)
        else:
            unchanged.append(violation)

    for vtype, spec in fired_by_type.items():
        if vtype not in existing_by_type:
            violation = PolicyViolation(
                dataset_id=dataset_id,
                violation_type=spec.violation_type,
                severity=spec.severity,
                message=spec.message,
                status="open",
            )
            db.add(violation)
            created.append(violation)

    db.flush()
    return {
        "dataset_id": dataset_id,
        "created": created,
        "resolved": resolved,
        "unchanged": unchanged,
    }


def detect_violations_for_all(db: Session) -> dict:
    """Run detection across every dataset. Returns aggregate counts."""
    datasets = db.query(Dataset).all()
    totals = {"datasets_scanned": 0, "created": 0, "resolved": 0, "unchanged": 0}
    for ds in datasets:
        result = detect_violations(db, ds.id)
        totals["datasets_scanned"] += 1
        totals["created"] += len(result["created"])
        totals["resolved"] += len(result["resolved"])
        totals["unchanged"] += len(result["unchanged"])
    return totals
