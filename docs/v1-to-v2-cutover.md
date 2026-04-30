# v1 → v2 Cutover Plan

**Subject**: AI-Readiness API migration from v1 (legacy custom 5-dim) to
v2 (ISO/IEC 5259-aligned 18-measure model)
**Status**: Phase 5 — soft-deprecation in effect
**Sunset date**: **2026-12-31**

## TL;DR for API consumers

If your code calls `GET /api/v1/datasets/{id}/readiness` and reads
`dimension_scores[*]`, you're on v1. Switch to v2 by:

1. Either add `?version=v2` to the same URL, OR
2. Use the new endpoints under `/api/v1/readiness/*` (preferred — richer data).

Both v1 and v2 work today. v1 returns RFC 8594 deprecation headers —
your client should log/alert on these.

## Timeline

| Date | Phase | What changes |
|---|---|---|
| 2026-04-29 | Phase 0 launched | v2 schema landed; v1 untouched |
| 2026-05-13 (est) | Phase 1 launched | v2 compute available; FE still on v1 |
| 2026-05-27 (est) | Phase 2 launched | v2 governance + certification |
| 2026-06-30 (est) | Phase 3 launched | v2 PII + DPIA + compliance |
| 2026-07-29 (est) | Phase 4 launched | v2 ML/drift |
| **2026-04-30** | **Phase 5 (NOW)** | **v1 endpoints emit Sunset headers; logs usage** |
| 2026-09-01 | Migration window opens | All FE/internal clients move to v2 |
| 2026-12-15 | Final deprecation notice | Email all known v1 callers |
| **2026-12-31** | **Sunset** | v1 endpoints return `410 Gone` |
| 2027-Q1 | Cleanup | Drop legacy tables `readiness_assessments`, `readiness_dimension_scores` |

## What v1 returns (for reference)

```json
{
  "id": 42,
  "overall_score": 65.0,
  "current_level": "trustworthy",
  "confidence": 1.0,
  "dimension_scores": [
    {"dimension_name": "findable", "score": 75.0, "explanation": "..."},
    ...5 dims...
  ],
  "blocking_gaps_json": [...],
  "recommended_actions_json": [...],
  "model_version": "rules-v1",
  "review_status": "pending",
  ...
}
```

## What v2 returns

```json
{
  "id": 1234,
  "dataset_id": 1,
  "profile_id": 3,
  "profile_code": "analytics_bi",
  "tier": 3,
  "score": 75.5,
  "veto_failed": null,
  "pillar_scores": {
    "A": {"tier": 3, "score": 70.0, "measure_count": 4},
    "B": {"tier": 4, "score": 85.0, "measure_count": 4},
    "C": {"tier": 3, "score": 65.0, "measure_count": 3},
    "D": {"tier": 5, "score": 95.0, "measure_count": 3},
    "E": {"tier": 3, "score": 60.0, "measure_count": 4}
  },
  "state": "computed",
  "measure_results": [ /* 18 entries */ ],
  "computed_at": "2026-04-30T...",
  "has_veto": false
}
```

## Field mapping

| v1 field | v2 equivalent | Notes |
|---|---|---|
| `overall_score` | `score` | Both 0-100, but v2 weighting is profile-aware — values WILL differ |
| `current_level` (string) | `tier` (0-5 int) + `pillar_scores.*.tier` | Drop the string label; use numeric tier |
| `dimension_scores[].dimension_name` | `pillar_scores.{A,B,C,D,E}` | Old "5 dimensions" map roughly to pillars but NOT 1:1 |
| `dimension_scores[].score` | `pillar_scores.{X}.score` | — |
| `dimension_scores[].explanation` | `measure_results[].raw_value.reason` | More granular in v2 |
| `blocking_gaps_json` | Aggregate `measure_results[].raw_value` where tier < 3 | Replace UI logic |
| `recommended_actions_json` | Not 1:1; use `compliance_tags` + per-measure `evidence` | More structured |
| `model_version` | `computed_by` | v2 records the agent (system/user/llm) |
| `review_status` | `state` | New states: draft/computed/reviewed/certified/in_use/expired/rejected/re_certify_required |
| `confidence` | (not exposed, stored internally) | Phase 6 may surface |

## Migration recipes

### Recipe 1: simple progress bar

**v1 code:**
```ts
const r = await fetch(`/api/v1/datasets/${id}/readiness`).then(r => r.json());
showBar(r.overall_score);
```

**v2 code:**
```ts
const r = await fetch(`/api/v1/datasets/${id}/readiness?version=v2`)
  .then(r => r.json());
showBar(r.score);
showTierBadge(r.tier);  // bonus: tier badge
```

### Recipe 2: dimension breakdown chart

**v1 code:**
```ts
r.dimension_scores.forEach(d => bar(d.dimension_name, d.score));
```

**v2 code:**
```ts
Object.entries(r.pillar_scores).forEach(([pillar, ps]) =>
  bar(pillarLabel(pillar), ps.score)
);
```

### Recipe 3: trigger reassessment

**v1:** `POST /api/v1/ai/assess-readiness/{id}` (single profile, fixed)

**v2:** `POST /api/v1/readiness/datasets/{id}/assess`
```json
{ "profile_code": "ml_training" }
```
Returns full assessment in response (no need for follow-up GET).

### Recipe 4: review/approve flow

**v1:** `POST /api/v1/datasets/{id}/readiness/review` with `{review_status: "approved"}`

**v2:** Two steps + a certification:
1. `POST /api/v1/readiness/assessments/{id}/transition` → `{to_state: "reviewed"}`
2. `POST /api/v1/readiness/assessments/{id}/certify` → `{target_tier: 3, confirm_checklist: true}`

The v2 split exists because review (validates score) and certify (issues a
signed PDF with expiry + cert authority check) are different concerns.

## Detecting v1 usage

### Server-side log

Every v1 request now logs to logger `readiness.v1.usage`:
```
INFO readiness.v1.usage: v1_usage user=steward@example.com route=GET /datasets/{id}/readiness?version=v1
```

Configure your log aggregator to alert when v1 usage > 0 after 2026-09-01.

### Client-side check

Look for `Deprecation: true` and `Sunset: <date>` headers in responses.
Most HTTP clients log these by default.

### Audit query

```sql
-- Frequency of v1 calls (from audit_logs if you wire your client to log them)
SELECT date_trunc('day', created_at) AS day, COUNT(*)
FROM audit_logs
WHERE action LIKE 'v1.%'
GROUP BY 1
ORDER BY 1 DESC;
```

## Rollback procedure

If v2 has a critical bug after Phase 5:

1. **Disable v2 frontend flag**: set `NEXT_PUBLIC_READINESS_V2=false`,
   redeploy frontend. UI reverts to v1 visuals immediately.
2. **Keep v2 endpoints running** — they don't conflict with v1.
3. **Investigate via logs**: `grep "v2" backend.log | grep ERROR`.
4. **Revert specific phase migration if needed**:
   ```bash
   alembic downgrade -1   # roll back one migration at a time
   ```
   Each phase migration is reversible (verified during phase build).

DO NOT rollback by dropping `readiness_assessments_v2` or `readiness_measures` tables
without snapshotting them first — re-seeding will lose all certifications,
DPIAs, and snapshots.

## Cutover checklist (for the team executing 2026-12-31)

- [ ] Confirm v1 usage = 0 in logs for 30 consecutive days
- [ ] Email all known consumers 14 days before with cutover date
- [ ] Snapshot `readiness_assessments` + `readiness_dimension_scores` tables
      to `*_legacy_<date>` tables (audit retention)
- [ ] Change v1 endpoints to return `410 Gone` with body
      `{"error": "v1 sunset", "see": "/docs/v1-to-v2-cutover.md"}`
- [ ] Update `app/main.py` to remove the legacy router import
- [ ] Mark this doc with `Status: COMPLETE`
- [ ] Drop legacy tables (Phase 6 migration)

## FAQ

**Q: Will scores be the same after migration?**
A: No. v2 uses profile-aware weighting and 18 measures (vs 5 dims). Expect
some datasets to score higher (richer signal) and some lower (PII veto).
Stewards should review certification expiry on cutover day.

**Q: What about the "blocking_gaps" / "recommended_actions" lists?**
A: Reconstruct from v2 by filtering `measure_results` where `tier < 3` and
reading `raw_value.reason`. Phase 6 will likely add a top-level
`gaps_summary` field for backward visual compatibility.

**Q: Do existing v1 readiness reviews carry over?**
A: No. v2 uses a different lifecycle (state machine). Existing v1 review
records remain in `readiness_assessments` table for history but are not
read by v2 endpoints. Stewards should re-review newly created v2 assessments.

**Q: When will Pillars C/D/E be fully populated?**
A: Pillar C, D, E compute fns landed in Phases 2, 3, 4 respectively. As of
Phase 5 (today) all 18 measures are implemented.

— *End of cutover plan*
