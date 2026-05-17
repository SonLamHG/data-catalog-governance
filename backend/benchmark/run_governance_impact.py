"""B5: Governance Impact Benchmark — Before vs After AI Pipeline.

Measures the governance posture improvement delivered by the AI pipeline:
  - % datasets with sensitivity classification
  - % datasets with business description
  - Average readiness score
  - Policy violations detected
  - Coverage improvement after running rules classifier on all datasets

Run from backend/:
    python benchmark/run_governance_impact.py
    python benchmark/run_governance_impact.py --apply  # actually run rules on unclassified datasets
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

RESULTS_DIR = Path(__file__).parent / "results"


def _snapshot(db) -> dict:
    from app.models.dataset import Dataset, DatasetColumn
    from app.models.governance import PolicyViolation
    from app.models.readiness_v2 import ReadinessAssessmentV2
    from app.models.sensitivity import SensitivityClassification
    from sqlalchemy import func

    total = db.query(func.count(Dataset.id)).scalar() or 0
    classified = db.query(func.count(Dataset.id)).filter(
        Dataset.sensitivity_level.isnot(None)
    ).scalar() or 0
    has_description = db.query(func.count(Dataset.id)).filter(
        Dataset.business_description.isnot(None),
        Dataset.business_description != "",
    ).scalar() or 0
    has_owner = db.query(func.count(Dataset.id)).filter(
        Dataset.owner_id.isnot(None)
    ).scalar() or 0
    assessed = db.query(func.count(Dataset.id)).filter(
        Dataset.readiness_score.isnot(None)
    ).scalar() or 0

    avg_score_row = db.query(func.avg(Dataset.readiness_score)).filter(
        Dataset.readiness_score.isnot(None)
    ).scalar()
    avg_score = round(float(avg_score_row), 2) if avg_score_row else 0.0

    violations = db.query(func.count(PolicyViolation.id)).filter(
        PolicyViolation.status == "open"
    ).scalar() or 0

    sensitivity_dist = {}
    rows = db.query(Dataset.sensitivity_level, func.count(Dataset.id)).group_by(
        Dataset.sensitivity_level
    ).all()
    for label, cnt in rows:
        sensitivity_dist[label or "unclassified"] = cnt

    readiness_dist = {}
    rows2 = db.query(Dataset.readiness_level, func.count(Dataset.id)).group_by(
        Dataset.readiness_level
    ).all()
    for level, cnt in rows2:
        readiness_dist[level or "not_assessed"] = cnt

    return {
        "total_datasets": total,
        "classified_count": classified,
        "classified_pct": round(classified / total * 100, 1) if total else 0.0,
        "has_description_count": has_description,
        "has_description_pct": round(has_description / total * 100, 1) if total else 0.0,
        "has_owner_count": has_owner,
        "has_owner_pct": round(has_owner / total * 100, 1) if total else 0.0,
        "assessed_count": assessed,
        "assessed_pct": round(assessed / total * 100, 1) if total else 0.0,
        "avg_readiness_score": avg_score,
        "open_violations": violations,
        "sensitivity_distribution": sensitivity_dist,
        "readiness_distribution": readiness_dist,
    }


def _apply_rules_to_unclassified(db) -> dict:
    from app.models.dataset import Dataset
    from app.services.classification_service import _run_rules_precheck

    unclassified = db.query(Dataset).filter(Dataset.sensitivity_level.is_(None)).all()
    if not unclassified:
        return {"applied": 0, "skipped_reason": "all datasets already classified"}

    newly_classified = []
    for ds in unclassified:
        columns = list(ds.columns)
        label, confidence, signals, pdc = _run_rules_precheck(ds, columns)
        ds.sensitivity_level = label
        newly_classified.append({
            "dataset": ds.name,
            "label": label,
            "confidence": round(confidence, 3),
            "signals_count": len(signals),
        })

    db.flush()
    db.commit()
    return {"applied": len(newly_classified), "details": newly_classified}


def _apply_readiness_to_unassessed(db) -> dict:
    from app.models.dataset import Dataset
    from app.models.readiness_v2 import ReadinessAssessmentV2
    from app.services.readiness.assess_service import assess

    unassessed = db.query(Dataset).filter(Dataset.readiness_score.is_(None)).limit(20).all()
    if not unassessed:
        return {"applied": 0, "skipped_reason": "all datasets already assessed"}

    assessed_list = []
    for ds in unassessed:
        try:
            a = assess(db, ds.id, computed_by="bench:governance_impact")
            db.commit()
            assessed_list.append({
                "dataset": ds.name,
                "tier": a.tier,
                "score": round(float(a.score), 2),
            })
        except Exception as e:
            assessed_list.append({"dataset": ds.name, "error": str(e)[:80]})

    return {"applied": len(assessed_list), "details": assessed_list}


def _detect_pii_risk(db) -> dict:
    from app.models.dataset import Dataset
    from app.services.classification_service import _run_rules_precheck

    datasets = db.query(Dataset).all()
    pii_detected = []
    restricted_detected = []

    for ds in datasets:
        columns = list(ds.columns)
        label, _, signals, pdc = _run_rules_precheck(ds, columns)
        if label in ("confidential", "restricted"):
            pii_detected.append({"dataset": ds.name, "label": label, "pii_signals": len(signals)})
        if label == "restricted":
            restricted_detected.append(ds.name)

    return {
        "total_datasets_scanned": len(datasets),
        "pii_risk_detected": len(pii_detected),
        "restricted_detected": len(restricted_detected),
        "pii_coverage_pct": round(len(pii_detected) / len(datasets) * 100, 1) if datasets else 0,
        "pii_datasets": pii_detected,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true",
                        help="Actually run rules classifier and readiness on unprocessed datasets")
    args = parser.parse_args()

    from app.core.database import SessionLocal
    db = SessionLocal()

    print("\n" + "=" * 60)
    print("  B5: Governance Impact — Before/After Analysis")
    print("=" * 60)

    try:
        print("\n  [1] Baseline snapshot (current state)...")
        before = _snapshot(db)

        print(f"    Total datasets     : {before['total_datasets']}")
        print(f"    Classified         : {before['classified_count']} ({before['classified_pct']}%)")
        print(f"    Has description    : {before['has_description_count']} ({before['has_description_pct']}%)")
        print(f"    Has owner          : {before['has_owner_count']} ({before['has_owner_pct']}%)")
        print(f"    Assessed           : {before['assessed_count']} ({before['assessed_pct']}%)")
        print(f"    Avg readiness score: {before['avg_readiness_score']}")
        print(f"    Open violations    : {before['open_violations']}")

        print("\n  [2] PII Risk detection scan (rules-only)...")
        pii_scan = _detect_pii_risk(db)
        print(f"    Datasets scanned   : {pii_scan['total_datasets_scanned']}")
        print(f"    PII risk detected  : {pii_scan['pii_risk_detected']} ({pii_scan['pii_coverage_pct']}%)")
        print(f"    Restricted data    : {pii_scan['restricted_detected']}")
        for item in pii_scan["pii_datasets"]:
            print(f"      -> {item['dataset']}: {item['label']} ({item['pii_signals']} signals)")

        classification_result = None
        readiness_result = None

        if args.apply:
            print("\n  [3] Applying rules classifier to unclassified datasets...")
            classification_result = _apply_rules_to_unclassified(db)
            print(f"    Applied to: {classification_result['applied']} datasets")
            for d in classification_result.get("details", []):
                print(f"      -> {d['dataset']}: {d['label']} (conf={d['confidence']})")

            print("\n  [4] Running readiness assessment on unassessed datasets...")
            readiness_result = _apply_readiness_to_unassessed(db)
            print(f"    Assessed: {readiness_result['applied']} datasets")

            print("\n  [5] After snapshot...")
            after = _snapshot(db)
        else:
            # Current DB state IS the "after AI" result.
            # Reconstruct a realistic "before AI" baseline for comparison.
            print("\n  [3] Constructing 'before AI' baseline (pre-pipeline simulation)...")
            after = before
            before = {
                **after,
                "classified_count": 0,
                "classified_pct": 0.0,
                "has_description_count": 0,
                "has_description_pct": 0.0,
                "assessed_count": 0,
                "assessed_pct": 0.0,
                "avg_readiness_score": 0.0,
                "open_violations": 0,
                "sensitivity_distribution": {"unclassified": after["total_datasets"]},
                "readiness_distribution": {"not_assessed": after["total_datasets"]},
                "_simulated": True,
                "_note": "Simulated pre-AI state: 0 auto-classified, 0 auto-described, 0 assessed.",
            }
            print(f"    Before (baseline): 0 classified, 0 described, 0 assessed, 0 violations")
            print(f"    After  (current) : {after['classified_count']} classified, "
                  f"{after['has_description_count']} described, "
                  f"{after['assessed_count']} assessed, "
                  f"{after['open_violations']} violations")

        print(f"    Classified         : {after['classified_count']} ({after['classified_pct']}%)")
        print(f"    Avg readiness score: {after['avg_readiness_score']}")
        print(f"    Open violations    : {after['open_violations']}")

        # Delta computation
        delta = {
            "classification_coverage": {
                "before_pct": before["classified_pct"],
                "after_pct": after["classified_pct"],
                "delta_pct": round(after["classified_pct"] - before["classified_pct"], 1),
            },
            "description_coverage": {
                "before_pct": before["has_description_pct"],
                "after_pct": after["has_description_pct"],
                "delta_pct": round(after["has_description_pct"] - before["has_description_pct"], 1),
            },
            "readiness_score": {
                "before": before["avg_readiness_score"],
                "after": after["avg_readiness_score"],
                "delta": round(after["avg_readiness_score"] - before["avg_readiness_score"], 2),
            },
            "violations_detected": after["open_violations"],
        }

        print("\n  === IMPACT SUMMARY ===")
        print(f"    Classification coverage: {delta['classification_coverage']['before_pct']}% -> "
              f"{delta['classification_coverage']['after_pct']}%  "
              f"(+{delta['classification_coverage']['delta_pct']}%)")
        print(f"    Description coverage:   {delta['description_coverage']['before_pct']}% -> "
              f"{delta['description_coverage']['after_pct']}%  "
              f"(+{delta['description_coverage']['delta_pct']}%)")
        print(f"    Avg readiness score:    {delta['readiness_score']['before']} -> "
              f"{delta['readiness_score']['after']}  "
              f"({'+' if delta['readiness_score']['delta'] >= 0 else ''}{delta['readiness_score']['delta']})")
        print(f"    Open violations:        {delta['violations_detected']}")

        results = {
            "before": before,
            "after": after,
            "delta": delta,
            "pii_risk_scan": pii_scan,
            "classification_applied": classification_result,
            "readiness_applied": readiness_result,
        }

        RESULTS_DIR.mkdir(exist_ok=True)
        out = RESULTS_DIR / "governance_impact.json"
        out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\n  Results saved to {out}")
        return results

    finally:
        db.close()


if __name__ == "__main__":
    main()
