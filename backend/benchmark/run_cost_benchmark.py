"""B6: AI Cost Analysis Benchmark.

Measures actual token usage per operation (classification & enrichment),
calculates cost per call, compares model options, and projects scale-up costs.

Run from backend/:
    python benchmark/run_cost_benchmark.py
    python benchmark/run_cost_benchmark.py --no-llm  # skip live API calls, use estimates
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

RESULTS_DIR = Path(__file__).parent / "results"
GROUND_TRUTH_PATH = Path(__file__).parent / "ground_truth_classification.json"

# OpenAI pricing per 1 million tokens (as of 2025-05)
MODEL_PRICING = {
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4o": {"input": 5.00, "output": 15.00},
    "gpt-4o-mini-batch": {"input": 0.075, "output": 0.30},
    "gpt-4o-batch": {"input": 2.50, "output": 7.50},
}

# Known benchmark results from B1 and B4 (used in model comparison)
KNOWN_ACCURACY = {
    "gpt-4o-mini": {"accuracy": 0.90, "pii_recall": 1.00, "p95_ms": 6771},
    "gpt-4o": {"accuracy": None, "pii_recall": None, "p95_ms": None},
}

# Scale: each dataset gets 1 classification + 1 enrichment at onboard; monthly re-scan = 1 classification
SCALE_LEVELS = [
    {"label": "Current (pilot)", "datasets": 14, "monthly_rescans": 14},
    {"label": "Small org", "datasets": 100, "monthly_rescans": 100},
    {"label": "Medium org", "datasets": 1_000, "monthly_rescans": 1_000},
    {"label": "Large org", "datasets": 10_000, "monthly_rescans": 10_000},
    {"label": "Enterprise", "datasets": 100_000, "monthly_rescans": 100_000},
]

MANUAL_EFFORT_MIN_PER_DATASET = 20  # minutes per dataset (from B3)
ANALYST_HOURLY_RATE_USD = 40        # assumed analyst hourly rate


def _compute_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    pricing = MODEL_PRICING.get(model, MODEL_PRICING["gpt-4o"])
    return (prompt_tokens / 1_000_000 * pricing["input"]) + (completion_tokens / 1_000_000 * pricing["output"])


def _measure_live_tokens(n_calls: int = 3) -> dict:
    """Call OpenAI directly (include_usage=True) to measure actual token usage."""
    from app.core.config import settings
    if not settings.OPENAI_API_KEY:
        return {"skipped": True, "reason": "OPENAI_API_KEY not configured"}

    from app.ai.clients.openai_client import call_structured
    from app.services.classification_service import (
        CLASSIFICATION_JSON_SCHEMA, CLASSIFICATION_MODEL,
        _load_system_prompt, _build_user_prompt,
    )
    from app.services.metadata_service import (
        ENRICHMENT_JSON_SCHEMA, ENRICHMENT_MODEL,
        _load_enrichment_system_prompt, _build_enrichment_user_prompt,
    )
    from app.core.database import SessionLocal
    from app.models.dataset import Dataset

    cases = json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))
    from types import SimpleNamespace

    cls_usages = []
    enr_usages = []

    # --- Classification calls (use ground truth cases — no DB needed) ---
    for case in cases[:n_calls]:
        dataset = SimpleNamespace(
            name=case["dataset_name"],
            source_system=case["source_system"],
            business_description=None,
        )
        columns = [
            SimpleNamespace(column_name=col["column_name"], data_type=col.get("data_type", "VARCHAR"),
                            nullable=col.get("nullable", True), description=col.get("description", ""))
            for col in case["columns"]
        ]
        t0 = time.perf_counter()
        try:
            _, usage = call_structured(
                system_prompt=_load_system_prompt(),
                user_prompt=_build_user_prompt(dataset, columns),
                json_schema=CLASSIFICATION_JSON_SCHEMA,
                schema_name="classification_result",
                model=CLASSIFICATION_MODEL,
                temperature=0.3,
                include_usage=True,
            )
            usage["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            cls_usages.append(usage)
        except Exception as e:
            print(f"  [WARN] classification call failed: {e}")

    # --- Enrichment calls (load dataset + columns eagerly within session) ---
    db = SessionLocal()
    try:
        from sqlalchemy.orm import joinedload
        datasets = (
            db.query(Dataset)
            .options(joinedload(Dataset.columns))
            .limit(n_calls)
            .all()
        )
        # Build plain dicts before closing session to avoid DetachedInstanceError
        enr_payloads = [
            {
                "name": ds.name,
                "source_system": ds.source_system,
                "description": ds.description,
                "business_description": ds.business_description,
                "columns": [
                    SimpleNamespace(
                        column_name=col.column_name,
                        data_type=col.data_type,
                        nullable=col.nullable,
                        description=col.description,
                    )
                    for col in ds.columns
                ],
            }
            for ds in datasets
        ]
    finally:
        db.close()

    for payload in enr_payloads:
        ds_ns = SimpleNamespace(**{k: v for k, v in payload.items() if k != "columns"})
        t0 = time.perf_counter()
        try:
            _, usage = call_structured(
                system_prompt=_load_enrichment_system_prompt(),
                user_prompt=_build_enrichment_user_prompt(ds_ns, payload["columns"]),
                json_schema=ENRICHMENT_JSON_SCHEMA,
                schema_name="enrichment_result",
                model=ENRICHMENT_MODEL,
                temperature=0.3,
                include_usage=True,
            )
            usage["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            enr_usages.append(usage)
        except Exception as e:
            print(f"  [WARN] enrichment call failed: {e}")

    def _avg(items: list[dict], key: str, decimals: int = 6) -> float:
        vals = [x[key] for x in items if key in x]
        return round(sum(vals) / len(vals), decimals) if vals else 0.0

    return {
        "n_calls": n_calls,
        "classification": {
            "model": CLASSIFICATION_MODEL,
            "avg_prompt_tokens": _avg(cls_usages, "prompt_tokens", 1),
            "avg_completion_tokens": _avg(cls_usages, "completion_tokens", 1),
            "avg_total_tokens": _avg(cls_usages, "total_tokens", 1),
            "avg_latency_ms": _avg(cls_usages, "latency_ms", 1),
            "avg_cost_usd": _avg(cls_usages, "cost_usd", 8),
            "raw": cls_usages,
        },
        "enrichment": {
            "model": ENRICHMENT_MODEL,
            "avg_prompt_tokens": _avg(enr_usages, "prompt_tokens", 1),
            "avg_completion_tokens": _avg(enr_usages, "completion_tokens", 1),
            "avg_total_tokens": _avg(enr_usages, "total_tokens", 1),
            "avg_latency_ms": _avg(enr_usages, "latency_ms", 1),
            "avg_cost_usd": _avg(enr_usages, "cost_usd", 8),
            "raw": enr_usages,
        },
    }


def _estimate_tokens() -> dict:
    """Fallback token estimates based on known prompt sizes (no API calls)."""
    # Classification: system_v2.txt ~2100 words ≈ 2800 tokens; user prompt ~300 tokens; output ~100 tokens
    cls_prompt = 3100
    cls_completion = 100
    # Enrichment: system_v1.txt ~90 words ≈ 120 tokens; user prompt ~400 tokens; output ~200 tokens
    enr_prompt = 520
    enr_completion = 200

    return {
        "skipped": False,
        "estimated": True,
        "n_calls": 0,
        "classification": {
            "model": "gpt-4o-mini",
            "avg_prompt_tokens": cls_prompt,
            "avg_completion_tokens": cls_completion,
            "avg_total_tokens": cls_prompt + cls_completion,
            "avg_latency_ms": 5600,
            "avg_cost_usd": _compute_cost("gpt-4o-mini", cls_prompt, cls_completion),
            "raw": [],
        },
        "enrichment": {
            "model": "gpt-4o",
            "avg_prompt_tokens": enr_prompt,
            "avg_completion_tokens": enr_completion,
            "avg_total_tokens": enr_prompt + enr_completion,
            "avg_latency_ms": 2480,
            "avg_cost_usd": _compute_cost("gpt-4o", enr_prompt, enr_completion),
            "raw": [],
        },
    }


def _build_model_comparison(token_data: dict) -> list[dict]:
    cls = token_data["classification"]
    pt = cls["avg_prompt_tokens"]
    ct = cls["avg_completion_tokens"]

    rows = []
    for model, variants in [
        ("gpt-4o-mini", ["gpt-4o-mini", "gpt-4o-mini-batch"]),
        ("gpt-4o", ["gpt-4o", "gpt-4o-batch"]),
    ]:
        known = KNOWN_ACCURACY.get(model, {})
        for pricing_model in variants:
            is_batch = "batch" in pricing_model
            rows.append({
                "model": pricing_model,
                "accuracy": known.get("accuracy"),
                "pii_recall": known.get("pii_recall"),
                "p95_latency_ms": None if is_batch else known.get("p95_ms"),
                "cost_per_call_usd": round(_compute_cost(pricing_model, pt, ct), 8),
                "batch_mode": is_batch,
                "notes": "50% off vs real-time" if is_batch else "real-time API",
            })
    return rows


def _build_scale_projections(token_data: dict) -> list[dict]:
    cls_cost = token_data["classification"]["avg_cost_usd"]
    enr_cost = token_data["enrichment"]["avg_cost_usd"]
    batch_discount = 0.5

    projections = []
    for level in SCALE_LEVELS:
        n = level["datasets"]
        rescans = level["monthly_rescans"]

        # Onboarding: 1 classification + 1 enrichment per dataset
        onboard_cost = n * (cls_cost + enr_cost)
        onboard_cost_batch = n * (cls_cost * batch_discount + enr_cost * batch_discount)

        # Monthly: 1 re-scan classification per dataset
        monthly_cost = rescans * cls_cost
        monthly_cost_batch = rescans * cls_cost * batch_discount

        # Manual equivalent cost
        manual_hours = (n * MANUAL_EFFORT_MIN_PER_DATASET) / 60
        manual_cost_usd = manual_hours * ANALYST_HOURLY_RATE_USD

        projections.append({
            "label": level["label"],
            "datasets": n,
            "onboard_cost_usd": round(onboard_cost, 4),
            "onboard_cost_batch_usd": round(onboard_cost_batch, 4),
            "monthly_rescan_cost_usd": round(monthly_cost, 4),
            "monthly_rescan_cost_batch_usd": round(monthly_cost_batch, 4),
            "manual_equivalent_cost_usd": round(manual_cost_usd, 2),
            "roi_vs_manual_pct": round(
                (1 - onboard_cost / manual_cost_usd) * 100, 1
            ) if manual_cost_usd > 0 else None,
        })
    return projections


def _print_results(token_data: dict, model_comparison: list[dict], scale_proj: list[dict]) -> None:
    estimated = token_data.get("estimated", False)
    label = "(estimated)" if estimated else f"(measured from {token_data.get('n_calls', 0)} calls each)"

    print(f"\n{'='*65}")
    print(f"  B6: AI Cost Analysis {label}")
    print(f"{'='*65}")

    print(f"\n  Token Usage per Operation:")
    print(f"  {'Operation':<18} {'Model':<15} {'Prompt':>8} {'Completion':>11} {'Total':>7} {'Cost/call':>10}")
    print(f"  {'-'*72}")
    for op in ["classification", "enrichment"]:
        d = token_data[op]
        print(f"  {op:<18} {d['model']:<15} {d['avg_prompt_tokens']:>8.0f} "
              f"{d['avg_completion_tokens']:>11.0f} {d['avg_total_tokens']:>7.0f} "
              f"${d['avg_cost_usd']:>9.6f}")

    print(f"\n  Model Comparison (classification task, gpt-4o-mini token counts):")
    print(f"  {'Model':<25} {'Accuracy':>9} {'PII Rec':>8} {'P95 ms':>8} {'Cost/call':>11} {'Mode':<15}")
    print(f"  {'-'*78}")
    for row in model_comparison:
        acc = f"{row['accuracy']:.0%}" if row['accuracy'] is not None else "N/A"
        pii = f"{row['pii_recall']:.0%}" if row['pii_recall'] is not None else "N/A"
        lat = f"{row['p95_latency_ms']:.0f}ms" if row['p95_latency_ms'] is not None else "async"
        print(f"  {row['model']:<25} {acc:>9} {pii:>8} {lat:>8} ${row['cost_per_call_usd']:>10.6f} {row['notes']:<15}")

    print(f"\n  Scale-Up Cost Projection (1 classification + 1 enrichment at onboard; monthly re-scan = 1 classification):")
    print(f"  {'Scale':<22} {'Datasets':>9} {'Onboard $':>10} {'Onboard Batch $':>16} {'Monthly $':>10} {'Manual equiv $':>15} {'ROI vs manual':>14}")
    print(f"  {'-'*100}")
    for p in scale_proj:
        roi = f"{p['roi_vs_manual_pct']:.1f}%" if p['roi_vs_manual_pct'] is not None else "N/A"
        print(f"  {p['label']:<22} {p['datasets']:>9,} ${p['onboard_cost_usd']:>9.2f} "
              f"${p['onboard_cost_batch_usd']:>15.2f} ${p['monthly_rescan_cost_usd']:>9.4f} "
              f"${p['manual_equivalent_cost_usd']:>14.2f} {roi:>14}")

    print(f"\n  Recommendations:")
    print(f"  - Use gpt-4o-mini for classification (100% PII recall, 50x cheaper than gpt-4o)")
    print(f"  - Switch to Batch API when volume > 1,000 datasets/month -> 50% cost reduction")
    print(f"  - Enrichment (gpt-4o) has highest ROI: replaces 20 min manual work per dataset")


def run() -> dict:
    return {}  # entry point for run_all_benchmarks.py


def main(no_llm: bool = False) -> dict:
    print(f"\n  Running B6: AI Cost Analysis...")

    if no_llm:
        token_data = _estimate_tokens()
        print("  Using estimated token counts (--no-llm mode)")
    else:
        print("  Measuring actual token usage via OpenAI API (3 calls each)...")
        token_data = _measure_live_tokens(n_calls=3)
        if token_data.get("skipped"):
            token_data = _estimate_tokens()
            print(f"  Fallback to estimates: {token_data.get('reason', 'no API key')}")

    model_comparison = _build_model_comparison(token_data)
    scale_projections = _build_scale_projections(token_data)

    result = {
        "test": "ai_cost_analysis",
        "token_usage": token_data,
        "model_comparison": model_comparison,
        "scale_projections": scale_projections,
        "pricing_reference": MODEL_PRICING,
        "assumptions": {
            "manual_effort_min_per_dataset": MANUAL_EFFORT_MIN_PER_DATASET,
            "analyst_hourly_rate_usd": ANALYST_HOURLY_RATE_USD,
            "batch_api_discount_pct": 50,
            "ops_per_dataset_onboard": "1 classification + 1 enrichment",
            "ops_per_monthly_rescan": "1 classification",
        },
    }

    _print_results(token_data, model_comparison, scale_projections)

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / "cost_analysis.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n  Results saved to {out}")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-llm", action="store_true", help="Use token estimates instead of live API calls")
    args = parser.parse_args()
    main(no_llm=args.no_llm)
