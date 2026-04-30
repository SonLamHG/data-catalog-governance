"""Lifecycle state machine for readiness assessments.

States (matches readiness_assessments_v2.state CHECK constraint):
    draft → computed → reviewed → certified ⇄ in_use
                              ↘ rejected
       ↑                                     ↓
       └────────── re_assess ────────────────┘
                                             ↓
                                         expired (auto by SLA cron)
                                             ↓
                                       re_certify_required

`computed` is the initial state for any new assessment row created by
assess_service. From there:
- Steward → reviewed (validates the AI-produced scores).
- DQO/Steward → certified (must satisfy cert_authority rules).
- DQO can reject (sends back for re-assess).
- SLA cron transitions certified → expired after the certificate's expires_at.
- expired → re_certify_required (informational; UI nudges re-assess).
- Any state → reassess back to a fresh `computed` (creates new row).
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.readiness_v2 import ReadinessAssessmentV2
from app.models.user import User
from app.services import audit_service


class StateTransitionError(Exception):
    """Raised when a state transition is not allowed."""


# Allowed transitions: from_state → set of valid to_states.
# `None` source means "any state" (used for re_assess which always creates new row).
_ALLOWED: dict[str, set[str]] = {
    "draft": {"computed"},
    "computed": {"reviewed", "rejected"},
    "reviewed": {"certified", "rejected"},
    "certified": {"in_use", "expired", "rejected"},
    "in_use": {"expired", "rejected"},
    "rejected": {"computed"},  # back to start
    "expired": {"re_certify_required"},
    "re_certify_required": set(),  # terminal until new assessment
}


@dataclass(frozen=True)
class TransitionResult:
    assessment_id: int
    from_state: str
    to_state: str


def can_transition(from_state: str, to_state: str) -> bool:
    return to_state in _ALLOWED.get(from_state, set())


def allowed_transitions_for(state: str) -> list[str]:
    return sorted(_ALLOWED.get(state, set()))


def transition(
    db: Session,
    assessment: ReadinessAssessmentV2,
    to_state: str,
    *,
    actor: User,
    reason: str | None = None,
) -> TransitionResult:
    """Apply a state transition. Logs audit entry. Caller commits.

    Raises StateTransitionError if the transition isn't allowed.
    """
    from_state = assessment.state
    if not can_transition(from_state, to_state):
        raise StateTransitionError(
            f"Transition {from_state!r} → {to_state!r} not allowed. "
            f"Allowed from {from_state!r}: {allowed_transitions_for(from_state) or 'none (terminal)'}"
        )

    assessment.state = to_state

    audit_service.log(
        db,
        actor_id=actor.id,
        action=f"readiness_v2_transition.{to_state}",
        entity_type="readiness_assessment_v2",
        entity_id=assessment.id,
        payload={"from": from_state, "to": to_state, "reason": reason},
    )

    return TransitionResult(
        assessment_id=assessment.id,
        from_state=from_state,
        to_state=to_state,
    )
