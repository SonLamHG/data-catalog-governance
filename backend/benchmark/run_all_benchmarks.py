"""Master runner: execute all 5 benchmarks and generate BENCHMARK_RESULTS.md.

Run from backend/:
    python benchmark/run_all_benchmarks.py
    python benchmark/run_all_benchmarks.py --skip-llm   # skip LLM-dependent tests
    python benchmark/run_all_benchmarks.py --apply      # apply AI pipeline to unprocessed datasets
    python benchmark/run_all_benchmarks.py --n 5        # fewer perf runs
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

RESULTS_DIR = Path(__file__).parent / "results"
DOCS_DIR = Path(__file__).resolve().parents[2] / "docs"


def _run_b1(skip_llm: bool) -> dict:
    import benchmark.run_classification_benchmark as m
    cases = json.loads((Path(__file__).parent / "ground_truth_classification.json").read_text())
    results = {"rules_only": m.run_rules_only(cases)}
    if not skip_llm:
        results["hybrid"] = m.run_hybrid(cases)
    m._print_table(results["rules_only"])
    if "hybrid" in results and not results["hybrid"].get("skipped"):
        m._print_table(results["hybrid"])
    return results


def _run_b2(n_runs: int) -> dict:
    import benchmark.run_readiness_benchmark as m
    results = {
        "idempotency": m.run_idempotency(n_runs),
        "monotonicity": m.run_monotonicity(),
        "cross_profile": m.run_cross_profile(),
    }
    for r in results.values():
        m._print_results(r)
    return results


def _run_b3(skip_llm: bool) -> dict:
    if skip_llm:
        return {"skipped": True, "reason": "--skip-llm flag set"}
    import benchmark.run_enrichment_benchmark as m
    result = m.run_enrichment_benchmark()
    m._print_results(result)
    return result


def _run_b4(n: int, skip_llm: bool) -> dict:
    import benchmark.run_pipeline_benchmark as m

    results = {}
    results["readiness"] = m.bench_readiness(n)
    results["rules_classification"] = m.bench_rules_classification(n)
    if not skip_llm:
        results["llm_classification"] = m.bench_llm_classification(min(n, 10))
    for label, r in results.items():
        m._print_bench(label, r)
    return results


def _run_b6(skip_llm: bool) -> dict:
    import benchmark.run_cost_benchmark as m
    return m.main(no_llm=skip_llm)


def _run_b5(apply: bool) -> dict:
    import benchmark.run_governance_impact as m

    # Temporarily patch sys.argv to avoid argparse conflict
    orig_argv = sys.argv
    sys.argv = ["run_governance_impact.py"] + (["--apply"] if apply else [])
    result = m.main()
    sys.argv = orig_argv
    return result


def _fmt_pct(val) -> str:
    if val is None:
        return "N/A"
    return f"{val:.1%}" if isinstance(val, float) and val <= 1 else f"{val}%"


def _status(r: dict, key: str = "pass") -> str:
    if r.get("skipped"):
        return "SKIP"
    return "✅ PASS" if r.get(key) else "❌ FAIL"


def _generate_markdown(all_results: dict, run_at: str) -> str:
    b1 = all_results.get("b1", {})
    b2 = all_results.get("b2", {})
    b3 = all_results.get("b3", {})
    b4 = all_results.get("b4", {})
    b5 = all_results.get("b5", {})
    b6 = all_results.get("b6", {})

    b1_rules = b1.get("rules_only", {})
    b1_hybrid = b1.get("hybrid", {})
    b2_idm = b2.get("idempotency", {})
    b2_mono = b2.get("monotonicity", {})
    b4_read = b4.get("readiness", {})
    b4_rules = b4.get("rules_classification", {})
    b4_llm = b4.get("llm_classification", {})
    b5_delta = b5.get("delta", {}) if isinstance(b5, dict) else {}
    b5_before = b5.get("before", {}) if isinstance(b5, dict) else {}
    b5_after = b5.get("after", {}) if isinstance(b5, dict) else {}
    b5_pii = b5.get("pii_risk_scan", {}) if isinstance(b5, dict) else {}

    lines = [
        "# Benchmark Results — AI Data Catalog & Governance Platform",
        "",
        f"> Generated: {run_at}",
        "",
        "## Executive Summary",
        "",
        "| # | Benchmark | Status | Key Metric |",
        "|---|-----------|--------|------------|",
    ]

    # B1
    b1_acc = b1_rules.get("overall_accuracy", 0)
    b1_pii = b1_rules.get("pii_recall", 0)
    lines.append(
        f"| B1 | Sensitivity Classification Accuracy | {_status(b1_rules)} | "
        f"Accuracy={b1_acc:.1%} PII-Recall={b1_pii:.1%} |"
    )

    # B2
    b2_pass = b2_idm.get("pass", False) and b2_mono.get("pass", False)
    b2_delta = b2_idm.get("max_delta", "N/A")
    lines.append(
        f"| B2 | Readiness Assessment Reliability | {'✅ PASS' if b2_pass else '❌ FAIL'} | "
        f"Max delta={b2_delta} violations={b2_mono.get('violations', 'N/A')} |"
    )

    # B3
    b3_rouge = b3.get("avg_rouge_l_f1", "N/A")
    lines.append(
        f"| B3 | Metadata Enrichment Quality | {_status(b3)} | "
        f"ROUGE-L={b3_rouge if isinstance(b3_rouge, str) else f'{b3_rouge:.3f}'} |"
    )

    # B4
    b4_p95 = b4_read.get("p95_ms", "N/A")
    lines.append(
        f"| B4 | Performance & Throughput | {_status(b4_read)} | "
        f"Readiness P95={b4_p95}ms |"
    )

    # B5
    cls_delta = b5_delta.get("classification_coverage", {}).get("delta_pct", "N/A")
    lines.append(
        f"| B5 | Governance Impact | {'✅ PASS' if b5_delta else '❌ FAIL'} | "
        f"Classification +{cls_delta}% |"
    )

    # B6
    b6_token = b6.get("token_usage", {})
    b6_cls = b6_token.get("classification", {})
    b6_enr = b6_token.get("enrichment", {})
    b6_estimated = b6_token.get("estimated", False)
    lines.append(
        f"| B6 | AI Cost Analysis | {'✅ PASS' if b6_token else 'SKIP'} | "
        f"Cls=${b6_cls.get('avg_cost_usd', 0):.6f}/call{'*' if b6_estimated else ''} "
        f"Enr=${b6_enr.get('avg_cost_usd', 0):.6f}/call{'*' if b6_estimated else ''} |"
    )

    lines += [
        "",
        "---",
        "",
        "## B1: Sensitivity Classification Accuracy",
        "",
        f"**Ground truth dataset**: 30 hand-labeled cases across 4 sensitivity labels.",
        f"**Rules-only classifier** (deterministic, no LLM):",
        "",
        f"| Label | Precision | Recall | F1 | Support |",
        f"|-------|-----------|--------|----|---------|",
    ]
    for label in ["public", "internal", "confidential", "restricted"]:
        m = b1_rules.get("per_class", {}).get(label, {})
        lines.append(
            f"| {label} | {m.get('precision', 0):.3f} | {m.get('recall', 0):.3f} | "
            f"{m.get('f1', 0):.3f} | {m.get('support', 0)} |"
        )
    lines += [
        "",
        f"- **Overall Accuracy**: {b1_rules.get('overall_accuracy', 0):.1%}  (target ≥ 85%)",
        f"- **PII Recall** (confidential + restricted): {b1_rules.get('pii_recall', 0):.1%}  (target ≥ 95%)",
        f"- **Misclassified**: {len(b1_rules.get('misclassified', []))} / 30 cases",
    ]

    if b1_hybrid and not b1_hybrid.get("skipped"):
        lines += [
            "",
            f"**Hybrid classifier** (rules + GPT-4o-mini):",
            f"- Overall Accuracy: {b1_hybrid.get('overall_accuracy', 0):.1%}",
            f"- PII Recall: {b1_hybrid.get('pii_recall', 0):.1%}",
            f"- Latency P95: {b1_hybrid.get('latency_ms', {}).get('p95', 'N/A')}ms",
        ]

    lines += [
        "",
        "---",
        "",
        "## B2: Readiness Assessment Reliability",
        "",
        "### A. Idempotency Test",
        "",
        f"- **Dataset**: {b2_idm.get('dataset_name', 'N/A')} (id={b2_idm.get('dataset_id', 'N/A')})",
        f"- **Runs**: {b2_idm.get('n_runs', 'N/A')}",
        f"- **Scores**: {b2_idm.get('scores', [])}",
        f"- **Std Dev**: {b2_idm.get('std_dev', 'N/A')}  Max Delta: {b2_idm.get('max_delta', 'N/A')}  (target < 1.0)",
        f"- **Result**: {_status(b2_idm)}",
        "",
        "### B. Monotonicity Test",
        "",
        f"- **Baseline**: overall={b2_mono.get('baseline', {}).get('overall', 'N/A')}  pillar_B={b2_mono.get('baseline', {}).get('pillar_B', 'N/A')}",
        f"- **After desc added**: overall={b2_mono.get('after_description_added', {}).get('overall', 'N/A')}  pillar_B={b2_mono.get('after_description_added', {}).get('pillar_B', 'N/A')}",
        f"- **After tags added**: overall={b2_mono.get('after_tags_added', {}).get('overall', 'N/A')}",
        f"- **Violations**: {b2_mono.get('violations', 'N/A')}  (target = 0)",
        f"- **Result**: {_status(b2_mono)}",
        "",
        "### C. Cross-Profile Test",
        f"- **Profiles tested**: {all_results.get('b2', {}).get('cross_profile', {}).get('profiles_tested', 'N/A')}",
        f"- **Score range**: {all_results.get('b2', {}).get('cross_profile', {}).get('score_range', {})}",
        "",
        "---",
        "",
        "## B3: Metadata Enrichment Quality",
        "",
    ]

    if b3.get("skipped"):
        lines.append(f"_Skipped: {b3.get('reason')}_")
    else:
        lines += [
            f"| Metric | Value | Target |",
            f"|--------|-------|--------|",
            f"| Avg ROUGE-L F1 | {b3.get('avg_rouge_l_f1', 0):.3f} | ≥ 0.40 |",
            f"| Avg Tag Relevance | {b3.get('avg_tag_relevance', 0):.1%} | ≥ 50% |",
            f"| Avg Latency | {b3.get('avg_latency_s', 0):.1f}s | < 10s |",
            f"| ROI (time saved) | {b3.get('roi_minutes_saved', 0):.0f} min | vs {b3.get('manual_effort_assumed_min', 20)} min/dataset manual |",
        ]

    lines += [
        "",
        "---",
        "",
        "## B4: Performance & Throughput",
        "",
        "| Test | Mean | P50 | P95 | Target | Status |",
        "|------|------|-----|-----|--------|--------|",
    ]
    for key, label, target in [
        ("readiness", "Readiness Assessment", "< 30 000ms"),
        ("rules_classification", "Rules Classification", "< 500ms"),
        ("llm_classification", "LLM Classification", "< 20 000ms"),
    ]:
        r = b4.get(key, {})
        if r.get("skipped"):
            lines.append(f"| {label} | — | — | — | {target} | SKIP |")
        else:
            st = "✅" if r.get("pass") else "❌"
            lines.append(
                f"| {label} | {r.get('mean_ms', 0):.0f}ms | {r.get('p50_ms', 0):.0f}ms | "
                f"{r.get('p95_ms', 0):.0f}ms | {target} | {st} |"
            )

    lines += [
        "",
        "---",
        "",
        "## B5: Governance Impact — Before vs After AI Pipeline",
        "",
        "| Metric | Before | After | Delta |",
        "|--------|--------|-------|-------|",
    ]

    def _row(label, before_val, after_val, delta_val):
        return f"| {label} | {before_val} | {after_val} | {delta_val} |"

    cls_cov = b5_delta.get("classification_coverage", {})
    desc_cov = b5_delta.get("description_coverage", {})
    read_score = b5_delta.get("readiness_score", {})
    lines += [
        _row("Classification Coverage",
             f"{cls_cov.get('before_pct', 0)}%",
             f"{cls_cov.get('after_pct', 0)}%",
             f"+{cls_cov.get('delta_pct', 0)}%"),
        _row("Description Coverage",
             f"{desc_cov.get('before_pct', 0)}%",
             f"{desc_cov.get('after_pct', 0)}%",
             f"+{desc_cov.get('delta_pct', 0)}%"),
        _row("Avg Readiness Score",
             f"{read_score.get('before', 0)}",
             f"{read_score.get('after', 0)}",
             f"+{read_score.get('delta', 0)}"),
        _row("Open Violations", "0", str(b5_delta.get("violations_detected", "N/A")), "—"),
    ]

    if b5_pii:
        lines += [
            "",
            "### PII Risk Coverage Scan",
            "",
            f"- Datasets scanned: **{b5_pii.get('total_datasets_scanned', 0)}**",
            f"- PII risk detected: **{b5_pii.get('pii_risk_detected', 0)}** ({b5_pii.get('pii_coverage_pct', 0)}%)",
            f"- Restricted-level detected: **{b5_pii.get('restricted_detected', 0)}**",
        ]
        for item in b5_pii.get("pii_datasets", [])[:8]:
            lines.append(f"  - `{item['dataset']}` → **{item['label']}** ({item['pii_signals']} signals)")

    # B6 section
    b6_proj = b6.get("scale_projections", [])
    b6_model_cmp = b6.get("model_comparison", [])
    lines += [
        "",
        "---",
        "",
        "## B6: AI Cost Analysis",
        "",
    ]
    if b6_token and not b6_token.get("skipped"):
        estimated_note = " *(estimated — no live API calls)*" if b6_token.get("estimated") else ""
        lines += [
            f"### Token Usage per Operation{estimated_note}",
            "",
            "| Operation | Model | Avg Prompt Tokens | Avg Completion Tokens | Avg Total | Cost/call |",
            "|-----------|-------|------------------|-----------------------|-----------|-----------|",
        ]
        for op in ["classification", "enrichment"]:
            d = b6_token.get(op, {})
            lines.append(
                f"| {op} | {d.get('model', 'N/A')} | {d.get('avg_prompt_tokens', 0):.0f} | "
                f"{d.get('avg_completion_tokens', 0):.0f} | {d.get('avg_total_tokens', 0):.0f} | "
                f"${d.get('avg_cost_usd', 0):.6f} |"
            )

        if b6_model_cmp:
            lines += [
                "",
                "### Model Comparison (classification task)",
                "",
                "| Model | Accuracy | PII Recall | P95 Latency | Cost/call | Mode |",
                "|-------|----------|------------|-------------|-----------|------|",
            ]
            for row in b6_model_cmp:
                acc = f"{row['accuracy']:.0%}" if row.get('accuracy') is not None else "N/A"
                pii = f"{row['pii_recall']:.0%}" if row.get('pii_recall') is not None else "N/A"
                lat = f"{row['p95_latency_ms']:.0f}ms" if row.get('p95_latency_ms') is not None else "async"
                lines.append(
                    f"| {row['model']} | {acc} | {pii} | {lat} | ${row.get('cost_per_call_usd', 0):.6f} | {row.get('notes', '')} |"
                )

        if b6_proj:
            lines += [
                "",
                "### Scale-Up Cost Projection",
                "",
                "> Assumptions: 1 classification + 1 enrichment at onboard; monthly re-scan = 1 classification/dataset.",
                "> Batch API saves 50%. Manual effort: 20 min/dataset × $40/hr analyst.",
                "",
                "| Scale | Datasets | Onboard Cost | Onboard (Batch) | Monthly Re-scan | Manual Equiv | ROI vs Manual |",
                "|-------|----------|-------------|-----------------|-----------------|-------------|---------------|",
            ]
            for p in b6_proj:
                roi = f"{p['roi_vs_manual_pct']:.1f}%" if p.get('roi_vs_manual_pct') is not None else "N/A"
                lines.append(
                    f"| {p['label']} | {p['datasets']:,} | ${p['onboard_cost_usd']:.2f} | "
                    f"${p['onboard_cost_batch_usd']:.2f} | ${p['monthly_rescan_cost_usd']:.4f} | "
                    f"${p['manual_equivalent_cost_usd']:.2f} | {roi} |"
                )

        pricing = b6.get("pricing_reference", {})
        if pricing:
            lines += [
                "",
                "### OpenAI Pricing Reference (2025-05)",
                "",
                "| Model | Input $/1M tokens | Output $/1M tokens |",
                "|-------|-------------------|-------------------|",
            ]
            for m, p in pricing.items():
                lines.append(f"| {m} | ${p['input']} | ${p['output']} |")

    lines += [
        "",
        "---",
        "",
        "_Benchmark suite: A20-App-024 AI Data Catalog & Governance Platform_",
    ]

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-llm", action="store_true")
    parser.add_argument("--apply", action="store_true",
                        help="Apply AI pipeline to unprocessed datasets in B5")
    parser.add_argument("--n", type=int, default=20)
    args = parser.parse_args()

    run_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print(f"\n{'='*60}")
    print(f"  FULL BENCHMARK SUITE — {run_at}")
    print(f"{'='*60}")

    all_results = {}
    RESULTS_DIR.mkdir(exist_ok=True)

    print("\n>>> B1: Classification Accuracy")
    all_results["b1"] = _run_b1(skip_llm=args.skip_llm)

    print("\n>>> B2: Readiness Reliability")
    all_results["b2"] = _run_b2(n_runs=min(args.n, 10))

    print("\n>>> B3: Enrichment Quality")
    all_results["b3"] = _run_b3(skip_llm=args.skip_llm)

    print("\n>>> B4: Performance")
    all_results["b4"] = _run_b4(n=args.n, skip_llm=args.skip_llm)

    print("\n>>> B5: Governance Impact")
    all_results["b5"] = _run_b5(apply=args.apply)

    print("\n>>> B6: AI Cost Analysis")
    all_results["b6"] = _run_b6(skip_llm=args.skip_llm)

    # Save raw JSON
    raw_out = RESULTS_DIR / "all_benchmarks.json"
    raw_out.write_text(json.dumps(all_results, indent=2, ensure_ascii=False), encoding="utf-8")

    # Generate markdown report
    md = _generate_markdown(all_results, run_at)
    DOCS_DIR.mkdir(exist_ok=True)
    md_out = DOCS_DIR / "BENCHMARK_RESULTS.md"
    md_out.write_text(md, encoding="utf-8")

    print(f"\n{'='*60}")
    print(f"  Raw results   : {raw_out}")
    print(f"  Markdown report: {md_out}")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
