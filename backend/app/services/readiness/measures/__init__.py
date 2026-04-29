"""Measure compute implementations.

Each module exposes one or more functions matching the `MeasureCompute`
protocol from app.services.readiness.measure_registry.

The aggregator/orchestrator looks up implementations via `COMPUTE_FNS` map.
"""
from app.services.readiness.measures.documentation import findable, understandable
from app.services.readiness.measures.governance import (
    lineage as gov_lineage,
    owner as gov_owner,
    review_cadence as gov_review,
)
from app.services.readiness.measures.quality import (
    completeness,
    currentness,
    uniqueness,
)
from app.services.readiness.measures.risk import (
    privacy as risk_privacy,
    security as risk_security,
)

# Single source of truth for compute fn lookup.
# Code → callable(dataset, source, db, ctx) -> MeasureResult
COMPUTE_FNS = {
    # Pillar A
    "completeness.record": completeness.compute_record,
    "completeness.attribute": completeness.compute_attribute,
    "uniqueness.pk": uniqueness.compute_pk,
    "currentness.freshness": currentness.compute_freshness,
    # Pillar B (metadata-only — no source needed)
    "findable.identifier": findable.compute_identifier,
    "findable.indexed": findable.compute_indexed,
    "understandable.business_desc": understandable.compute_business_desc,
    "understandable.column_docs": understandable.compute_column_docs,
    # Pillar C (governance)
    "governance.owner": gov_owner.compute_owner,
    "governance.lineage_completeness": gov_lineage.compute_lineage_completeness,
    "governance.review_cadence": gov_review.compute_review_cadence,
    # Pillar D (risk)
    "risk.privacy.pii_detected": risk_privacy.compute_pii_detected,
    "risk.privacy.consent": risk_privacy.compute_consent,
    "risk.security.access_control": risk_security.compute_access_control,
}

__all__ = ["COMPUTE_FNS"]
