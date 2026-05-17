"""B3: Metadata Enrichment Quality Benchmark.

Measures:
  - ROUGE-L score of AI-generated business_description vs human-written baselines
  - Tag relevance rate
  - Enrichment latency per dataset
  - ROI: AI time vs estimated manual effort (~20 min/dataset)

Human baselines are embedded in this file (10 curated descriptions for seeded datasets).
Requires OPENAI_API_KEY to run the enrichment. Without it, only latency simulation runs.

Run from backend/:
    python benchmark/run_enrichment_benchmark.py
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

RESULTS_DIR = Path(__file__).parent / "results"

MANUAL_EFFORT_MINUTES_PER_DATASET = 20

# Human-written baselines for known seeded datasets.
# These represent what a skilled data steward would write.
HUMAN_BASELINES: dict[str, dict] = {
    "oms_orders": {
        "business_description": (
            "Dataset lưu trữ toàn bộ thông tin đơn hàng thương mại điện tử, "
            "bao gồm mã đơn hàng, khách hàng, trạng thái xử lý và thời điểm đặt hàng. "
            "Đây là nguồn dữ liệu trung tâm cho báo cáo doanh thu và phân tích hành vi mua hàng."
        ),
        "expected_tags": ["ecommerce", "orders", "oms", "transactions", "revenue"],
    },
    "crm_customers": {
        "business_description": (
            "Dataset chứa hồ sơ khách hàng của nền tảng thương mại điện tử, "
            "bao gồm thông tin định danh, liên lạc và thời gian đăng ký tài khoản. "
            "Dữ liệu có chứa thông tin cá nhân nhạy cảm (PII) và cần được quản lý theo chính sách bảo mật nghiêm ngặt."
        ),
        "expected_tags": ["crm", "customers", "pii", "identity", "gdpr"],
    },
    "oms_payments": {
        "business_description": (
            "Dataset ghi lại toàn bộ giao dịch thanh toán của hệ thống đơn hàng, "
            "bao gồm phương thức thanh toán, số tiền và trạng thái xác nhận. "
            "Chứa dữ liệu tài chính nhạy cảm và phải tuân thủ tiêu chuẩn PCI-DSS."
        ),
        "expected_tags": ["payments", "finance", "pci-dss", "transactions", "oms"],
    },
    "crm_segments": {
        "business_description": (
            "Dataset định nghĩa các phân khúc khách hàng dùng cho chiến dịch marketing và personalization. "
            "Mỗi segment chứa tiêu chí phân loại dạng JSON và số lượng thành viên hiện tại."
        ),
        "expected_tags": ["crm", "segments", "marketing", "targeting", "analytics"],
    },
    "inv_stock_levels": {
        "business_description": (
            "Dataset theo dõi mức tồn kho thực tế theo từng sản phẩm và kho hàng, "
            "cập nhật theo thời gian thực để hỗ trợ quản lý chuỗi cung ứng và cảnh báo tái đặt hàng."
        ),
        "expected_tags": ["inventory", "stock", "warehouse", "supply-chain", "real-time"],
    },
}


def _rouge_l(hypothesis: str, reference: str) -> dict:
    def tokenize(text: str) -> list[str]:
        return re.findall(r"\b\w+\b", text.lower())

    hyp = tokenize(hypothesis)
    ref = tokenize(reference)

    if not hyp or not ref:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0}

    # LCS via dynamic programming
    m, n = len(hyp), len(ref)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            dp[i][j] = dp[i-1][j-1] + 1 if hyp[i-1] == ref[j-1] else max(dp[i-1][j], dp[i][j-1])
    lcs = dp[m][n]

    precision = lcs / m if m else 0.0
    recall = lcs / n if n else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4)}


def _tag_relevance(predicted_tags: list[str], expected_tags: list[str]) -> float:
    if not predicted_tags:
        return 0.0
    pred_set = {t.lower().strip() for t in predicted_tags}
    exp_set = {t.lower().strip() for t in expected_tags}
    hits = len(pred_set & exp_set)
    return round(hits / len(exp_set), 4) if exp_set else 0.0


def run_enrichment_benchmark() -> dict:
    from app.core.config import settings
    if not settings.OPENAI_API_KEY:
        return {
            "skipped": True,
            "reason": "OPENAI_API_KEY not configured",
            "note": "Set OPENAI_API_KEY in .env to run enrichment quality benchmark",
        }

    from app.core.database import SessionLocal
    from app.models.dataset import Dataset
    from app.services.enrichment_service import enrich_dataset

    db = SessionLocal()
    results = []
    total_latency_s = 0.0

    try:
        for dataset_name, baseline in HUMAN_BASELINES.items():
            ds = db.query(Dataset).filter(Dataset.name == dataset_name).first()
            if not ds:
                results.append({"dataset": dataset_name, "skipped": True, "reason": "not found in DB"})
                continue

            original_desc = ds.business_description
            original_tags = [t.tag for t in ds.tags]

            t0 = time.perf_counter()
            try:
                enrichment = enrich_dataset(db, ds.id)
                db.commit()
            except Exception as e:
                results.append({"dataset": dataset_name, "error": str(e)[:120]})
                continue
            latency_s = time.perf_counter() - t0
            total_latency_s += latency_s

            ai_desc = enrichment.get("business_description", "")
            ai_tags = enrichment.get("tags", [])
            human_desc = baseline["business_description"]
            expected_tags = baseline["expected_tags"]

            rouge = _rouge_l(ai_desc, human_desc)
            tag_rel = _tag_relevance(ai_tags, expected_tags)

            results.append({
                "dataset": dataset_name,
                "latency_s": round(latency_s, 2),
                "rouge_l": rouge,
                "tag_relevance": tag_rel,
                "ai_description_len": len(ai_desc),
                "human_description_len": len(human_desc),
                "ai_tags": ai_tags,
                "expected_tags": expected_tags,
                "ai_description_preview": ai_desc[:150] + "..." if len(ai_desc) > 150 else ai_desc,
            })

            # Restore original
            ds.business_description = original_desc
            from app.models.dataset import DatasetTag
            db.query(DatasetTag).filter(DatasetTag.dataset_id == ds.id).delete()
            for tag in original_tags:
                db.add(DatasetTag(dataset_id=ds.id, tag=tag))
            db.flush()
            db.commit()

    finally:
        db.close()

    valid = [r for r in results if not r.get("skipped") and not r.get("error")]
    avg_rouge_f1 = round(sum(r["rouge_l"]["f1"] for r in valid) / len(valid), 4) if valid else 0.0
    avg_tag_rel = round(sum(r["tag_relevance"] for r in valid) / len(valid), 4) if valid else 0.0
    avg_latency = round(total_latency_s / len(valid), 2) if valid else 0.0
    roi_minutes_saved = round(len(valid) * MANUAL_EFFORT_MINUTES_PER_DATASET - total_latency_s / 60, 1)

    return {
        "test": "enrichment_quality",
        "n_datasets": len(valid),
        "avg_rouge_l_f1": avg_rouge_f1,
        "avg_tag_relevance": avg_tag_rel,
        "avg_latency_s": avg_latency,
        "total_latency_s": round(total_latency_s, 2),
        "roi_minutes_saved": roi_minutes_saved,
        "manual_effort_assumed_min": MANUAL_EFFORT_MINUTES_PER_DATASET,
        "per_dataset": results,
        "pass": avg_rouge_f1 >= 0.40 and avg_tag_rel >= 0.50,
        "targets": {"rouge_l_f1": "≥ 0.40", "tag_relevance": "≥ 0.50"},
    }


def _print_results(r: dict) -> None:
    print("\n" + "=" * 60)
    print("  B3: Metadata Enrichment Quality")
    print("=" * 60)

    if r.get("skipped"):
        print(f"  SKIP — {r.get('reason')}")
        return

    status = "PASS" if r.get("pass") else "FAIL"
    print(f"  [{status}] enrichment_quality  ({r['n_datasets']} datasets)")
    print(f"    Avg ROUGE-L F1     : {r['avg_rouge_l_f1']:.3f}  (target >= 0.40)")
    print(f"    Avg Tag Relevance  : {r['avg_tag_relevance']:.1%}  (target >= 50%)")
    print(f"    Avg Latency        : {r['avg_latency_s']:.1f}s/dataset")
    print(f"    ROI (time saved)   : {r['roi_minutes_saved']:.1f} min vs manual ({r['manual_effort_assumed_min']} min/dataset)")
    print()

    for item in r.get("per_dataset", []):
        if item.get("skipped") or item.get("error"):
            print(f"    [{item['dataset']}] — {item.get('reason', item.get('error', ''))}")
        else:
            rouge_f1 = item["rouge_l"]["f1"]
            tag_r = item["tag_relevance"]
            print(f"    [{item['dataset']}]  ROUGE-L={rouge_f1:.3f}  tags={tag_r:.1%}  latency={item['latency_s']:.1f}s")


def main():
    result = run_enrichment_benchmark()
    _print_results(result)

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / "enrichment.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n  Results saved to {out}")
    return result


if __name__ == "__main__":
    main()
