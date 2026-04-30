"""Compliance mapping engine.

Decouples measures from specific frameworks via the `compliance_tags`
field on each measure (e.g. ['pdpd:art20', 'gdpr:art35']).

Given a framework prefix (`pdpd`, `gdpr`, `iso_5259`, `nist_ai_rmf`,
`pci_dss`), returns a per-control summary:
  - control_id (e.g. "pdpd:art20")
  - control_name (Vietnamese label, hard-coded for now)
  - status: conforms | partial | gap | not_applicable
  - measures (list of measure code + tier + score)

A control:
  - `conforms` if all mapped measures pass tier ≥ 3
  - `partial`  if any mapped measure passes tier ≥ 2
  - `gap`      if all mapped measures tier < 2
  - `not_applicable` if no measures map to the control (shouldn't happen)
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy.orm import Session, joinedload

from app.models.readiness_v2 import (
    ReadinessAssessmentV2,
    ReadinessMeasure,
    ReadinessMeasureResult,
)


# --- Static framework metadata -------------------------------------------
# Hard-coded labels for known controls. Unknown controls fall back to ID only.

CONTROL_LABELS: dict[str, str] = {
    # Vietnam PDPD (Decree 13/2023)
    "pdpd:art2.5": "Định nghĩa dữ liệu cá nhân",
    "pdpd:art17": "Cơ sở pháp lý xử lý dữ liệu",
    "pdpd:art20": "Đánh giá tác động (DPIA) bắt buộc",
    "pdpd:art27": "Bảo mật dữ liệu",
    "pdpd:art41": "Trách nhiệm của bên kiểm soát dữ liệu",
    # GDPR
    "gdpr:art4": "Định nghĩa dữ liệu cá nhân",
    "gdpr:art5": "Nguyên tắc xử lý dữ liệu",
    "gdpr:art6": "Lawful basis for processing",
    "gdpr:art35": "Data Protection Impact Assessment",
    # ISO/IEC 5259
    "iso_5259-2:6.3.1": "Record completeness",
    "iso_5259-2:6.3.2": "Attribute completeness",
    "iso_5259-2:6.5": "Currentness",
    "iso_5259-2:6.7.1": "Primary key uniqueness",
    "iso_5259-2:7.1": "Findability — identifier",
    "iso_5259-2:7.2": "Understandability — semantic",
    "iso_5259-2:7.2.1": "Understandability — column docs",
    "iso_5259-2:7.4": "Traceability",
    "iso_5259-2:8.2": "ML volume sufficiency",
    "iso_5259-2:8.5": "ML reproducibility",
    "iso_5259-3:6.3": "Quality review cadence",
    "iso_5259-5:5.2": "Data ownership",
    # ISO/IEC 25012
    "iso_25012:completeness": "Data completeness characteristic",
    "iso_25012:traceability": "Data traceability characteristic",
    # NIST AI RMF
    "nist_ai_rmf:privacy_enhanced": "Privacy-enhanced",
    "nist_ai_rmf:secure_resilient": "Secure & resilient",
    # PCI-DSS
    "pci_dss:3.4": "Render PAN unreadable",
    # ISO 27001
    "iso_27001:A.9.4": "Access control to systems",
    # FAIR
    "fair:F1": "Findable — globally unique persistent identifier",
    "fair:F2": "Findable — described with rich metadata",
    "fair:R1": "Reusable — clearly described attributes",
    # EU AI Act
    "eu_ai_act:art10.4": "Data governance — reproducibility",
}


@dataclass(frozen=True)
class ControlStatus:
    control_id: str
    control_name: str
    status: str  # conforms | partial | gap | not_applicable
    measures: list[dict]  # {code, tier, score}

    def as_dict(self) -> dict:
        return {
            "control_id": self.control_id,
            "control_name": self.control_name,
            "status": self.status,
            "measures": self.measures,
        }


@dataclass(frozen=True)
class ComplianceReport:
    framework: str
    overall_status: str  # conforms | partial | non_compliant | not_applicable
    controls: list[ControlStatus]

    def as_dict(self) -> dict:
        return {
            "framework": self.framework,
            "overall_status": self.overall_status,
            "controls": [c.as_dict() for c in self.controls],
            "control_count": len(self.controls),
            "summary": {
                "conforms": sum(1 for c in self.controls if c.status == "conforms"),
                "partial": sum(1 for c in self.controls if c.status == "partial"),
                "gap": sum(1 for c in self.controls if c.status == "gap"),
            },
        }


def _measure_status(tier: int) -> str:
    if tier >= 3:
        return "conforms"
    if tier >= 2:
        return "partial"
    return "gap"


def _control_status(measure_statuses: list[str]) -> str:
    if not measure_statuses:
        return "not_applicable"
    if all(s == "conforms" for s in measure_statuses):
        return "conforms"
    if any(s in ("conforms", "partial") for s in measure_statuses):
        return "partial"
    return "gap"


def generate_for_assessment(
    db: Session,
    assessment_id: int,
    framework_prefix: str,
) -> ComplianceReport:
    """Build a compliance report for a specific assessment + framework."""
    assessment = (
        db.query(ReadinessAssessmentV2)
        .options(
            joinedload(ReadinessAssessmentV2.measure_results)
            .joinedload(ReadinessMeasureResult.measure)
        )
        .filter_by(id=assessment_id)
        .one_or_none()
    )
    if assessment is None:
        raise ValueError(f"Assessment {assessment_id} not found")

    # Pull control_id → list of (measure_code, tier, score)
    # Tags can be either `framework:control` (e.g. `pdpd:art20`) OR
    # `framework-part:control` (e.g. `iso_5259-2:6.3.1` where the standard has
    # multiple parts). Match either shape against the framework_prefix.
    by_control: dict[str, list[dict]] = defaultdict(list)
    for r in assessment.measure_results:
        tags = r.measure.compliance_tags or []
        for tag in tags:
            ns = tag.split(":", 1)[0]               # 'iso_5259-2'
            ns_root = ns.split("-", 1)[0]            # 'iso_5259'
            if ns != framework_prefix and ns_root != framework_prefix:
                continue
            by_control[tag].append(
                {
                    "code": r.measure.code,
                    "tier": r.tier,
                    "score": float(r.score),
                    "status": _measure_status(r.tier),
                }
            )

    if not by_control:
        return ComplianceReport(
            framework=framework_prefix,
            overall_status="not_applicable",
            controls=[],
        )

    controls = []
    for cid in sorted(by_control.keys()):
        ms = by_control[cid]
        statuses = [m["status"] for m in ms]
        controls.append(
            ControlStatus(
                control_id=cid,
                control_name=CONTROL_LABELS.get(cid, cid),
                status=_control_status(statuses),
                measures=ms,
            )
        )

    overall = _overall_status([c.status for c in controls])
    return ComplianceReport(
        framework=framework_prefix,
        overall_status=overall,
        controls=controls,
    )


def _overall_status(control_statuses: list[str]) -> str:
    if not control_statuses:
        return "not_applicable"
    if all(s == "conforms" for s in control_statuses):
        return "conforms"
    if any(s == "gap" for s in control_statuses):
        # If any control is a hard gap → non_compliant
        if all(s == "gap" for s in control_statuses):
            return "non_compliant"
        return "partial"
    return "partial"


def list_supported_frameworks() -> list[dict]:
    """Distinct framework prefixes registered via measure compliance_tags."""
    return [
        {"code": "pdpd", "name": "Vietnam PDPD (Decree 13/2023)"},
        {"code": "gdpr", "name": "EU GDPR"},
        {"code": "iso_5259", "name": "ISO/IEC 5259 (AI Data Quality)"},
        {"code": "iso_25012", "name": "ISO/IEC 25012 (Data Quality Model)"},
        {"code": "iso_27001", "name": "ISO/IEC 27001 (Information Security)"},
        {"code": "nist_ai_rmf", "name": "NIST AI Risk Management Framework"},
        {"code": "fair", "name": "FAIR Principles"},
        {"code": "pci_dss", "name": "PCI-DSS"},
        {"code": "eu_ai_act", "name": "EU AI Act"},
    ]
