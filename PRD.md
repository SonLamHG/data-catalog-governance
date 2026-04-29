# PRD — AI Data Catalog & Governance Platform (AI20K-153)

## Problem + context

Công ty e-commerce sở hữu hàng trăm data assets trải dài nhiều bộ phận (OMS, PIM, CRM, Inventory, HR, Finance), nhưng không có hệ thống catalog trung tâm. Không ai biết data nào ở đâu, thuộc ai, sensitivity level nào, hay dữ liệu đã qua những bước biến đổi gì.

Sản phẩm này là **AI Data Catalog & Governance Platform** — một web app giúp data team tìm, hiểu và quản trị toàn bộ data assets thông qua AI. Core loop đã chạy được (MVP deployed), đang bước sang phase mở rộng AI.

Bối cảnh: AI Agent Builder Training Program (AI20K-153), 6 tuần, deployed online.

---

## Users

- **Primary:** Data Steward — người trực tiếp catalog, review và quản trị metadata hàng ngày
- **Secondary:** IT Admin / CIO — người đặt governance policy, phân quyền truy cập
- **Tertiary:** Business Analyst / Viewer — người cần tìm và hiểu dataset để dùng cho phân tích

---

## User stories

### Phase 1 — Core catalog (Done)

1. **(Done)** As a viewer, I can search and filter datasets by keyword, source system, sensitivity, readiness, and tag so that I find the dataset I need in under 60 seconds.
2. **(Done)** As a viewer, I can open a dataset detail page to see its schema, sensitivity classification, AI-readiness score, and lineage so that I understand the data before using it.
3. **(Done)** As a data_steward, I can import datasets via CSV upload so that I can onboard new data sources without manual form entry.
4. **(Done)** As a data_steward, I can trigger AI readiness assessment for a dataset so that the system scores it across 5 dimensions and surfaces blocking gaps.
5. **(Done)** As a data_steward, I can review and approve/reject AI sensitivity classifications so that a human always validates AI decisions.
6. **(Done)** As an admin, I can view the governance dashboard with KPIs (total datasets, readiness score, violations, pending reviews) so that I have a real-time overview of catalog health.
7. **(Done)** As an admin, I can see the list of policy violations and filter by severity so that I can triage compliance risks.

### Phase 2 — AI depth + review workflow (Build next)

8. **(Demo 2)** As a data_steward, I can see a dedicated review queue that shows all pending AI classifications (sensitivity + readiness) in one place, filter by type and confidence, and bulk-approve with keyboard shortcuts so that review is fast and auditable.
9. **(Demo 2)** As a data_steward, I can trigger **Enrich** (metadata generation) and **Classify** (sensitivity) on a dataset from the detail page so that I don't have to navigate away to run AI jobs.
10. **(Demo 2)** As a viewer, I can ask natural language questions about the catalog ("which datasets are safe for churn prediction?") and receive answers grounded in real dataset cards so that I find data by intent, not just by name.
11. **(Demo 2)** As a viewer, I can see ISO compliance details (applicable regulations, ISO controls, handling instructions) on the sensitivity tab so that I understand the legal implications of each dataset.

### Phase 3 — Polish + admin (Later)

12. **(Later)** As an admin, I can manage user accounts and assign/change roles from a user management page.
13. **(Later)** As a viewer, I can switch between keyword search and AI semantic search on the catalog page so that I can find datasets by meaning, not just exact name.
14. **(Later)** As a data_steward, I can see an async progress indicator when an import job is processing so that I know it's still running.
15. **(Later)** As a data_steward, I can resolve or dismiss policy violations from the violations page so that closed issues don't clutter the queue.
16. **(Later)** As an admin, I can download sample CSV templates from the import page so that I know the expected format.

---

## Data model

Core entities (already implemented in DB):

- **datasets** — id, name, slug, description, business_description, source_system, owner_id, sensitivity_level, readiness_level, readiness_score, status, last_scanned_at
- **dataset_columns** — id, dataset_id, column_name, data_type, nullable, description, sample_hint
- **sensitivity_classifications** — id, dataset_id, label, confidence, explanation, evidence, personal_data_category, iso_controls, applicable_regulations, handling_instructions, model_version, review_status
- **readiness_assessments** — id, dataset_id, overall_score, current_level, dimension_scores, blocking_gaps, recommended_actions, model_version, review_status
- **lineage_edges** — id, source_dataset_id (nullable), source_system, target_dataset_id, edge_type, confidence
- **policy_violations** — id, dataset_id, violation_type, severity, message, status
- **users / roles / user_roles** — auth + RBAC
- **owners** — team/department entities (separate from users)

---

## Tech stack

- **Frontend:** Next.js 15 + TypeScript + Tailwind CSS + shadcn/ui + TanStack Query + React Hook Form + Zod + React Flow (lineage)
- **Backend:** FastAPI + Python 3.12 + SQLAlchemy + Alembic + PostgreSQL 16
- **AI:** OpenAI GPT-4o-mini (structured output) + hybrid rules + LLM pipeline
- **Deploy:** Vercel (frontend) + Render/Railway (backend) + Neon/Supabase (DB)
- **Not using:** ETL pipeline, real-time sync, graph DB, fine-tuning

---

## Constraints

- Web app deployed online (URL accessible) — hard requirement
- Auth required: 3 roles (admin, data_steward, viewer)
- Structured AI output only — no free-text parsing
- ISO/IEC compliance fields (27001, 27701, 38505) persisted on classifications
- Human review required before sensitivity label is considered final
- Sample values sent to AI must be masked/truncated
- API: JWT auth, `/api/v1` prefix, offset pagination

---

## API surface

Contract locked in `docs/AI20K-153_API_Contract.md`. Key operations:

- `GET /datasets` — list + filter + search
- `GET /datasets/{id}` — full detail (embeds sensitivity, readiness, lineage, columns)
- `POST /datasets/import` — multipart CSV upload
- `POST /ai/enrich/{id}` — trigger metadata generation
- `POST /ai/classify/{id}` — trigger sensitivity classification
- `POST /ai/assess-readiness/{id}` — trigger readiness assessment
- `POST /datasets/{id}/sensitivity/review` — steward review (approve/reject/override)
- `POST /datasets/{id}/readiness/review` — steward review
- `GET /dashboard` — governance KPIs
- `GET /violations` — list policy violations with severity filter
- `GET /search?q=` — keyword search
- `GET /filters` — available filter options

---

## Success criteria

- Catalog coverage: ≥ 80% of datasets from 3 source systems have full metadata (description, owner, sensitivity, schema)
- Classification accuracy: AI sensitivity classification correct ≥ 85% on test set
- Discovery time: any user finds the dataset they need in < 60 seconds
- Lineage: ≥ 50% of datasets have source-to-destination lineage
- Policy detection: ≥ 90% of violations detected in test scenarios

---

## Out of scope

- ETL pipeline / real-time data sync
- Complex RBAC beyond 3 roles
- Full data quality engine / auto-remediation
- Fine-tuning models
- Multi-tenant architecture
- Graph database
- Mobile layout
- Chatbot for raw data queries (catalog metadata only)

---

## Open questions

- Backend endpoint for AI Q&A (`/ask` or `/chat`) — does it exist or needs to be built?
- Violations: does the backend support PATCH to resolve/dismiss? (spec shows only GET)
- User management: does the backend expose `/users` CRUD for admin?
