"""CLI to run LLM policy evaluator across all datasets.

Usage:
    python scripts/run_daily_llm_evaluator.py

This will iterate datasets and call the LLM evaluator for each dataset, persisting any reported violations.
"""
from __future__ import annotations

import logging
import os

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.services.llm_policy_evaluator import evaluate_dataset_with_llm
from app.models.dataset import Dataset
from app.models.governance import PolicyViolation

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


def main():
    if not settings.OPENAI_API_KEY:
        log.error("OPENAI_API_KEY not configured; aborting LLM run.")
        return

    db: Session = SessionLocal()
    try:
        datasets = db.query(Dataset).all()
        created_total = 0
        for ds in datasets:
            try:
                violations = evaluate_dataset_with_llm(db, ds.id)
            except Exception as e:
                log.exception("LLM evaluation failed for dataset %s: %s", ds.id, e)
                continue
            for v in violations:
                existing = (
                    db.query(PolicyViolation)
                    .filter(PolicyViolation.dataset_id == ds.id, PolicyViolation.violation_type == v.get('violation_type'), PolicyViolation.status == 'open')
                    .first()
                )
                if existing:
                    continue
                violation = PolicyViolation(
                    dataset_id=ds.id,
                    violation_type=v.get('violation_type'),
                    severity=v.get('severity', 'medium'),
                    message=v.get('message', ''),
                    status='open',
                )
                db.add(violation)
                created_total += 1
        db.commit()
        log.info('LLM evaluation complete. Violations created: %d', created_total)
    finally:
        db.close()


if __name__ == '__main__':
    main()
