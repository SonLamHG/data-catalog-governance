# ADR 0001 — AI-Readiness v2 (ISO/IEC 5259-aligned)

- **Status**: Accepted
- **Date**: 2026-04-29
- **Phase**: 0 (Foundation)
- **Stakeholders**: Tech Lead, Data Steward, DQO (TBA), Product Owner

## Context

The current AI-Readiness feature uses a custom 5-dimension model
(`findable / understandable / accessible / trustworthy / safe`) labeled in
code as "DAMA" — but the labeling is misleading: actual DAMA quality
dimensions (accuracy, completeness, consistency, integrity, timeliness,
uniqueness, validity) differ entirely.

Symptoms:

- Cannot claim alignment with any external standard (audit, EU AI Act,
  enterprise customer due diligence).
- Score 0-100 has no defensible methodology — only counts metadata
  checkboxes.
- No measurement of **actual** data quality: completeness/accuracy/
  consistency live at the metadata level, never at the data-row level.
- Privacy = 1 sensitivity label; no PII detection, retention policy, or
  consent tracking.
- No fairness, drift, or representativeness signals — fundamental gaps
  for AI/ML readiness.

## Decisions

We adopt a layered standards strategy with **ISO/IEC 5259** as the
backbone, augmented by NIST AI RMF, FAIR, and Vietnamese PDPD.

### Q1 — Data scanning approach

**Decision**: **Sample-based profiling sandbox (option C)** for Phase 1;
push-model agent (option D) reserved for Phase 4 if data residency
requirements demand.

**Why**: full source connection (option B) raises credential/network
risk that exceeds Phase 1 ROI; metadata-only (option A) makes Pillar A
all `asserted`, defeating the purpose. Sample size capped at 100k rows
(or 1% of dataset, whichever is smaller), stratified by `created_at`,
TTL 24h, ephemeral profiling DB.

**Implementation**: `docker-compose.profiling.yml` provisions a
dedicated Postgres on port 5434 with `samples.*` schema +
`sample_registry` lifetime tracking. Catalog backend has **no write
access**.

### Q2 — Compliance scope

**Decision**: tier compliance by go-to-market stage.

| Tier | When | Frameworks |
|---|---|---|
| 1 (must, Phase 1-2) | Always | ISO/IEC 5259 + Vietnam PDPD (Decree 13/2023) |
| 2 (should, Phase 3) | Likely | GDPR Article 5/6 + PCI-DSS if payment |
| 3 (if applicable) | EU/SOC 2 | EU AI Act Art.10, SOC 2 Type II |

**Why**: avoid over-engineering to EU AI Act before there is a
go-to-market driver (the Annex III conformity assessment is heavy).
PDPD applies because we operate in Vietnam.

**Implementation**: each `readiness_measure.compliance_tags` (text array)
maps to one or more controls (e.g.,
`['iso_5259-2:6.3.1', 'iso_25012:completeness', 'pdpd:art20']`). The
compliance report engine (Phase 3) joins on these tags rather than
hard-coding per-framework logic.

### Q3 — Profile-driven scoring

**Decision**: **Profile-driven with one default profile** (option D).

**Why**: same dataset can be excellent for BI but unsuitable for ML
training. A universal score hides these distinctions and produces false
confidence. The default profile keeps the simple-case UX (one badge per
dataset in catalog list); power users can swap profiles in detail view.

**Implementation**: 4 profiles seeded — `ml_training`, `ml_inference`,
`analytics_bi` (default), `exploration`. Each defines `pillar_weights`
(must sum to 1.0) and per-measure `measure_weights` overrides. Measures
are computed once per assessment; aggregation per profile is cheap
(in-memory).

### Q4 — Tier vs Score aggregation

**Decision**: **Hybrid (option E)** — tier = weakest-link, score =
weighted, plus hard-veto for critical risk measures.

- `tier = min(pillar_tiers)` — qualification semantic
- `score = Σ measure_score × weight` — progress semantic
- `hard_veto`: a measure marked `is_hard_veto=true` with failed
  `veto_condition` → assessment tier forced to 0 regardless of other
  scores. Initial veto rules:
  - PII detected without consent or DPIA
  - Confidential/restricted dataset without RBAC enforced

**Why**: weighted-only hides safety gaps; weakest-link only is harsh
without a progress signal. Hybrid lets dashboards show tier (qualifier)
and progress (score) simultaneously.

### Q5 — Certification authority

**Decision**: **Tiered authority + sensitivity gate (option E)**.

| Target tier | Sensitivity | Certifier |
|---|---|---|
| 1, 2 | public/internal | Steward |
| 1, 2 | confidential/restricted | Steward + DQO co-sign |
| 3, 4 | any | DQO |
| 5 | any | DQO + Executive (CTO/CDO) |

Certificates have an expiry date = SLA per sensitivity:
public 12mo, internal 6mo, confidential 3mo, restricted 1mo. On
expiry, auto-downgrade tier by 1 + create violation.

**Implementation**: `cert_authority.py` rules engine (Phase 2). Adds
`dqo`, `auditor` roles to RBAC. Existing `data_steward` and `admin` roles
unchanged.

### Q6 — Drift baseline ownership

**Decision**: **Auto-baseline + Steward override (option C)** Phase 1
(when baseline first applies); rolling-window mode (option D) added in
Phase 4 for streaming sources.

- Baseline auto-created after **3 successful profiles** (median picked to
  reduce outlier noise).
- Steward can promote any later snapshot as new baseline (reason
  required).
- Drift > threshold for 3 consecutive runs → violation + ping owner.
- `dataset.drift_baseline_owner_id` (added Phase 4) names accountable
  party.

**Why**: pure manual is forgotten; pure auto risks first-load anomalies
becoming permanent baseline. Hybrid with median + 3-snapshot warmup is
defensible.

### Q7 — Build vs buy

**Decision**: **Build-on-OSS, no reinvent**.

| Concern | OSS choice | Notes |
|---|---|---|
| PII detection | Microsoft Presidio + custom Vietnamese recognizers | CMND/CCCD, VN phones, MST, license plate |
| Data validation | Great Expectations | Mature, JSON expectations |
| Drift detection | Evidently AI | Free, Python lib, JSON output easy to map |
| Profiling | DataProfiler (Capital One) for scaled scan, ydata-profiling for ad-hoc reports | |
| Certificate PDF | ReportLab | |
| Scheduler | Celery + Redis | already-deployable on existing infra |

Avoid Monte Carlo / Whylabs SaaS until Phase 5 unless scale demands.
Adapter pattern: every external tool's output normalized into our
`MeasureResult` so we can swap without UI/API churn.

## Rejected alternatives

- **DAMA DMBOK as primary framework**: still strong for analytics, but
  ML-specific characteristics (drift, bias, representativeness) absent.
  ISO 5259-2 §8 covers these.
- **Build everything ourselves**: PII regexes, drift math, validation
  engines all have rich OSS — reinventing wastes 2-3 months.
- **Single universal score**: simpler UX but indefensible (recommended
  against in Q3 analysis).
- **Steward-only certification**: bottleneck risk for restricted data;
  no separation of concerns.

## Consequences

### Positive

- Defensible against external audit + customer data due diligence.
- Profile flexibility means same catalog serves BI, ML, exploration use
  cases without forcing one mental model.
- Clear migration path: legacy v1 endpoints stay alive until Phase 5
  cutover, no breaking change to existing FE.
- Compliance mapping via `compliance_tags` decouples measures from
  framework regulations — adding a new framework = adding tags, not
  rewriting code.

### Negative / Risks

- 35 measures (eventually) is a lot — mitigation: start with 15
  essentials (Phase 0 seed), expand by demand.
- Profiling sandbox needs separate DB infra + security review for
  source credential handling.
- LLM cost: `inferred` measures call OpenAI on-demand only, cached
  aggressively.
- Dual-system parallelism (v1+v2) for ~5 phases — code complexity
  during migration window.

## Phase 0 deliverables (this ADR's scope)

- 5 new tables (migration `e1f2a3b4c5d6`)
- 5 SQLAlchemy models, 6 Pydantic schemas + enums
- Measure registry skeleton (15 essentials)
- Idempotent seed script
- Adapter API: `?version=v2` returns new shape, default v1 unchanged
- Profiling sandbox docker-compose (Postgres on 5434)
- Frontend feature flag `READINESS_V2` (default off)
- This ADR

## References

- ISO/IEC 5259-1..6:2024 — AI Data Quality
- ISO/IEC 25012:2008 — Data Quality Model
- NIST AI RMF 1.0 (Jan 2023)
- EU AI Act Article 10 (Data Governance)
- Decree 13/2023/NĐ-CP (Vietnam PDPD)
- Wilkinson et al. 2016 — FAIR Guiding Principles
- Gebru et al. 2018 — Datasheets for Datasets
