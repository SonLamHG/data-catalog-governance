"""SLA monitor — find expired certifications, transition + create violations.

Designed to be callable from:
  - HTTP endpoint (manual trigger by admin)
  - Cron job (Phase 4 will add Celery beat)

Idempotent: running twice on same expired cert produces one violation only.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.governance import PolicyViolation
from app.models.readiness_v2 import ReadinessAssessmentV2
from app.services.readiness.lifecycle import can_transition

log = logging.getLogger(__name__)


VIOLATION_TYPE = "readiness_certification_expired"


@dataclass
class SlaRunResult:
    expired_count: int = 0
    violations_created: int = 0
    skipped_already_expired: int = 0
    expired_assessment_ids: list[int] = field(default_factory=list)


def run(db: Session) -> SlaRunResult:
    """Scan certified-or-in_use assessments past their expires_at; transition them."""
    now = datetime.now(timezone.utc)
    candidates = (
        db.query(ReadinessAssessmentV2)
        .filter(
            ReadinessAssessmentV2.expires_at != None,  # noqa: E711
            ReadinessAssessmentV2.expires_at < now,
            ReadinessAssessmentV2.state.in_(("certified", "in_use")),
        )
        .all()
    )

    result = SlaRunResult()
    for a in candidates:
        if not can_transition(a.state, "expired"):
            result.skipped_already_expired += 1
            continue
        a.state = "expired"
        result.expired_count += 1
        result.expired_assessment_ids.append(a.id)

        # Idempotency: don't create duplicate violation for same assessment.
        existing = (
            db.query(PolicyViolation)
            .filter(
                PolicyViolation.dataset_id == a.dataset_id,
                PolicyViolation.violation_type == VIOLATION_TYPE,
                PolicyViolation.status == "open",
            )
            .first()
        )
        if existing is None:
            db.add(
                PolicyViolation(
                    dataset_id=a.dataset_id,
                    violation_type=VIOLATION_TYPE,
                    severity="medium",
                    message=(
                        f"Readiness certification expired on "
                        f"{a.expires_at.isoformat()}. Re-certify required."
                    ),
                    status="open",
                )
            )
            result.violations_created += 1

    db.flush()
    log.info(
        "SLA run: expired=%d, violations_created=%d, skipped=%d",
        result.expired_count,
        result.violations_created,
        result.skipped_already_expired,
    )
    return result
