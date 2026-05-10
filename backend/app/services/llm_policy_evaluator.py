"""LLM-based policy evaluator prototype.

Given a dataset context, ask the LLM to assess policy violations and return
structured list of violations. This is optional and used only when OPENAI_API_KEY
is configured.
"""
from __future__ import annotations

import logging
from typing import List

from sqlalchemy.orm import Session

from app.ai.clients.openai_client import call_structured
from app.core.config import settings
from app.models.dataset import Dataset
from app.models.sensitivity import SensitivityClassification
from app.models.readiness import ReadinessAssessment
from app.models.lineage import LineageEdge

log = logging.getLogger(__name__)


def evaluate_dataset_with_llm(db: Session, dataset_id: int, window: str | None = None) -> List[dict]:
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise ValueError(f"Dataset {dataset_id} not found")

    latest_sens = (
        db.query(SensitivityClassification)
        .filter(SensitivityClassification.dataset_id == dataset_id)
        .order_by(SensitivityClassification.classified_at.desc())
        .first()
    )
    latest_read = (
        db.query(ReadinessAssessment)
        .filter(ReadinessAssessment.dataset_id == dataset_id)
        .order_by(ReadinessAssessment.assessed_at.desc())
        .first()
    )
    lineage_count = (
        db.query(LineageEdge).filter(LineageEdge.target_dataset_id == dataset_id).count()
    )

    # Build simple prompt describing the dataset state
    user_prompt = (
        f"Dataset: {dataset.name}\n"
        f"Owner: {dataset.owner_id}\n"
        f"Status: {dataset.status}\n"
        f"Sensitivity: {getattr(latest_sens, 'label', None)}\n"
        f"Sensitivity_review_status: {getattr(latest_sens, 'review_status', None)}\n"
        f"Readiness: {getattr(latest_read, 'level', None)}\n"
        f"Last_scanned_at: {dataset.last_scanned_at}\n"
        f"Lineage_count: {lineage_count}\n"
        f"Business_description: {dataset.business_description or ''}\n"
        "Return a JSON object {\"violations\": [ {\"violation_type\": str, \"severity\": str, \"message\": str} ] }"
    )

    json_schema = {
        "type": "object",
        "properties": {
            "violations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "violation_type": {"type": "string"},
                        "severity": {"type": "string"},
                        "message": {"type": "string"},
                    },
                    "required": ["violation_type", "severity", "message"],
                },
            }
        },
        "required": ["violations"],
    }

    try:
        # window parameter can be used to scope the LLM's evaluation (not yet enforced)
        if window:
            user_prompt = f"Evaluation window: {window}\n" + user_prompt

        resp = call_structured(
            system_prompt="You are a governance assistant that inspects dataset metadata and reports policy violations.",
            user_prompt=user_prompt,
            json_schema=json_schema,
            model="gpt-4o",
            temperature=0.0,
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_API_BASE_URL,
        )
    except Exception as e:
        log.exception("LLM policy evaluation failed: %s", e)
        raise

    return resp.get("violations", [])
