# Policy Rules Management Setup Guide

## Quick Start

After applying the migrations and seeding, the violations feature now supports admin-configurable policy rules.

### 1. Run Database Migration

From `backend/` folder:

```bash
alembic upgrade head
```

This creates the `policy_rules` table.

### 2. Seed Initial Rules

```bash
python scripts/seed.py
```

This initializes all 6 policy rules (missing_owner_for_sensitive, unclassified_sensitivity, restricted_pending_review, stale_metadata, missing_lineage_high_readiness, missing_description_for_sensitive) with enabled=True and their default severities.

### 3. Access Admin UI

Navigate to `/admin/policy-rules` (requires admin role) to:
- **View** all policy rules with their current enabled/disabled status
- **Toggle** rules on/off (disabling a rule prevents it from triggering violations)
- **Override severity** (e.g., change a rule's severity from "medium" to "high")

### 4. Run Manual LLM Evaluation (Optional)

If `OPENAI_API_KEY` is configured:

```bash
python backend/scripts/run_daily_llm_evaluator.py
```

This triggers LLM-based policy evaluation across all datasets and persists any violations reported by the LLM.

Or use the API endpoint directly:

```bash
curl -X POST http://localhost:8000/api/v1/violations/evaluate-llm/{dataset_id} \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json"
```

### 5. Re-run Rules Detection

To refresh violations after rule changes:

```bash
# Single dataset
curl -X POST http://localhost:8000/api/v1/violations/detect/{dataset_id} \
  -H "Authorization: Bearer <token>"

# All datasets
curl -X POST http://localhost:8000/api/v1/violations/detect-all \
  -H "Authorization: Bearer <token>"
```

## API Reference

### List Policy Rules
```
GET /api/v1/admin/policy-rules
```
**Response:**
```json
[
  {
    "name": "missing_owner_for_sensitive",
    "label": "Missing Owner for Sensitive Data",
    "enabled": true,
    "severity": "high",
    "params": null,
    "updated_by": null,
    "updated_at": "2026-05-10T00:00:00Z"
  },
  ...
]
```

### Update Policy Rule
```
PATCH /api/v1/admin/policy-rules/{name}
```
**Body:**
```json
{
  "enabled": false,
  "severity": "critical",
  "label": "Updated Label",
  "params": {"key": "value"}
}
```

### List Violations
```
GET /api/v1/violations?severity=high&page=1&page_size=20
```

## Architecture

- **Policy Rules Table**: Stores enable/disable and severity override per rule
- **Policy Service**: `detect_violations()` reads rule configs from DB and filters/overrides before creating `PolicyViolation` rows
- **LLM Evaluator**: Optional supplement that sends dataset context to GPT-4o and persists violations it identifies
- **Frontend Page**: `/admin/policy-rules` allows data stewards/admins to toggle and adjust rules

## Notes

- **Idempotency**: Running `detect_violations()` multiple times on the same dataset produces no duplicate violations
- **Auto-resolve**: If a rule is disabled or condition no longer holds, existing open violations of that type are auto-resolved
- **LLM is optional**: If `OPENAI_API_KEY` is not set, LLM evaluation endpoints will fail gracefully
