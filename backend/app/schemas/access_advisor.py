"""Schemas for the AI access-request advisor.

Advisory only: the steward sees a recommendation + reasoning beside the
Approve/Reject buttons. Never pre-fills the action or short-circuits the
decision — this is a hint, not a verdict.
"""
from pydantic import BaseModel, Field


class AccessRecommendation(BaseModel):
    recommendation: str = Field(
        ...,
        description="'approve' | 'reject' | 'review' — 'review' = AI is unsure, steward decides without hint",
    )
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasoning: str = Field(..., description="2-3 sentence Vietnamese justification")
    # Surfaced to the UI so users can tell whether to trust the suggestion.
    source: str = Field(..., description="'llm' when OpenAI ran, 'fallback' for the deterministic heuristic")
    # Echo back the inputs the advisor considered. Helps debugging and lets
    # the FE show "what the AI saw" without re-fetching.
    signals: dict = Field(default_factory=dict)
