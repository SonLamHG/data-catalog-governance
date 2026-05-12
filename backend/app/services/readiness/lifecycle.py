"""Lifecycle state machine for readiness assessments.

States (matches readiness_assessments_v2.state CHECK constraint):
    (computed) → reviewing → certified → expired (terminal, UI nudges re-assess)
                      ↘
                   rejected → (re-assess creates new reviewing row)

Phase 2+: every new assessment row is persisted directly at `reviewing` —
assess_service skips `computed` so the Approve/Reject gate is visible
immediately. `computed` remains in the enum as a recovery state for
interrupted assess runs and as a re_assess fallback.

From `reviewing`:
- DQO/Steward → certified (must satisfy cert_authority rules).
- DQO can reject; rejected datasets are surfaced for re-assessment.
- `rejected → reviewing` is allowed when the issue was metadata-only and
  the AI scores still stand.
- SLA cron transitions certified → expired after `expires_at`;
  `expired → reviewing` is a fast-path re-certification when the
  underlying measures still pass.
- `re_assess` creates a NEW assessment row (at `reviewing`) rather than
  transitioning the existing one.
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
    "computed": {"reviewing", "rejected"},
    "reviewing": {"certified", "rejected"},
    "certified": {"expired", "rejected"},
    "rejected": {"computed", "reviewing"},  # reviewing = metadata-only fix shortcut
    "expired": {"reviewing"},  # fast-path re-cert when measures still pass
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
