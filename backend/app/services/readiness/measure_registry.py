"""Measure registry — declarative catalog of all readiness measures.

Phase 0: skeleton with 15 essential measures + signature for compute fn.
Phase 1+: actual compute implementations land in services/readiness/measures/.

A measure is uniquely identified by its `code`. Each measure declares:
  - pillar (A-E)
  - name + description (Vietnamese + English)
  - method (computed | asserted | inferred)
  - tier_thresholds: maps measurement value → tier (0-5)
  - is_hard_veto + veto_condition: instant Tier 0 if condition true
  - compliance_tags: e.g. ['iso_5259-2:6.2', 'pdpd:art20']

The registry is the single source of truth — `seed_readiness_v2.py` reads from it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from sqlalchemy.orm import Session


@dataclass(frozen=True)
class MeasureResult:
    """What a compute function returns."""
    tier: int  # 0-5
    score: float  # 0-100
    raw_value: dict[str, Any] = field(default_factory=dict)
    evidence: dict[str, Any] | None = None
    method_used: str = "computed"

    def __post_init__(self) -> None:
        if not 0 <= self.tier <= 5:
            raise ValueError(f"tier must be 0-5, got {self.tier}")
        if not 0 <= self.score <= 100:
            raise ValueError(f"score must be 0-100, got {self.score}")


class MeasureCompute(Protocol):
    """Signature every measure compute fn must implement."""
    def __call__(self, dataset_id: int, db: Session, options: dict[str, Any] | None = None) -> MeasureResult:
        ...


@dataclass(frozen=True)
class MeasureDefinition:
    code: str
    pillar: str  # A-E
    name_vi: str
    name_en: str
    description: str
    method: str  # computed | asserted | inferred
    unit: str
    tier_thresholds: dict[str, float]
    is_hard_veto: bool = False
    veto_condition: dict[str, Any] | None = None
    compliance_tags: tuple[str, ...] = ()
    compute_fn: MeasureCompute | None = None  # populated when implementation exists

    def __post_init__(self) -> None:
        if self.pillar not in {"A", "B", "C", "D", "E"}:
            raise ValueError(f"pillar must be A-E, got {self.pillar!r}")
        if self.method not in {"computed", "asserted", "inferred"}:
            raise ValueError(f"method invalid: {self.method!r}")


# -----------------------------------------------------------------------------
# Tier threshold conventions
# -----------------------------------------------------------------------------
# For score-based measures (0-100):
SCORE_TIER_THRESHOLDS = {"1": 20, "2": 40, "3": 60, "4": 80, "5": 95}
# For boolean/binary measures, tier = 5 if true else 0:
BOOL_TIER_THRESHOLDS = {"5": 1}
# For "days since" inverse measures (lower is better):
# Tier computed externally — these are placeholders.
DAYS_TIER_THRESHOLDS = {"5": 7, "4": 30, "3": 90, "2": 180, "1": 365}


# -----------------------------------------------------------------------------
# 15 essential measures for Phase 0 seed (mở rộng dần ở các phase sau)
# Pillar A: 4 — quality core
# Pillar B: 4 — documentation/findability core
# Pillar C: 3 — governance core
# Pillar D: 2 — risk core
# Pillar E: 2 — ML fitness minimal
# -----------------------------------------------------------------------------

ESSENTIAL_MEASURES: tuple[MeasureDefinition, ...] = (
    # ---- Pillar A: Intrinsic Data Quality (ISO/IEC 5259-2 §6) ---------------
    MeasureDefinition(
        code="completeness.record",
        pillar="A",
        name_vi="Completeness — Tỉ lệ bản ghi đầy đủ",
        name_en="Record completeness",
        description="% rows không thiếu mandatory fields",
        method="computed",
        unit="percent",
        tier_thresholds=SCORE_TIER_THRESHOLDS,
        compliance_tags=("iso_5259-2:6.3.1", "iso_25012:completeness"),
    ),
    MeasureDefinition(
        code="completeness.attribute",
        pillar="A",
        name_vi="Completeness — Tỉ lệ ô non-null trung bình",
        name_en="Attribute completeness",
        description="Average % non-null cells per column",
        method="computed",
        unit="percent",
        tier_thresholds=SCORE_TIER_THRESHOLDS,
        compliance_tags=("iso_5259-2:6.3.2",),
    ),
    MeasureDefinition(
        code="uniqueness.pk",
        pillar="A",
        name_vi="Uniqueness — Tính duy nhất khoá chính",
        name_en="Primary key uniqueness",
        description="% primary keys không trùng lặp",
        method="computed",
        unit="percent",
        tier_thresholds=SCORE_TIER_THRESHOLDS,
        compliance_tags=("iso_5259-2:6.7.1",),
    ),
    MeasureDefinition(
        code="currentness.freshness",
        pillar="A",
        name_vi="Currentness — Độ mới của dữ liệu",
        name_en="Data freshness",
        description="Days since last update vs SLA per dataset",
        method="computed",
        unit="days",
        tier_thresholds=DAYS_TIER_THRESHOLDS,
        compliance_tags=("iso_5259-2:6.5",),
    ),
    # ---- Pillar B: Documentation & Findability (FAIR + ISO 5259 §7) ---------
    MeasureDefinition(
        code="findable.identifier",
        pillar="B",
        name_vi="Findable — Có định danh bền vững",
        name_en="Persistent identifier",
        description="Dataset có persistent ID (slug + URI canonical)",
        method="computed",
        unit="bool",
        tier_thresholds=BOOL_TIER_THRESHOLDS,
        compliance_tags=("fair:F1", "iso_5259-2:7.1"),
    ),
    MeasureDefinition(
        code="findable.indexed",
        pillar="B",
        name_vi="Findable — Đã được index và tag",
        name_en="Indexed and tagged",
        description="Có ≥3 tag và đã được index trong search engine",
        method="computed",
        unit="count",
        tier_thresholds={"1": 1, "3": 3, "5": 5},
        compliance_tags=("fair:F2",),
    ),
    MeasureDefinition(
        code="understandable.business_desc",
        pillar="B",
        name_vi="Understandable — Có mô tả nghiệp vụ",
        name_en="Business description present",
        description="Có business_description ≥ 50 ký tự, khác description kỹ thuật",
        method="computed",
        unit="bool",
        tier_thresholds=BOOL_TIER_THRESHOLDS,
        compliance_tags=("iso_5259-2:7.2", "fair:R1"),
    ),
    MeasureDefinition(
        code="understandable.column_docs",
        pillar="B",
        name_vi="Understandable — Tỉ lệ cột có mô tả",
        name_en="Column documentation coverage",
        description="% columns có description ≥ 10 ký tự",
        method="computed",
        unit="percent",
        tier_thresholds=SCORE_TIER_THRESHOLDS,
        compliance_tags=("iso_5259-2:7.2.1",),
    ),
    # ---- Pillar C: Governance & Trust (DAMA + ISO 5259-3, -5) ---------------
    MeasureDefinition(
        code="governance.owner",
        pillar="C",
        name_vi="Governance — Có owner",
        name_en="Owner assigned",
        description="Dataset có owner gắn + active",
        method="computed",
        unit="bool",
        tier_thresholds=BOOL_TIER_THRESHOLDS,
        compliance_tags=("iso_5259-5:5.2", "pdpd:art41"),
    ),
    MeasureDefinition(
        code="governance.lineage_completeness",
        pillar="C",
        name_vi="Governance — Hoàn chỉnh lineage thượng nguồn",
        name_en="Upstream lineage completeness",
        description="% upstream sources được khai báo lineage",
        method="computed",
        unit="percent",
        tier_thresholds=SCORE_TIER_THRESHOLDS,
        compliance_tags=("iso_5259-2:7.4", "iso_25012:traceability"),
    ),
    MeasureDefinition(
        code="governance.review_cadence",
        pillar="C",
        name_vi="Governance — Tuân thủ chu kỳ review",
        name_en="Review cadence compliance",
        description="Days since last review vs SLA per sensitivity level",
        method="computed",
        unit="days",
        tier_thresholds=DAYS_TIER_THRESHOLDS,
        compliance_tags=("iso_5259-3:6.3",),
    ),
    # ---- Pillar D: AI Risk Readiness (NIST AI RMF + EU AI Act + PDPD) -------
    MeasureDefinition(
        code="risk.privacy.pii_detected",
        pillar="D",
        name_vi="Privacy — Phát hiện PII",
        name_en="PII detection",
        description="Số columns chứa PII (phone/email/CMND/CCCD/...)",
        method="computed",
        unit="count",
        tier_thresholds={"5": 0, "3": 1, "1": 5},  # ngược: ít PII = tier cao
        is_hard_veto=True,
        veto_condition={"requires": "risk.privacy.consent"},
        compliance_tags=("pdpd:art20", "gdpr:art35", "nist_ai_rmf:privacy_enhanced"),
    ),
    MeasureDefinition(
        code="risk.security.access_control",
        pillar="D",
        name_vi="Security — Có RBAC enforced",
        name_en="Access control enforced",
        description="Dataset có RBAC enforced (qua catalog + source)",
        method="asserted",
        unit="bool",
        tier_thresholds=BOOL_TIER_THRESHOLDS,
        is_hard_veto=True,
        veto_condition={"applies_to_sensitivity": ["confidential", "restricted"]},
        compliance_tags=("pdpd:art27", "iso_27001:A.9.4", "nist_ai_rmf:secure_resilient"),
    ),
    MeasureDefinition(
        code="risk.privacy.consent",
        pillar="D",
        name_vi="Privacy — Có DPIA / consent legal basis",
        name_en="DPIA approved or consent recorded",
        description=(
            "Khi PII được phát hiện, phải có DPIA đã duyệt hoặc bằng chứng consent "
            "(GDPR Art.6 / PDPD Art.17). Lifts the pii_detected veto."
        ),
        method="asserted",
        unit="bool",
        tier_thresholds=BOOL_TIER_THRESHOLDS,
        compliance_tags=("pdpd:art17", "pdpd:art20", "gdpr:art6", "gdpr:art35"),
    ),
    # ---- Pillar E: ML Operational Fitness (ISO/IEC 5259-2 §8) ---------------
    MeasureDefinition(
        code="ml.volume_sufficiency",
        pillar="E",
        name_vi="ML — Đủ khối lượng dữ liệu",
        name_en="Volume sufficiency",
        description="Số rows ≥ ngưỡng tối thiểu cho task type khai báo",
        method="computed",
        unit="bool",
        tier_thresholds=BOOL_TIER_THRESHOLDS,
        compliance_tags=("iso_5259-2:8.2",),
    ),
    MeasureDefinition(
        code="ml.reproducibility",
        pillar="E",
        name_vi="ML — Khả năng tái lập",
        name_en="Reproducibility",
        description="Dataset có snapshot/version có thể reload",
        method="computed",
        unit="bool",
        tier_thresholds=BOOL_TIER_THRESHOLDS,
        compliance_tags=("iso_5259-2:8.5", "eu_ai_act:art10.4"),
    ),
    MeasureDefinition(
        code="ml.drift.feature",
        pillar="E",
        name_vi="ML — Feature drift so với baseline",
        name_en="Feature drift vs baseline (PSI)",
        description=(
            "PSI giữa snapshot hiện tại và baseline. <0.1 ổn định, "
            "0.1-0.25 drift nhẹ, ≥0.25 drift nghiêm trọng."
        ),
        method="computed",
        unit="psi",
        # Lower PSI = better. Inverse mapping handled in compute fn.
        tier_thresholds={"5": 0.05, "4": 0.10, "3": 0.20, "2": 0.30, "1": 0.50},
        compliance_tags=("iso_5259-2:8.4", "nist_ai_rmf:valid_reliable"),
    ),
    MeasureDefinition(
        code="ml.balance",
        pillar="E",
        name_vi="ML — Cân bằng phân phối lớp",
        name_en="Class distribution balance",
        description=(
            "Entropy chuẩn hoá của phân phối nhãn target. 1.0 = cân bằng tuyệt đối, "
            "<0.5 = lệch nghiêm trọng có thể gây bias."
        ),
        method="computed",
        unit="entropy_normalized",
        tier_thresholds={"1": 0.30, "2": 0.50, "3": 0.70, "4": 0.85, "5": 0.95},
        compliance_tags=("iso_5259-2:8.3", "nist_ai_rmf:fairness"),
    ),
)


# -----------------------------------------------------------------------------
# Profile definitions — pillar weights + measure weights per use-case
# -----------------------------------------------------------------------------

@dataclass(frozen=True)
class ProfileDefinition:
    code: str
    name: str
    description: str
    pillar_weights: dict[str, float]  # must sum to 1.0
    measure_weights: dict[str, float]  # default 1.0; only measures with non-default appear
    is_default: bool = False


ESSENTIAL_PROFILES: tuple[ProfileDefinition, ...] = (
    ProfileDefinition(
        code="ml_training",
        name="ML Training",
        description="Train production ML model — high focus on data quality, risk, ML fitness",
        pillar_weights={"A": 0.30, "B": 0.10, "C": 0.15, "D": 0.25, "E": 0.20},
        measure_weights={
            "completeness.record": 1.5,
            "uniqueness.pk": 1.5,
            "risk.privacy.pii_detected": 2.0,
            "ml.volume_sufficiency": 1.5,
        },
    ),
    ProfileDefinition(
        code="ml_inference",
        name="ML Inference",
        description="Online inference / feature store — quality + risk critical, ML fitness lighter",
        pillar_weights={"A": 0.35, "B": 0.10, "C": 0.15, "D": 0.30, "E": 0.10},
        measure_weights={
            "currentness.freshness": 2.0,
            "risk.privacy.pii_detected": 2.0,
            "risk.security.access_control": 1.5,
        },
    ),
    ProfileDefinition(
        code="analytics_bi",
        name="Analytics & BI",
        description="Dashboards, reports — documentation + governance more important than ML fitness",
        pillar_weights={"A": 0.30, "B": 0.30, "C": 0.25, "D": 0.10, "E": 0.05},
        measure_weights={
            "understandable.business_desc": 1.5,
            "understandable.column_docs": 1.5,
            "governance.lineage_completeness": 1.5,
        },
        is_default=True,  # safe default for any dataset
    ),
    ProfileDefinition(
        code="exploration",
        name="Exploration / Sandbox",
        description="Ad-hoc EDA — minimal bar, mostly findability + basic governance",
        pillar_weights={"A": 0.15, "B": 0.40, "C": 0.30, "D": 0.10, "E": 0.05},
        measure_weights={
            "findable.identifier": 1.5,
            "findable.indexed": 1.5,
        },
    ),
)


# -----------------------------------------------------------------------------
# Public API
# -----------------------------------------------------------------------------


def all_measures() -> tuple[MeasureDefinition, ...]:
    """Return all registered measures (Phase 0: 15 essentials)."""
    return ESSENTIAL_MEASURES


def all_profiles() -> tuple[ProfileDefinition, ...]:
    """Return all registered profiles (Phase 0: 4 essentials)."""
    return ESSENTIAL_PROFILES


def get_measure(code: str) -> MeasureDefinition:
    for m in ESSENTIAL_MEASURES:
        if m.code == code:
            return m
    raise KeyError(f"Measure not found: {code}")


def get_profile(code: str) -> ProfileDefinition:
    for p in ESSENTIAL_PROFILES:
        if p.code == code:
            return p
    raise KeyError(f"Profile not found: {code}")


def measures_by_pillar() -> dict[str, list[MeasureDefinition]]:
    out: dict[str, list[MeasureDefinition]] = {p: [] for p in "ABCDE"}
    for m in ESSENTIAL_MEASURES:
        out[m.pillar].append(m)
    return out
