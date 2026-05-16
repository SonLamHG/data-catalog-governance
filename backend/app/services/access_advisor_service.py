"""AI advisor for sensitive-data access requests.

ADVISORY ONLY — emits a recommendation + reasoning that the FE renders
next to the steward's Approve/Reject buttons. Never decides on its own,
never writes to AccessRequest. The decision endpoint is unchanged.

Inputs considered:
  - Requester role + recent reject history for the same dataset
  - Dataset sensitivity level + readiness tier
  - Business justification fields on the request (reason, intended_use, urgency)

LLM path is used when OPENAI_API_KEY is configured; otherwise we fall
back to a deterministic rules-based heuristic so the UI always shows a
hint instead of a spinner-of-doom.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.ai.clients.openai_client import call_structured
from app.core.config import settings
from app.models.access_request import AccessRequest
from app.models.dataset import Dataset
from app.models.user import User

log = logging.getLogger(__name__)

ADVISOR_MODEL = "gpt-4o-mini"
ADVISOR_PROMPT_VERSION = "access-advisor-v1"

# Sensitivity ordering, lowest → highest. Used by the fallback path.
_SENSITIVITY_RANK = {
    "public": 0,
    "internal": 1,
    "confidential": 2,
    "restricted": 3,
}

ADVISOR_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "recommendation": {
            "type": "string",
            "enum": ["approve", "reject", "review"],
        },
        "confidence": {"type": "number"},
        "reasoning": {"type": "string"},
    },
    "required": ["recommendation", "confidence", "reasoning"],
    "additionalProperties": False,
}


def _load_system_prompt() -> str:
    p = Path(__file__).parent.parent / "prompts" / "access_advisor" / "system_v1.txt"
    return p.read_text(encoding="utf-8")


def _gather_signals(db: Session, request: AccessRequest) -> dict[str, Any]:
    """Pull the context the advisor needs from the DB.

    Kept separate from the LLM call so the fallback path can reuse it
    without paying for an LLM trip.
    """
    dataset = db.get(Dataset, request.dataset_id)
    requester = db.get(User, request.requester_id)

    requester_roles = (
        [r.name for r in requester.roles] if requester and requester.roles else []
    )

    # Did this requester get rejected on the same dataset recently?
    recent_rejects = (
        db.query(AccessRequest)
        .filter(
            and_(
                AccessRequest.dataset_id == request.dataset_id,
                AccessRequest.requester_id == request.requester_id,
                AccessRequest.status == "rejected",
                AccessRequest.id != request.id,
            )
        )
        .count()
    )

    return {
        "dataset": {
            "name": dataset.name if dataset else None,
            "sensitivity_level": dataset.sensitivity_level if dataset else None,
            "readiness_level": dataset.readiness_level if dataset else None,
        },
        "requester": {
            "email": requester.email if requester else None,
            "roles": requester_roles,
        },
        "request": {
            "reason": request.reason,
            "intended_use": request.intended_use,
            "urgency": request.urgency,
        },
        "history": {
            "prior_rejects_same_dataset": recent_rejects,
        },
    }


def _fallback_recommendation(signals: dict[str, Any]) -> dict[str, Any]:
    """Deterministic recommendation when LLM is unavailable.

    Rules (in order — first match wins):
      1. Restricted + viewer + no prior approval → "review" (steward must look)
      2. Restricted + any role + prior reject → "reject" with caution note
      3. Public → "approve"
      4. Internal + any role + reasonable justification length → "approve"
      5. Confidential + admin/steward → "approve"
      6. Anything else → "review"
    """
    ds = signals.get("dataset", {})
    req = signals.get("request", {})
    requester = signals.get("requester", {})
    history = signals.get("history", {})

    sensitivity = (ds.get("sensitivity_level") or "internal").lower()
    rank = _SENSITIVITY_RANK.get(sensitivity, 1)
    roles = set(requester.get("roles") or [])
    is_privileged = bool(roles & {"admin", "data_steward"})
    justification_len = len((req.get("reason") or "") + (req.get("intended_use") or ""))
    prior_rejects = int(history.get("prior_rejects_same_dataset") or 0)

    if rank == 3 and prior_rejects > 0:
        return {
            "recommendation": "reject",
            "confidence": 0.75,
            "reasoning": (
                f"Dataset restricted và requester đã từng bị từ chối {prior_rejects} lần "
                "cho dataset này. Khuyên từ chối trừ khi business justification đã thay đổi rõ rệt."
            ),
            "source": "fallback",
        }
    if rank == 3:
        return {
            "recommendation": "review",
            "confidence": 0.6,
            "reasoning": (
                "Dataset ở mức restricted — luôn cần steward review trực tiếp, "
                "không nên auto-decide kể cả khi requester là privileged role."
            ),
            "source": "fallback",
        }
    if rank == 0:
        return {
            "recommendation": "approve",
            "confidence": 0.85,
            "reasoning": "Dataset public — không có rủi ro privacy đáng kể.",
            "source": "fallback",
        }
    if rank == 1 and justification_len >= 20:
        return {
            "recommendation": "approve",
            "confidence": 0.7,
            "reasoning": (
                "Dataset internal và requester có business justification đủ dài. "
                "Mức nhạy cảm thấp, có thể duyệt nhanh."
            ),
            "source": "fallback",
        }
    if rank == 2 and is_privileged:
        return {
            "recommendation": "approve",
            "confidence": 0.65,
            "reasoning": (
                "Dataset confidential nhưng requester có role admin/data_steward. "
                "Vai trò công việc thường yêu cầu access này."
            ),
            "source": "fallback",
        }
    return {
        "recommendation": "review",
        "confidence": 0.5,
        "reasoning": (
            "Tín hiệu chưa đủ rõ để gợi ý dứt khoát. Khuyên steward xem trực tiếp "
            "business justification và lịch sử requester trước khi quyết."
        ),
        "source": "fallback",
    }


def _build_user_prompt(signals: dict[str, Any]) -> str:
    return (
        "Hay danh gia yeu cau truy cap sau:\n\n"
        f"{json.dumps(signals, ensure_ascii=False, default=str, indent=2)}\n\n"
        "Tra ve recommendation, confidence, reasoning theo JSON schema."
    )


def recommend(db: Session, request_id: int) -> dict[str, Any]:
    """Build a recommendation for the given access request.

    Returns a dict matching the AccessRecommendation schema (including
    `signals` field). Always returns something — `source` is 'llm' or
    'fallback' so the FE can label the suggestion.
    """
    req = db.get(AccessRequest, request_id)
    if req is None:
        raise ValueError(f"Access request {request_id} not found")

    signals = _gather_signals(db, req)

    if not settings.OPENAI_API_KEY:
        out = _fallback_recommendation(signals)
        out["signals"] = signals
        return out

    try:
        t0 = time.perf_counter()
        result, usage = call_structured(
            system_prompt=_load_system_prompt(),
            user_prompt=_build_user_prompt(signals),
            json_schema=ADVISOR_JSON_SCHEMA,
            schema_name="access_recommendation",
            model=ADVISOR_MODEL,
            temperature=0.2,
            include_usage=True,
        )
        duration_ms = (time.perf_counter() - t0) * 1000

        try:
            from app.repositories.ai_usage_repo import create_log

            create_log(
                db,
                operation_type="access_advisor",
                model_name=ADVISOR_MODEL,
                prompt_tokens=usage["prompt_tokens"],
                completion_tokens=usage["completion_tokens"],
                total_tokens=usage["total_tokens"],
                cost_usd=usage["cost_usd"],
                dataset_id=req.dataset_id,
                duration_ms=round(duration_ms, 2),
            )
        except Exception:
            pass  # usage logging is best-effort

        # Clamp confidence to 0-1 (LLM occasionally returns 1.05 etc.)
        conf = float(result.get("confidence", 0.5))
        result["confidence"] = max(0.0, min(1.0, conf))
        result["source"] = "llm"
        result["signals"] = signals
        return result
    except Exception as exc:
        log.warning("LLM advisor failed (%s) — falling back to heuristic", exc)
        out = _fallback_recommendation(signals)
        out["signals"] = signals
        return out
