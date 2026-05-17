"""B2: Readiness Assessment Reliability Benchmark.

Tests:
  A. Idempotency  — same dataset, N runs, score must not drift > 1.0
  B. Monotonicity — adding tags/description raises the correct pillar score
  C. Cross-profile — same dataset assessed on 4 profiles, scores vary as expected

Run from backend/:
    python benchmark/run_readiness_benchmark.py
    python benchmark/run_readiness_benchmark.py --runs 5   # fewer idempotency runs
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import statistics
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionLocal
from app.models.dataset import Dataset, DatasetColumn, DatasetTag
from app.models.readiness_v2 import ReadinessAssessmentV2, ReadinessProfile
from app.services.readiness.assess_service import assess

RESULTS_DIR = Path(__file__).parent / "results"


def _get_first_dataset(db) -> Dataset | None:
    return db.query(Dataset).filter(Dataset.status != "deleted").first()


def _collect_scores(db, dataset_id: int, n: int, profile_code: str | None) -> list[float]:
    scores = []
    created_ids = []
    for i in range(n):
        a = assess(db, dataset_id, profile_code=profile_code, computed_by=f"bench:{i}")
        db.commit()
        scores.append(float(a.score))
        created_ids.append(a.id)
    # Cleanup
    db.query(ReadinessAssessmentV2).filter(ReadinessAssessmentV2.id.in_(created_ids)).delete(
        synchronize_session=False
    )
    db.commit()
    return scores


def run_idempotency(n_runs: int = 10) -> dict:
    db = SessionLocal()
    try:
        ds = _get_first_dataset(db)
        if not ds:
            return {"skipped": True, "reason": "No datasets in DB"}

        t0 = time.perf_counter()
        scores = _collect_scores(db, ds.id, n_runs, profile_code=None)
        elapsed = time.perf_counter() - t0

        max_delta = max(scores) - min(scores)
        std_dev = statistics.stdev(scores) if len(scores) > 1 else 0.0
        passes = max_delta < 1.0

        return {
            "test": "idempotency",
            "dataset_id": ds.id,
            "dataset_name": ds.name,
            "n_runs": n_runs,
            "scores": [round(s, 2) for s in scores],
            "mean": round(statistics.mean(scores), 2),
            "std_dev": round(std_dev, 4),
            "max_delta": round(max_delta, 4),
            "elapsed_s": round(elapsed, 2),
            "pass": passes,
            "target": "max_delta < 1.0",
        }
    finally:
        db.close()


def run_monotonicity() -> dict:
    db = SessionLocal()
    try:
        ds = _get_first_dataset(db)
        if not ds:
            return {"skipped": True, "reason": "No datasets in DB"}

        # Save original state
        original_desc = ds.business_description
        original_tags = [t.tag for t in ds.tags]

        def _assess_and_cleanup(label: str):
            a = assess(db, ds.id, computed_by=f"mono:{label}")
            db.commit()
            score = float(a.score)
            pillar_b = (a.pillar_scores or {}).get("B", {}).get("score", 0)
            a_id = a.id
            db.query(ReadinessAssessmentV2).filter(ReadinessAssessmentV2.id == a_id).delete()
            db.commit()
            return {"overall": round(score, 2), "pillar_B": round(pillar_b, 2)}

        # Baseline assessment
        baseline = _assess_and_cleanup("baseline")

        # Add business description (should raise Pillar B: understandable)
        ds.business_description = (
            "Dataset này lưu trữ thông tin đơn hàng và giao dịch thương mại điện tử, "
            "được sử dụng cho báo cáo kinh doanh và phân tích xu hướng mua sắm theo ngày."
        )
        db.flush()
        db.commit()
        after_desc = _assess_and_cleanup("after_desc")

        # Add tags (should raise findable.indexed)
        existing_tags = [t.tag for t in ds.tags]
        for tag in ["ecommerce", "orders", "analytics", "daily", "governance"]:
            if tag not in existing_tags:
                db.add(DatasetTag(dataset_id=ds.id, tag=tag))
        db.flush()
        db.commit()
        after_tags = _assess_and_cleanup("after_tags")

        # Restore original state
        ds.business_description = original_desc
        db.query(DatasetTag).filter(DatasetTag.dataset_id == ds.id).delete()
        for tag in original_tags:
            db.add(DatasetTag(dataset_id=ds.id, tag=tag))
        db.flush()
        db.commit()

        desc_improved = after_desc["pillar_B"] >= baseline["pillar_B"]
        tags_improved = after_tags["overall"] >= after_desc["overall"]

        return {
            "test": "monotonicity",
            "dataset_id": ds.id,
            "dataset_name": ds.name,
            "baseline": baseline,
            "after_description_added": after_desc,
            "after_tags_added": after_tags,
            "description_raised_pillar_B": desc_improved,
            "tags_raised_overall": tags_improved,
            "violations": 0 if (desc_improved and tags_improved) else (
                (0 if desc_improved else 1) + (0 if tags_improved else 1)
            ),
            "pass": desc_improved and tags_improved,
            "target": "no monotonicity violations",
        }
    finally:
        db.close()


def run_cross_profile() -> dict:
    db = SessionLocal()
    try:
        ds = _get_first_dataset(db)
        if not ds:
            return {"skipped": True, "reason": "No datasets in DB"}

        profiles = db.query(ReadinessProfile).filter(ReadinessProfile.active == True).all()
        if not profiles:
            return {"skipped": True, "reason": "No readiness profiles in DB"}

        profile_scores = {}
        created_ids = []
        for profile in profiles:
            a = assess(db, ds.id, profile_code=profile.code, computed_by=f"cross:{profile.code}")
            db.commit()
            profile_scores[profile.code] = {
                "overall_score": round(float(a.score), 2),
                "overall_tier": a.tier,
                "pillar_scores": {k: {"score": round(v.get("score", 0), 2), "tier": v.get("tier", 0)}
                                  for k, v in (a.pillar_scores or {}).items()},
            }
            created_ids.append(a.id)

        db.query(ReadinessAssessmentV2).filter(ReadinessAssessmentV2.id.in_(created_ids)).delete(
            synchronize_session=False
        )
        db.commit()

        scores = [v["overall_score"] for v in profile_scores.values()]
        variance = round(max(scores) - min(scores), 2) if scores else 0.0

        return {
            "test": "cross_profile",
            "dataset_id": ds.id,
            "dataset_name": ds.name,
            "profiles_tested": len(profiles),
            "scores_by_profile": profile_scores,
            "score_range": {"min": min(scores), "max": max(scores), "variance": variance},
            "pass": variance > 0,
            "target": "scores differ across profiles (weights matter)",
        }
    finally:
        db.close()


def _print_results(r: dict) -> None:
    test = r.get("test", r.get("skipped", "unknown"))
    status = "SKIP" if r.get("skipped") else ("PASS" if r.get("pass") else "FAIL")
    print(f"\n  [{status}] {test}")
    if r.get("skipped"):
        print(f"    Reason: {r.get('reason')}")
        return

    if test == "idempotency":
        print(f"    Dataset   : {r['dataset_name']} (id={r['dataset_id']})")
        print(f"    Runs      : {r['n_runs']}")
        print(f"    Scores    : {r['scores']}")
        print(f"    Std Dev   : {r['std_dev']:.4f}  Max Delta: {r['max_delta']:.4f}  (target < 1.0)")

    elif test == "monotonicity":
        print(f"    Dataset   : {r['dataset_name']}")
        print(f"    Baseline  overall={r['baseline']['overall']}  pillar_B={r['baseline']['pillar_B']}")
        print(f"    +Desc     overall={r['after_description_added']['overall']}  pillar_B={r['after_description_added']['pillar_B']}")
        print(f"    +Tags     overall={r['after_tags_added']['overall']}")
        print(f"    Violations: {r['violations']}  (target = 0)")

    elif test == "cross_profile":
        print(f"    Dataset   : {r['dataset_name']}")
        print(f"    Profiles  : {r['profiles_tested']}")
        for code, v in r["scores_by_profile"].items():
            print(f"    [{code}] score={v['overall_score']}  tier={v['overall_tier']}")
        rng = r["score_range"]
        print(f"    Range     : {rng['min']} - {rng['max']}  variance={rng['variance']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=10)
    args = parser.parse_args()

    print("\n" + "=" * 60)
    print("  B2: Readiness Assessment Reliability")
    print("=" * 60)

    results = {}
    results["idempotency"] = run_idempotency(n_runs=args.runs)
    _print_results(results["idempotency"])

    results["monotonicity"] = run_monotonicity()
    _print_results(results["monotonicity"])

    results["cross_profile"] = run_cross_profile()
    _print_results(results["cross_profile"])

    total_pass = sum(1 for r in results.values() if r.get("pass"))
    total_run = sum(1 for r in results.values() if not r.get("skipped"))
    print(f"\n  Overall: {total_pass}/{total_run} tests passed")

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / "readiness.json"
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  Results saved to {out}")
    return results


if __name__ == "__main__":
    main()
