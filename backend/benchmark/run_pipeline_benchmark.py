"""B4: Performance & Throughput Benchmark.

Measures:
  A. Readiness assessment latency  (P50 / P95, target P95 < 30s)
  B. Rules-only classification     (P50 / P95, target P95 < 500ms)
  C. LLM classification throughput (if OPENAI_API_KEY set, target P95 < 20s)
  D. API endpoint response times   (requires running server at BASE_URL)

Run from backend/:
    python benchmark/run_pipeline_benchmark.py
    python benchmark/run_pipeline_benchmark.py --api-url http://localhost:8000  # enable API tests
    python benchmark/run_pipeline_benchmark.py --n 5  # fewer runs
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

RESULTS_DIR = Path(__file__).parent / "results"


def _stats(latencies_ms: list[float]) -> dict:
    n = len(latencies_ms)
    s = sorted(latencies_ms)
    return {
        "n": n,
        "mean_ms": round(statistics.mean(s), 1),
        "p50_ms": round(s[int(0.50 * n)], 1) if n else 0,
        "p95_ms": round(s[max(0, int(0.95 * n) - 1)], 1) if n else 0,
        "min_ms": round(s[0], 1) if n else 0,
        "max_ms": round(s[-1], 1) if n else 0,
    }


def bench_readiness(n: int) -> dict:
    from app.core.database import SessionLocal
    from app.models.dataset import Dataset
    from app.models.readiness_v2 import ReadinessAssessmentV2
    from app.services.readiness.assess_service import assess

    db = SessionLocal()
    try:
        ids = [r[0] for r in db.query(Dataset.id).order_by(Dataset.id).limit(20).all()]
        if not ids:
            return {"skipped": True, "reason": "No datasets in DB"}

        latencies = []
        created_ids = []
        for i in range(n):
            ds_id = ids[i % len(ids)]
            t0 = time.perf_counter()
            a = assess(db, ds_id, computed_by=f"perf:{i}")
            db.commit()
            latencies.append((time.perf_counter() - t0) * 1000)
            created_ids.append(a.id)

        db.query(ReadinessAssessmentV2).filter(
            ReadinessAssessmentV2.id.in_(created_ids)
        ).delete(synchronize_session=False)
        db.commit()

        st = _stats(latencies)
        st["pass"] = st["p95_ms"] < 30_000
        st["target"] = "P95 < 30 000ms"
        st["test"] = "readiness_assessment"
        return st
    finally:
        db.close()


def bench_rules_classification(n: int) -> dict:
    import json as _json
    from app.services.classification_service import _run_rules_precheck

    cases = _json.loads((Path(__file__).parent / "ground_truth_classification.json").read_text())

    latencies = []
    for i in range(n):
        case = cases[i % len(cases)]
        ds = SimpleNamespace(
            name=case["dataset_name"],
            source_system=case["source_system"],
            business_description=None,
        )
        cols = [SimpleNamespace(column_name=c["column_name"], description=c.get("description", ""))
                for c in case["columns"]]
        t0 = time.perf_counter()
        _run_rules_precheck(ds, cols)
        latencies.append((time.perf_counter() - t0) * 1000)

    st = _stats(latencies)
    st["pass"] = st["p95_ms"] < 500
    st["target"] = "P95 < 500ms (rules are pure-Python, no I/O)"
    st["test"] = "rules_classification"
    return st


def bench_llm_classification(n: int) -> dict:
    from app.core.config import settings
    if not settings.OPENAI_API_KEY:
        return {"test": "llm_classification", "skipped": True, "reason": "OPENAI_API_KEY not set"}

    from app.core.database import SessionLocal
    from app.models.dataset import Dataset, DatasetColumn
    from app.models.sensitivity import SensitivityClassification
    from app.services.classification_service import classify_sensitivity

    db = SessionLocal()
    try:
        datasets = db.query(Dataset).order_by(Dataset.id).limit(min(n, 5)).all()
        if not datasets:
            return {"test": "llm_classification", "skipped": True, "reason": "No datasets in DB"}

        latencies = []
        created_ids = []
        for i in range(n):
            ds = datasets[i % len(datasets)]
            t0 = time.perf_counter()
            clf = classify_sensitivity(db, ds.id)
            db.commit()
            latencies.append((time.perf_counter() - t0) * 1000)
            created_ids.append(clf.id)

        db.query(SensitivityClassification).filter(
            SensitivityClassification.id.in_(created_ids)
        ).delete(synchronize_session=False)
        db.commit()

        st = _stats(latencies)
        st["pass"] = st["p95_ms"] < 20_000
        st["target"] = "P95 < 20 000ms"
        st["test"] = "llm_classification"
        return st
    finally:
        db.close()


def bench_api_endpoints(base_url: str, token: str | None) -> dict:
    try:
        import httpx
    except ImportError:
        return {"skipped": True, "reason": "httpx not installed — pip install httpx"}

    headers = {"Authorization": f"Bearer {token}"} if token else {}
    endpoints = [
        ("GET", "/api/v1/dashboard/metrics", "dashboard_metrics"),
        ("GET", "/api/v1/datasets?limit=20", "dataset_list"),
        ("GET", "/api/v1/datasets?search=order", "dataset_search"),
    ]

    results = {}
    with httpx.Client(base_url=base_url, timeout=30.0) as client:
        for method, path, label in endpoints:
            latencies = []
            for _ in range(10):
                t0 = time.perf_counter()
                try:
                    resp = client.request(method, path, headers=headers)
                    latencies.append((time.perf_counter() - t0) * 1000)
                    if resp.status_code not in (200, 401):
                        latencies.pop()
                        break
                except Exception as e:
                    results[label] = {"error": str(e)}
                    break
            if latencies:
                st = _stats(latencies)
                st["pass"] = st["p95_ms"] < 500
                st["target"] = "P95 < 500ms"
                results[label] = st

    return results


def _print_bench(label: str, r: dict) -> None:
    if r.get("skipped"):
        print(f"  [{r.get('test', label)}] SKIP — {r.get('reason')}")
        return
    status = "PASS" if r.get("pass") else "FAIL"
    print(f"  [{status}] {r.get('test', label)}")
    print(f"    mean={r.get('mean_ms', 0):.0f}ms  P50={r.get('p50_ms', 0):.0f}ms  "
          f"P95={r.get('p95_ms', 0):.0f}ms  (target: {r.get('target', '?')})")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=20, help="Number of repetitions")
    parser.add_argument("--api-url", default=None, help="Base URL of running API server")
    parser.add_argument("--token", default=None, help="Bearer token for API auth")
    args = parser.parse_args()

    print("\n" + "=" * 60)
    print("  B4: Performance & Throughput Benchmark")
    print("=" * 60)

    results = {}

    results["readiness"] = bench_readiness(args.n)
    _print_bench("readiness", results["readiness"])

    results["rules_classification"] = bench_rules_classification(args.n)
    _print_bench("rules_classification", results["rules_classification"])

    results["llm_classification"] = bench_llm_classification(min(args.n, 10))
    _print_bench("llm_classification", results["llm_classification"])

    if args.api_url:
        print(f"\n  API benchmarks against {args.api_url}")
        results["api"] = bench_api_endpoints(args.api_url, args.token)
        for label, r in results["api"].items():
            _print_bench(label, r)
    else:
        print("\n  API benchmarks skipped (pass --api-url http://localhost:8000 to enable)")

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / "performance.json"
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n  Results saved to {out}")
    return results


if __name__ == "__main__":
    main()
