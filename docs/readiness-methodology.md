# AI-Readiness v2 — Methodology Reference

**Audience**: Data Stewards, DQOs, Auditors, ML Engineers, Product Stakeholders
**Companion docs**: `iso-5259-conformance.md`, `v1-to-v2-cutover.md`,
`adr/0001-ai-readiness-v2.md`

This is the canonical explainer for **how readiness is computed and what each
score means**. Use it when:
- onboarding new stewards
- explaining results to ML engineers asking "why is my dataset Tier 1?"
- preparing audit responses
- debugging unexpected scores

## 1. The 5-pillar model

Every dataset is evaluated across 5 pillars:

| Pillar | Name | Standard | Measures (Phase 0–4) |
|---|---|---|---|
| A | Intrinsic Data Quality | ISO/IEC 5259-2 §6 | 4 |
| B | Documentation & Findability | ISO/IEC 5259-2 §7, FAIR | 4 |
| C | Governance & Trust | DAMA, ISO 5259-3, -5 | 3 |
| D | AI Risk Readiness | NIST AI RMF, EU AI Act, PDPD | 3 |
| E | ML Operational Fitness | ISO/IEC 5259-2 §8 | 4 |

This is a **layered model**: a dataset can be excellent at one pillar and still
gated by another. Pillar C and D are typical bottlenecks for production ML.

## 2. Two outputs per assessment: tier + score

We emit two numbers, intentionally:

| Output | Meaning | Computation |
|---|---|---|
| **Tier** (0–5) | "Is this dataset *qualified* for the chosen use case?" | `min(pillar_tiers)` (weakest-link) + hard-veto check |
| **Score** (0–100) | "How much *progress* has this dataset made?" | Weighted average across measures, weighted by profile |

The pair is necessary because:
- A "weakest-link tier" is **defensible** for safety/audit but punitive for
  visibility (a dataset 90% complete except 1 missing pillar drops to Tier 0).
- A weighted score on its own **hides risk** (PII without consent yields 60/100
  instead of "this cannot be used").

By showing both, dashboards can rank by score (climbing curve) while certify
gates use tier (yes/no qualifier).

## 3. Tier mapping (CMMI-inspired)

| Tier | Label | Meaning |
|---|---|---|
| 0 | Not Ready | Missing or critical gap; not usable |
| 1 | Initial | Some basics in place, ad-hoc |
| 2 | Managed | Process exists, partially documented |
| 3 | Defined | Standardised, repeatable |
| 4 | Quantified | Metrics tracked, drift detected |
| 5 | Optimized | Continuous improvement, high reproducibility |

**Score → Tier (default mapping)**: `{1: 20, 2: 40, 3: 60, 4: 80, 5: 95}`.
A score of 70 → Tier 3.

For "lower is better" measures (e.g. `currentness.freshness` in days, `ml.drift.feature`
in PSI), the mapping inverts.

## 4. Profile-driven weighting

The same dataset has **different scores per profile** because the same measure
matters more or less depending on use case.

### Pillar weights (must sum to 1.0)

| Profile | A | B | C | D | E | Use case |
|---|---|---|---|---|---|---|
| `ml_training` | 0.30 | 0.10 | 0.15 | 0.25 | 0.20 | Production model training |
| `ml_inference` | 0.35 | 0.10 | 0.15 | 0.30 | 0.10 | Online feature serving |
| `analytics_bi` *(default)* | 0.30 | 0.30 | 0.25 | 0.10 | 0.05 | Dashboards, reports |
| `exploration` | 0.15 | 0.40 | 0.30 | 0.10 | 0.05 | EDA, sandbox |

### Measure weight overrides

Each profile can boost specific measures (default weight = 1.0). Example:
`ml_training` boosts `risk.privacy.pii_detected` to 2.0 because PII risk
matters most when training models that may memorise inputs.

## 5. Hard-veto rules (critical safety gates)

Some measures **force tier = 0** when they fail, regardless of other scores.
Configured in registry via `is_hard_veto: true` + `veto_condition`.

### Veto condition shapes

| Shape | Meaning | Example |
|---|---|---|
| `{"requires": "<measure_code>"}` | Veto fires unless the named measure passes (score ≥ 50) | `pii_detected` requires `consent` |
| `{"applies_to_sensitivity": [...]}` | Veto only applies for matching sensitivity levels | `access_control` only on confidential/restricted |
| (no condition) | Veto fires when this measure's own score < 50 | — |

### Current veto rules (Phase 4)

| Measure | Veto fires when | Lift mechanism |
|---|---|---|
| `risk.privacy.pii_detected` | PII detected AND `risk.privacy.consent` not passing | Submit & approve a DPIA |
| `risk.security.access_control` | Confidential/restricted dataset without RBAC + classification | Assign owner + classify |

## 6. Lifecycle state machine

Each assessment progresses through states. UI surfaces these as a coloured badge.

```
computed ──> reviewed ──> certified ──> expired (UI nudges re-assess)
                ↑    │         │
                └──> rejected ─┘
```

- `rejected → reviewed` allowed when fix was metadata-only.
- `expired → reviewed` is fast-path re-cert when measures still pass.
- `re_assess` creates a fresh `computed` row, preserving audit history.

Allowed transitions enforced server-side (`lifecycle.py`); UI hides invalid
buttons; audit log records every transition.

### Certification authority (Q5 matrix)

| Target tier | Sensitivity | Required role |
|---|---|---|
| 1, 2 | public/internal | Steward |
| 1, 2 | confidential/restricted | Steward + DQO co-sign |
| 3, 4 | any | DQO |
| 5 | any | DQO + Executive (admin) co-sign |

### Certification expiry (auto-expire via SLA cron)

| Sensitivity | Validity |
|---|---|
| Public | 365 days |
| Internal | 180 days |
| Confidential | 90 days |
| Restricted | 30 days |

When expiry passes: state → `expired` → `PolicyViolation` created → owner notified.

## 7. Drift detection (Pillar E)

**Snapshots**: each assessment captures per-column distribution stats
(histogram for numeric, top-K value_counts for categorical). **No raw data**
is persisted.

**Baseline**: the *reference* snapshot for drift comparison.
- **Auto-baseline**: after the 3rd successful snapshot, the median-sized
  snapshot is auto-promoted (mitigates first-load anomalies).
- **Manual override**: Steward can promote any snapshot, requires reason ≥5
  chars (audit trail).

**Drift metric**: Population Stability Index (PSI), pure stdlib math.
Per column → averaged.

| PSI range | Severity | Interpretation |
|---|---|---|
| `< 0.1` | none | Stable |
| `0.1 – 0.25` | mild | Monitor |
| `≥ 0.25` | severe | Action required (re-train or investigate source) |

## 8. PII detection (Phase 3)

Regex-based, **stdlib only** (no Presidio / spaCy NER — saves ~500MB dep).

7 baseline recognizers:
| Type | Pattern | Lift evidence |
|---|---|---|
| `VN_ID` | 9 or 12 digits, word-boundary | DPIA |
| `VN_PHONE` | `+84`/`0` + valid mobile prefix | DPIA |
| `VN_TAX` | 10 or 13 digits | DPIA |
| `VN_PLATE` | `30A-12345` style | DPIA |
| `EMAIL` | RFC-ish | DPIA |
| `IPV4` | 4 octets 0-255 | DPIA |
| `CC_LAST4` | 4 digits + column-name required | PCI controls |

Two-stage detection:
1. **Column name hint** — column named `customer_email` flags EMAIL even with no sample data.
2. **Sample regex** — ≥30% of rows match → confirmed.

`name_required: true` recognizers (e.g. `CC_LAST4`) cannot be flagged by sample
alone (any 4-digit number would false-positive).

## 9. Compliance reporting

Each measure carries `compliance_tags` like
`['iso_5259-2:6.3.1', 'pdpd:art20']`. The mapper joins on framework prefix to
produce per-control status:

| Status | Definition |
|---|---|
| `conforms` | All mapped measures pass tier ≥ 3 |
| `partial` | At least one measure passes tier ≥ 2 |
| `gap` | All mapped measures tier < 2 |
| `not_applicable` | No measures map to this control |

Endpoint: `GET /api/v1/readiness/datasets/{id}/compliance?framework={code}`.
Supported framework codes: `pdpd`, `gdpr`, `iso_5259`, `iso_25012`, `iso_27001`,
`nist_ai_rmf`, `fair`, `pci_dss`, `eu_ai_act`.

## 10. Decision rationales (for audit)

| Why | Rationale |
|---|---|
| Why ISO/IEC 5259 as backbone? | Newest (2024), ML-specific, only standard covering both data quality and AI lifecycle |
| Why hybrid tier+score? | Tier protects safety (audit-defensible), score shows progress (motivates teams) |
| Why weakest-link aggregation? | Hides nothing; aligns with EU AI Act risk-based approach |
| Why hard-veto? | Some failures (PII without consent, restricted without RBAC) cannot be averaged away |
| Why profile-driven? | Same dataset can be Tier 4 for BI but Tier 0 for ML training — single score would mislead |
| Why regex PII (no Presidio)? | Vietnamese NER models weak; regex covers our high-confidence patterns; saves 500MB dep |
| Why stdlib PSI (no Evidently)? | Math is small; saves pandas + plotly transitive deps (~150MB); reproducible |
| Why "auto-baseline at 3 snapshots"? | First snapshot may be anomalous; 3 lets us pick median; 5+ deferred manual promotion |

## 11. Glossary

- **Measure** — single quantitative or boolean check (e.g. `completeness.record`)
- **Pillar** — group of 3-4 related measures (A-E)
- **Profile** — use-case configuration with pillar/measure weights
- **Tier** — 0-5 maturity level, weakest-link of pillar tiers
- **Score** — 0-100 weighted progress indicator
- **Veto** — rule that forces tier 0 regardless of scores
- **Snapshot** — per-column stats capture (NO raw data)
- **Baseline** — reference snapshot for drift comparison
- **DPIA** — Data Protection Impact Assessment (PDPD art.20 / GDPR art.35)
- **PSI** — Population Stability Index (drift metric)

— *End of methodology reference*
