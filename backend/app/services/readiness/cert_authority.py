"""Certification authority rules engine.

Implements ADR Q5 — tiered authority + sensitivity gate.

Matrix (target_tier × sensitivity → required_role):
  | tier 1-2 | public/internal      | data_steward                  |
  | tier 1-2 | confidential/restricted | data_steward + dqo (cosign) |
  | tier 3-4 | any                  | dqo                           |
  | tier 5   | any                  | dqo + executive (cosign)      |

The engine answers: can this user, alone, certify this assessment to this tier?
For co-sign cases the API layer accepts a primary cert from one role and
records the other party's signature (out of scope for Phase 2 single-actor).

Phase 2 implements the SINGLE-actor matrix. Cosign workflow is Phase 3+.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from app.models.dataset import Dataset
from app.models.user import User


_HIGH_SENSITIVITY = {"confidential", "restricted"}
_EXECUTIVE_ROLE = "admin"  # treat platform admin as executive proxy until org adds a CTO/CDO role


@dataclass(frozen=True)
class CertEligibility:
    allowed: bool
    reason: str  # human-readable explanation
    required_roles: tuple[str, ...]  # roles that would satisfy this case


def _user_roles(user: User) -> set[str]:
    return {r.name for r in user.roles}


def evaluate(
    user: User,
    dataset: Dataset,
    target_tier: int,
) -> CertEligibility:
    """Decide if `user` may certify `dataset` to `target_tier`."""
    if not 1 <= target_tier <= 5:
        return CertEligibility(
            allowed=False,
            reason=f"Invalid target tier {target_tier} (must be 1-5)",
            required_roles=(),
        )

    sens = (dataset.sensitivity_level or "").lower()
    high_sens = sens in _HIGH_SENSITIVITY
    roles = _user_roles(user)

    # Tier 5: requires DQO AND executive (cosign). Single actor must hold both.
    if target_tier == 5:
        required = ("dqo", _EXECUTIVE_ROLE)
        if "dqo" in roles and _EXECUTIVE_ROLE in roles:
            return CertEligibility(
                allowed=True,
                reason="Tier 5: user holds both DQO and Executive role",
                required_roles=required,
            )
        return CertEligibility(
            allowed=False,
            reason="Tier 5 requires DQO + Executive cosign (single-actor must hold both)",
            required_roles=required,
        )

    # Tier 3-4: DQO required.
    if target_tier >= 3:
        required = ("dqo",)
        if "dqo" in roles:
            return CertEligibility(
                allowed=True,
                reason=f"Tier {target_tier}: DQO required, user holds DQO",
                required_roles=required,
            )
        return CertEligibility(
            allowed=False,
            reason=f"Tier {target_tier} requires DQO role",
            required_roles=required,
        )

    # Tier 1-2: depends on sensitivity.
    if high_sens:
        # Cosign required: must hold both data_steward + dqo as single actor.
        required = ("data_steward", "dqo")
        if "data_steward" in roles and "dqo" in roles:
            return CertEligibility(
                allowed=True,
                reason=(
                    f"Tier {target_tier} on {sens}: needs Steward + DQO cosign — "
                    "user holds both"
                ),
                required_roles=required,
            )
        return CertEligibility(
            allowed=False,
            reason=(
                f"Tier {target_tier} on {sens} requires Steward + DQO cosign "
                "(single-actor must hold both roles)"
            ),
            required_roles=required,
        )

    # Tier 1-2 + public/internal: steward suffices.
    required = ("data_steward",)
    if "data_steward" in roles or "admin" in roles:
        return CertEligibility(
            allowed=True,
            reason=f"Tier {target_tier} on {sens or 'unclassified'}: steward suffices",
            required_roles=required,
        )
    return CertEligibility(
        allowed=False,
        reason=f"Tier {target_tier} requires data_steward role",
        required_roles=required,
    )


# --- Expiry policy --------------------------------------------------------

# Days a certification stays valid by sensitivity (ADR Q5).
EXPIRY_DAYS_BY_SENSITIVITY: dict[str, int] = {
    "public": 365,
    "internal": 180,
    "confidential": 90,
    "restricted": 30,
}
DEFAULT_EXPIRY_DAYS = 180


def expiry_days_for(sensitivity: str | None) -> int:
    return EXPIRY_DAYS_BY_SENSITIVITY.get((sensitivity or "").lower(), DEFAULT_EXPIRY_DAYS)
