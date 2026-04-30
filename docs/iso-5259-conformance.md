# ISO/IEC 5259 Conformance Self-Assessment

**Subject**: AI20K Data Catalog v0.1 — AI-Readiness module
**Standard**: ISO/IEC 5259:2024 — *Artificial intelligence — Data quality for analytics and machine learning (ML)* (parts 1–6)
**Date**: 2026-04-30
**Phase coverage**: Phases 0–5 implemented

This document is a **self-assessment** (not certified). It maps each measure
shipped in the readiness registry to the ISO/IEC 5259 clause it satisfies,
and records which measures are computed vs asserted.

## Summary

- **Total measures**: 18 (Phase 0–4)
- **Pillars**: A (4) · B (4) · C (3) · D (3) · E (4)
- **Methods**: 14 computed · 4 asserted · 0 inferred
- **5259 parts touched**: 5259-2 (measures) · 5259-3 (process) · 5259-5 (governance)
- **Conformance estimate**: ~60% of 5259-2 §6–§8 catalog covered

## Mapping table

| Measure code | Pillar | Method | ISO/IEC 5259 clause | Other standards |
|---|---|---|---|---|
| `completeness.record` | A | computed | 5259-2:6.3.1 (record completeness) | ISO 25012 completeness |
| `completeness.attribute` | A | computed | 5259-2:6.3.2 (attribute completeness) | — |
| `uniqueness.pk` | A | computed | 5259-2:6.7.1 (uniqueness — keys) | — |
| `currentness.freshness` | A | computed | 5259-2:6.5 (currentness) | — |
| `findable.identifier` | B | computed | 5259-2:7.1 (identification) | FAIR F1 |
| `findable.indexed` | B | computed | 5259-2:7.1 (findability) | FAIR F2 |
| `understandable.business_desc` | B | computed | 5259-2:7.2 (understandability) | FAIR R1 |
| `understandable.column_docs` | B | computed | 5259-2:7.2.1 (semantic docs) | — |
| `governance.owner` | C | computed | 5259-5:5.2 (ownership / accountability) | PDPD art.41 |
| `governance.lineage_completeness` | C | computed | 5259-2:7.4 (traceability) | ISO 25012 traceability |
| `governance.review_cadence` | C | computed | 5259-3:6.3 (quality review) | — |
| `risk.privacy.pii_detected` | D | computed | 5259-2:6.9 (precision/risk) | PDPD art.20, GDPR art.35, NIST AI RMF privacy_enhanced |
| `risk.privacy.consent` | D | asserted | 5259-3:6.5 (consent records) | PDPD art.17, GDPR art.6 |
| `risk.security.access_control` | D | asserted | 5259-5:5.4 (access control) | PDPD art.27, ISO 27001 A.9.4 |
| `ml.volume_sufficiency` | E | computed | 5259-2:8.2 (volume) | — |
| `ml.reproducibility` | E | computed | 5259-2:8.5 (reproducibility) | EU AI Act art.10.4 |
| `ml.drift.feature` | E | computed | 5259-2:8.4 (drift) | NIST AI RMF valid_reliable |
| `ml.balance` | E | computed | 5259-2:8.3 (representativeness) | NIST AI RMF fairness |

## Process conformance (5259-3, 5259-5)

| 5259 requirement | Implementation | Phase |
|---|---|---|
| §3.2 — Quality management role separation | Roles `data_steward`, `dqo`, `auditor`, `admin` (RBAC) | P2 |
| §3.4 — Quality review cadence by sensitivity | SLA per sensitivity (1mo restricted → 12mo public) + cron | P2 |
| §4.1 — Quality measure registry | `readiness_measures` table, 18 entries seeded | P0–P4 |
| §4.3 — Per-use-case profile weighting | 4 profiles (`ml_training`, `ml_inference`, `analytics_bi`, `exploration`) | P0 |
| §5.1 — Audit trail | `audit_logs` + Phase 5 query endpoint | P5 |
| §5.2 — Lifecycle states | `draft → computed → reviewed → certified → in_use → expired` state machine | P2 |
| §5.4 — Certification authority + signing | `cert_authority` rules + ReportLab PDF + tiered authority | P2 |

## Aggregation methodology (5259-2 §9)

| 5259 requirement | Our approach |
|---|---|
| §9.1 — Multi-measure roll-up | Weakest-link tier (`min(pillar_tiers)`) + weighted score |
| §9.2 — Critical-failure rule (veto) | `is_hard_veto` measures with `requires` cross-measure dependency |
| §9.3 — Use-case-aware weighting | Profile-driven (`pillar_weights` × `measure_weights`) |
| §9.4 — Confidence/uncertainty | Stored on assessment row; not yet propagated to UI (Phase 6) |

## Gaps (acknowledged non-conformance)

| Gap | Why deferred | Target |
|---|---|---|
| Real source data scanning | Requires source connection rollout per dataset (security review needed per source) | Phase 4 partial; full Phase 6 |
| Fairness across protected attrs (5259-2 §8.3 deeper) | Needs declared protected attributes per column | Phase 6 |
| Certified third-party audit | Self-assessment only; no external auditor engaged | Out of MVP scope |
| Concept drift (label drift) (5259-2 §8.4) | We compute feature drift via PSI; label drift needs labelled outcomes | Phase 6 |
| Confidence propagation in UI | Stored but not surfaced | Phase 6 |

## Compliance frameworks indexed

Each measure is also tagged for these external frameworks (queryable via
`/api/v1/readiness/datasets/{id}/compliance?framework=…`):

- **Vietnam PDPD** (Decree 13/2023): art.2.5, 17, 20, 27, 41
- **GDPR**: art.4, 6, 35
- **EU AI Act**: art.10.4
- **NIST AI RMF 1.0**: privacy_enhanced, secure_resilient, valid_reliable, fairness
- **PCI-DSS**: 3.4
- **ISO/IEC 27001**: A.9.4
- **FAIR**: F1, F2, R1
- **ISO/IEC 25012**: completeness, traceability

## Verification commands

```bash
# Count measures registered
psql ai20k -c "SELECT pillar, COUNT(*) FROM readiness_measures GROUP BY pillar ORDER BY pillar;"

# Verify compliance tag indexing
psql ai20k -c "SELECT unnest(compliance_tags) AS tag, COUNT(*) FROM readiness_measures GROUP BY tag ORDER BY tag;"

# Run conformance self-tests
pytest backend/tests/test_readiness_v2_phase0.py -v   # registry shape
pytest backend/tests/test_readiness_v2_phase4.py -v   # PSI math
```

## Re-assessment cadence

This document should be re-validated:
- Whenever a new measure is added to the registry
- After any change to `tier_thresholds` or `veto_condition`
- Quarterly review by DQO

— *End of self-assessment*
