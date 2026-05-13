# Benchmark Results — AI Data Catalog & Governance Platform

> Generated: 2026-05-13 15:00 UTC

## Executive Summary

| # | Benchmark | Status | Key Metric |
|---|-----------|--------|------------|
| B1 | Sensitivity Classification Accuracy | ✅ PASS | Accuracy=100.0% PII-Recall=100.0% |
| B2 | Readiness Assessment Reliability | ✅ PASS | Max delta=0.0 violations=0 |
| B3 | Metadata Enrichment Quality | ❌ FAIL | ROUGE-L=0.278 |
| B4 | Performance & Throughput | ✅ PASS | Readiness P95=26.1ms |
| B5 | Governance Impact | ✅ PASS | Classification +100.0% |

---

## B1: Sensitivity Classification Accuracy

**Ground truth dataset**: 30 hand-labeled cases across 4 sensitivity labels.
**Rules-only classifier** (deterministic, no LLM):

| Label | Precision | Recall | F1 | Support |
|-------|-----------|--------|----|---------|
| public | 1.000 | 1.000 | 1.000 | 7 |
| internal | 1.000 | 1.000 | 1.000 | 7 |
| confidential | 1.000 | 1.000 | 1.000 | 10 |
| restricted | 1.000 | 1.000 | 1.000 | 6 |

- **Overall Accuracy**: 100.0%  (target ≥ 85%)
- **PII Recall** (confidential + restricted): 100.0%  (target ≥ 95%)
- **Misclassified**: 0 / 30 cases

**Hybrid classifier** (rules + GPT-4o-mini):
- Overall Accuracy: 90.0%
- PII Recall: 100.0%
- Latency P95: 6771.126ms

---

## B2: Readiness Assessment Reliability

### A. Idempotency Test

- **Dataset**: inv_warehouses (id=25)
- **Runs**: 10
- **Scores**: [48.91, 48.91, 48.91, 48.91, 48.91, 48.91, 48.91, 48.91, 48.91, 48.91]
- **Std Dev**: 0.0  Max Delta: 0.0  (target < 1.0)
- **Result**: ✅ PASS

### B. Monotonicity Test

- **Baseline**: overall=48.91  pillar_B=92.0
- **After desc added**: overall=48.91  pillar_B=92.0
- **After tags added**: overall=51.31
- **Violations**: 0  (target = 0)
- **Result**: ✅ PASS

### C. Cross-Profile Test
- **Profiles tested**: 4
- **Score range**: {'min': 36.25, 'max': 58.87, 'variance': 22.62}

---

## B3: Metadata Enrichment Quality

| Metric | Value | Target |
|--------|-------|--------|
| Avg ROUGE-L F1 | 0.278 | ≥ 0.40 |
| Avg Tag Relevance | 12.0% | ≥ 50% |
| Avg Latency | 2.5s | < 10s |
| ROI (time saved) | 100 min | vs 20 min/dataset manual |

---

## B4: Performance & Throughput

| Test | Mean | P50 | P95 | Target | Status |
|------|------|-----|-----|--------|--------|
| Readiness Assessment | 23ms | 23ms | 26ms | < 30 000ms | ✅ |
| Rules Classification | 0ms | 0ms | 0ms | < 500ms | ✅ |
| LLM Classification | 5578ms | 5794ms | 6239ms | < 20 000ms | ✅ |

---

## B5: Governance Impact — Before vs After AI Pipeline

| Metric | Before | After | Delta |
|--------|--------|-------|-------|
| Classification Coverage | 0.0% | 100.0% | +100.0% |
| Description Coverage | 0.0% | 28.6% | +28.6% |
| Avg Readiness Score | 0.0 | 41.23 | +41.23 |
| Open Violations | 0 | 17 | — |

### PII Risk Coverage Scan

- Datasets scanned: **14**
- PII risk detected: **6** (42.9%)
- Restricted-level detected: **1**
  - `crm_customers` → **confidential** (5 signals)
  - `oms_payments` → **restricted** (1 signals)
  - `oms_shipping` → **confidential** (1 signals)
  - `oms_orders` → **confidential** (1 signals)
  - `crm_interactions` → **confidential** (2 signals)
  - `crm_campaigns` → **confidential** (1 signals)

---

_Benchmark suite: A20-App-024 AI Data Catalog & Governance Platform_