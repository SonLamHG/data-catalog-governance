"""Lifecycle state machine for readiness assessments.

States (matches readiness_assessments_v2.state CHECK constraint):
    computed → reviewed → certified → expired (terminal, UI nudges re-assess)
                  ↑  ↘
              rejected → computed (force re-AI)

`computed` is the initial state for any new assessment row created by
assess_service. From there:
- Steward → reviewed (validates the AI-produced scores).
- DQO/Steward → certified (must satisfy cert_authority rules).
- DQO can reject; rejected → computed forces a fresh AI rescan, but
  rejected → reviewed is allowed when the issue was metadata-only and
  the AI scores still stand.
- SLA cron transitions certified → expired after the certificate's
  expires_at; expired → reviewed is a fast-path re-certification when the
  underlying measures still pass.
- `re_assess` is a separate action that creates a NEW assessment row in
  `computed` rather than transitioning an existing one.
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
# Re-assess is a separate action that creates a fresh row in `computed`.
_ALLOWED: dict[str, set[str]] = {
    "computed": {"reviewed", "rejected"},
    "reviewed": {"certified", "rejected"},
    "certified": {"expired", "rejected"},
    "rejected": {"computed", "reviewed"},  # reviewed = metadata-only fix shortcut
    "expired": {"reviewed"},  # fast-path re-cert when measures still pass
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
