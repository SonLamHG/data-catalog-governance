from datetime import datetime, timezone
from collections import defaultdict

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.ai_usage_log import AIUsageLog


def create_log(
    db: Session,
    *,
    operation_type: str,
    model_name: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    cost_usd: float,
    dataset_id: int | None = None,
    duration_ms: float | None = None,
    success: bool = True,
) -> AIUsageLog:
    log = AIUsageLog(
        operation_type=operation_type,
        model_name=model_name,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        cost_usd=cost_usd,
        dataset_id=dataset_id,
        duration_ms=duration_ms,
        success=success,
    )
    db.add(log)
    db.flush()
    return log


def get_logs(
    db: Session,
    *,
    operation_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[AIUsageLog]:
    q = db.query(AIUsageLog)
    if operation_type:
        q = q.filter(AIUsageLog.operation_type == operation_type)
    return q.order_by(AIUsageLog.created_at.desc()).offset(offset).limit(limit).all()


def get_summary(
    db: Session,
    *,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> dict:
    q = db.query(AIUsageLog)
    if start_date:
        q = q.filter(AIUsageLog.created_at >= start_date)
    if end_date:
        q = q.filter(AIUsageLog.created_at <= end_date)

    rows = q.all()

    total_calls = len(rows)
    total_prompt = sum(r.prompt_tokens for r in rows)
    total_completion = sum(r.completion_tokens for r in rows)
    total_tokens = sum(r.total_tokens for r in rows)
    total_cost = sum(r.cost_usd for r in rows)

    by_op: dict[str, dict] = defaultdict(lambda: {"calls": 0, "tokens": 0, "cost_usd": 0.0})
    by_model: dict[str, dict] = defaultdict(lambda: {"calls": 0, "tokens": 0, "cost_usd": 0.0})

    for r in rows:
        by_op[r.operation_type]["calls"] += 1
        by_op[r.operation_type]["tokens"] += r.total_tokens
        by_op[r.operation_type]["cost_usd"] = round(by_op[r.operation_type]["cost_usd"] + r.cost_usd, 8)

        by_model[r.model_name]["calls"] += 1
        by_model[r.model_name]["tokens"] += r.total_tokens
        by_model[r.model_name]["cost_usd"] = round(by_model[r.model_name]["cost_usd"] + r.cost_usd, 8)

    return {
        "total_calls": total_calls,
        "total_prompt_tokens": total_prompt,
        "total_completion_tokens": total_completion,
        "total_tokens": total_tokens,
        "total_cost_usd": round(total_cost, 8),
        "avg_cost_per_call_usd": round(total_cost / total_calls, 8) if total_calls else 0.0,
        "by_operation": dict(by_op),
        "by_model": dict(by_model),
    }
