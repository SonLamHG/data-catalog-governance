"""B1: Sensitivity Classification Accuracy Benchmark.

Tests the rules-only classifier against a hand-labeled ground truth dataset.
If OPENAI_API_KEY is set, also tests hybrid (rules + LLM) accuracy.

Run from backend/:
    python benchmark/run_classification_benchmark.py
    python benchmark/run_classification_benchmark.py --no-llm   # rules only
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.classification_service import (
    LABEL_ORDER,
    _run_rules_precheck,
)

GROUND_TRUTH_PATH = Path(__file__).parent / "ground_truth_classification.json"
RESULTS_DIR = Path(__file__).parent / "results"
LABELS = ["public", "internal", "confidential", "restricted"]
PII_LABELS = {"confidential", "restricted"}


def _make_mock_objects(case: dict) -> tuple:
    dataset = SimpleNamespace(
        name=case["dataset_name"],
        source_system=case["source_system"],
        business_description=None,
    )
    columns = [
        SimpleNamespace(
            column_name=col["column_name"],
            description=col.get("description", ""),
        )
        for col in case["columns"]
    ]
    return dataset, columns


def _compute_metrics(y_true: list[str], y_pred: list[str]) -> dict:
    labels = LABELS
    tp = defaultdict(int)
    fp = defaultdict(int)
    fn = defaultdict(int)

    for true, pred in zip(y_true, y_pred):
        if true == pred:
            tp[true] += 1
        else:
            fp[pred] += 1
            fn[true] += 1

    per_class = {}
    for label in labels:
        p = tp[label] / (tp[label] + fp[label]) if (tp[label] + fp[label]) > 0 else 0.0
        r = tp[label] / (tp[label] + fn[label]) if (tp[label] + fn[label]) > 0 else 0.0
        f1 = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
        per_class[label] = {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4),
                             "support": sum(1 for t in y_true if t == label)}

    overall_acc = sum(t == p for t, p in zip(y_true, y_pred)) / len(y_true) if y_true else 0.0

    pii_true = [t in PII_LABELS for t in y_true]
    pii_pred = [p in PII_LABELS for p in y_pred]
    pii_tp = sum(a and b for a, b in zip(pii_true, pii_pred))
    pii_fn = sum(a and not b for a, b in zip(pii_true, pii_pred))
    pii_recall = pii_tp / (pii_tp + pii_fn) if (pii_tp + pii_fn) > 0 else 1.0

    return {
        "overall_accuracy": round(overall_acc, 4),
        "pii_recall": round(pii_recall, 4),
        "per_class": per_class,
    }


def _confusion_matrix(y_true: list[str], y_pred: list[str]) -> dict:
    matrix = {t: {p: 0 for p in LABELS} for t in LABELS}
    for true, pred in zip(y_true, y_pred):
        matrix[true][pred] += 1
    return matrix


def run_rules_only(cases: list[dict]) -> dict:
    y_true = []
    y_pred = []
    latencies_ms = []
    errors = []

    for case in cases:
        dataset, columns = _make_mock_objects(case)
        t0 = time.perf_counter()
        label_floor, confidence, signals, pdc = _run_rules_precheck(dataset, columns)
        elapsed_ms = (time.perf_counter() - t0) * 1000
        latencies_ms.append(elapsed_ms)

        y_true.append(case["ground_truth_label"])
        y_pred.append(label_floor)

        if label_floor != case["ground_truth_label"]:
            errors.append({
                "id": case["id"],
                "dataset": case["dataset_name"],
                "expected": case["ground_truth_label"],
                "predicted": label_floor,
                "confidence": round(confidence, 3),
                "signals": signals[:3],
                "notes": case.get("notes", ""),
            })

    metrics = _compute_metrics(y_true, y_pred)
    metrics["confusion_matrix"] = _confusion_matrix(y_true, y_pred)
    metrics["misclassified"] = errors
    metrics["latency_ms"] = {
        "mean": round(sum(latencies_ms) / len(latencies_ms), 3),
        "max": round(max(latencies_ms), 3),
    }
    metrics["mode"] = "rules_only"
    metrics["n_cases"] = len(cases)
    metrics["pass"] = (
        metrics["overall_accuracy"] >= 0.85 and metrics["pii_recall"] >= 0.95
    )
    return metrics


def run_hybrid(cases: list[dict]) -> dict:
    from app.core.config import settings
    from app.core.database import SessionLocal
    from app.models.dataset import Dataset, DatasetColumn
    from app.services.classification_service import classify_sensitivity

    if not settings.OPENAI_API_KEY:
        return {"mode": "hybrid", "skipped": True, "reason": "OPENAI_API_KEY not configured"}

    db = SessionLocal()
    y_true = []
    y_pred = []
    latencies_ms = []
    errors = []

    try:
        for case in cases:
            # Create temporary dataset in DB
            ds = Dataset(
                name=f"__bench_{case['id']}_{case['dataset_name']}",
                slug=f"bench-{case['id']}-{case['dataset_name']}",
                source_system=case["source_system"],
                status="draft",
            )
            db.add(ds)
            db.flush()

            for col in case["columns"]:
                db.add(DatasetColumn(
                    dataset_id=ds.id,
                    column_name=col["column_name"],
                    data_type=col.get("data_type", "VARCHAR"),
                    description=col.get("description", ""),
                    nullable=col.get("nullable", True),
                ))
            db.flush()

            t0 = time.perf_counter()
            result = classify_sensitivity(db, ds.id)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            latencies_ms.append(elapsed_ms)

            y_true.append(case["ground_truth_label"])
            y_pred.append(result.label)

            if result.label != case["ground_truth_label"]:
                errors.append({
                    "id": case["id"],
                    "dataset": case["dataset_name"],
                    "expected": case["ground_truth_label"],
                    "predicted": result.label,
                    "confidence": round(result.confidence, 3),
                    "model": result.model_version,
                })

            db.rollback()  # discard temp datasets

    finally:
        db.close()

    metrics = _compute_metrics(y_true, y_pred)
    metrics["confusion_matrix"] = _confusion_matrix(y_true, y_pred)
    metrics["misclassified"] = errors
    metrics["latency_ms"] = {
        "mean": round(sum(latencies_ms) / len(latencies_ms), 3),
        "p95": round(sorted(latencies_ms)[int(0.95 * len(latencies_ms)) - 1], 3),
    }
    metrics["mode"] = "hybrid"
    metrics["n_cases"] = len(cases)
    metrics["pass"] = (
        metrics["overall_accuracy"] >= 0.85 and metrics["pii_recall"] >= 0.95
    )
    return metrics


def _print_table(results: dict) -> None:
    mode = results.get("mode", "?")
    n = results.get("n_cases", 0)
    acc = results.get("overall_accuracy", 0)
    pii_r = results.get("pii_recall", 0)

    print(f"\n{'='*60}")
    print(f"  B1 Classification Accuracy — {mode.upper()} ({n} cases)")
    print(f"{'='*60}")
    print(f"  Overall Accuracy : {acc:.1%}  (target >= 85%)")
    print(f"  PII Recall       : {pii_r:.1%}  (target >= 95%)")
    print()
    print(f"  {'Label':<15} {'Precision':>10} {'Recall':>8} {'F1':>8} {'Support':>8}")
    print(f"  {'-'*51}")
    for label in LABELS:
        m = results.get("per_class", {}).get(label, {})
        print(f"  {label:<15} {m.get('precision', 0):>10.3f} {m.get('recall', 0):>8.3f} "
              f"{m.get('f1', 0):>8.3f} {m.get('support', 0):>8}")

    misses = results.get("misclassified", [])
    if misses:
        print(f"\n  Misclassified ({len(misses)}):")
        for m in misses[:5]:
            print(f"    [{m['id']}] {m['dataset']}: expected={m['expected']}, got={m['predicted']}")

    lat = results.get("latency_ms", {})
    if lat:
        print(f"\n  Latency: mean={lat.get('mean', 0):.1f}ms")

    pass_acc = acc >= 0.85
    pass_pii = pii_r >= 0.95
    print(f"\n  PASS/FAIL: accuracy={'PASS' if pass_acc else 'FAIL'} | pii_recall={'PASS' if pass_pii else 'FAIL'}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-llm", action="store_true", help="Skip hybrid test")
    args = parser.parse_args()

    cases = json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))
    print(f"Loaded {len(cases)} ground truth cases")

    RESULTS_DIR.mkdir(exist_ok=True)
    all_results = {}

    rules_result = run_rules_only(cases)
    all_results["rules_only"] = rules_result
    _print_table(rules_result)

    if not args.no_llm:
        hybrid_result = run_hybrid(cases)
        all_results["hybrid"] = hybrid_result
        if not hybrid_result.get("skipped"):
            _print_table(hybrid_result)
        else:
            print(f"\n  Hybrid skipped: {hybrid_result.get('reason')}")

    out = RESULTS_DIR / "classification.json"
    out.write_text(json.dumps(all_results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nResults saved to {out}")
    return all_results


if __name__ == "__main__":
    main()
