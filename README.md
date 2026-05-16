# AI20K-153 — AI Data Catalog & Governance Platform

Catalog dữ liệu e-commerce có AI hỗ trợ: **enrichment metadata**, **sensitivity classification** (ISO/IEC 27001 / 27002 / 27701 / 38505-1), **AI-Readiness V2** (ISO/IEC 5259), **lineage tracking**, **policy rules**, và **HITL access advisor** (advisory only).

**Stack:** FastAPI async + PostgreSQL 16 + Celery + Next.js 14 + OpenAI/Claude LLM · RBAC 3-tier + Google OAuth/SSO.

**Thành viên:** Hoàng Sơn Lâm · Hoàng Quốc Chung · Hoàng Quốc Hùng

---

## Tính năng chính

- **Dataset catalog** — đăng ký từ CSV upload hoặc live source (Postgres/MySQL warehouse). Schema auto-discover, dataset preview + masking PII.
- **AI metadata enrichment** — sinh description, business term, semantic tag bằng LLM. Stateless `suggest-metadata` cho preview.
- **Sensitivity classification** — Public/Internal/Confidential/Restricted với reference clause ISO/IEC 27001 + 27002 + 27701 + 38505-1.
- **AI-Readiness V2** — lifecycle stepper (Raw → Curated → Production), pillar + measure registry, DPIA dialog, VetoBanner, HistorySparkline, ML measures (drift / reproducibility / volume), ISO/IEC 5259 conformance.
- **Lineage graph** — node + edge metadata, impact view.
- **HITL + AI advisor** — pending review queue, reject path, AI recommendation cho access request (advisory only — không tự duyệt).
- **Policy rules** — LLM auto-evaluate dataset theo rule trong DB.
- **Connector** — live source registration, secret store (DSN encryption), scheduled crawler + health-check (Phase 1 / 4 / 5).
- **Auth** — JWT HS256 + RBAC 3-tier (admin / data_steward / viewer), Google OAuth + SSO.
- **Token + price tracking** — record từng LLM call (prompt + completion tokens + USD).

---

## Cấu trúc repo

```
.
├── backend/                    FastAPI + SQLAlchemy async (port 8000)
│   ├── app/api/routes/         /api/v1: auth, datasets, search, ai, readiness, violations, dashboard
│   ├── app/services/           Business logic: enrichment, classification, readiness, lineage, policy, audit
│   ├── app/repositories/       SQLAlchemy query layer
│   ├── app/models/             ORM: datasets, users, sensitivity, readiness, lineage, operations
│   ├── app/ai/clients/         OpenAI client wrapper
│   ├── alembic/                Migrations
│   └── scripts/seed.py         Seed sample data
├── frontend/                   Next.js 14 + Tailwind (port 3000)
├── src/                        Agent CLI tách biệt + metadata_service.py
├── scripts/                    deploy.sh + AI log hooks + demo metadata
├── docs/                       Product Canvas, Architecture, API contract, ER, prompt templates, deploy, benchmark
├── docker-compose.yml          Dev: postgres + backend + frontend
├── docker-compose.prod.yml     Production deployment
├── WORKLOG.md                  12 ADR + phân công 7 sprint + brainstorm/bug log
└── JOURNAL.md                  Weekly journal 7 tuần (02/04 → 16/05/2026)
```

---

## Quick Start

### Yêu cầu

- Docker + Docker Compose
- Python 3.11+
- Node 20+ (cho frontend dev)
- File `.env` (copy từ `.env.example`)

### Khởi động full stack (Docker)

```bash
cp .env.example .env
# Điền OPENAI_API_KEY, ANTHROPIC_API_KEY, GOOGLE_CLIENT_ID/SECRET

docker compose up -d
```

Truy cập:
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- Swagger UI: http://localhost:8000/docs
- Postgres: `localhost:5433` (user `postgres`, db `ai20k`)

### Backend (dev local)

```bash
cd backend
pip install -r requirements.txt
alembic upgrade head
python scripts/seed.py
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend (dev local)

```bash
cd frontend
npm install
npm run dev
```

### Test

```bash
cd backend
pytest                          # All tests
pytest tests/test_foo.py        # Single file
pytest -k "test_name"           # Specific test
```

---

## Demo Warehouse (e-commerce, Olist)

Catalog đóng gói sẵn 1 Postgres "warehouse" riêng chứa **50k+ rows** dữ liệu e-commerce synthetic. Sau khi deploy, catalog auto-register 9 dataset trỏ vào đây.

### DSN dùng warehouse từ catalog

```
postgresql+psycopg://wh_reader:<WH_READER_PASSWORD>@warehouse:5432/warehouse
```

- **Hostname** là Docker service name `warehouse` — không phải `localhost`. Backend resolve qua Docker DNS.
- **Từ host machine** (vd. `psql` từ laptop): dùng `localhost:5434`. Port mapping chỉ bật ở dev profile (`docker-compose --profile=warehouse up`).
- **Default `WH_READER_PASSWORD`**: `demo_pw`. Override trong `.env.production`.

### Bảng có sẵn (schema `ecom`)

`customers`, `orders`, `order_items`, `payments`, `reviews`, `products`, `product_categories`, `sellers`, `geolocation`. Xem [docs/DEPLOYMENT.md](./docs/DEPLOYMENT.md#demo-warehouse--kết-nối-dsn) cho row count + primary key.

### Dùng trong UI

`/connect` wizard → paste DSN ở trên + table name kiểu `ecom.customers` → Test → Register. Schema auto-discover, readiness + sensitivity chấm tự động.

---

## Agent CLI (tách biệt khỏi backend)

CLI agentic loop hỗ trợ song song Claude và OpenAI. Auto-detect provider theo prefix `DEFAULT_MODEL` (`claude-*` vs `gpt-*` / `o1` / `o3` / `o4`). Tool: `search_web`, `calculate`, `fetch_url`.

```bash
pip install -r requirements.txt   # root requirements
python -m src.agent
```

---

## Metadata Generation Service (`src/metadata_service.py`)

Sinh metadata theo **3 chuẩn**, layered:

- **DCAT-3** — Data Catalog Vocabulary (structure)
- **ISO 15836 / Dublin Core** — vocabulary (`dct:*`)
- **ISO/IEC 11179** — Metadata Registry (governance)

Mỗi field → ISO/IEC 11179 element (`iso_11179_elements`) → register vào `metadata_registry` → DCAT output embed registry link qua `mdr:dataElementBindings`.

**Redundancy control (thin payload):**
- `canonical_registry_items` — canonical element definition
- `data_element_bindings` — chỉ `{column_name, registry_item_id}`
- `mdr:dataElementBindings` — binding nhẹ

Cột có business meaning tương đương (vd. nhiều `user_id` variant) được canonically map + govern xuyên dataset.

**Demo:**
```bash
python scripts/demo_metadata_generation.py
```

Hỗ trợ: multi-source ingestion (API / JSON / CSV) · schema auto-extract · heuristic completion · optional LLM enrichment · DCAT export.

---

## AI Logging

Prompt + tool call **tự động log** khi dùng bất kỳ AI tool nào (Claude Code, Cursor, Codex, Gemini, Copilot). Sau khi chạy `setup_hooks.sh` không cần bước thủ công.

```bash
bash scripts/setup_hooks.sh    # chạy 1 lần
```

Log gửi lên khi `git push`. Chi tiết: [AGENTS.md](./AGENTS.md).

---

## Tài liệu

- [WORKLOG.md](./WORKLOG.md) — 12 ADR (technical decisions) + phân công 7 sprint + brainstorm & bug log
- [JOURNAL.md](./JOURNAL.md) — Weekly journal 7 tuần (02/04 → 16/05/2026)
- [docs/AI20K-153_Product_Canvas_v2.md](./docs/AI20K-153_Product_Canvas_v2.md) — Product Canvas
- [docs/AI20K-153_Architecture.md](./docs/AI20K-153_Architecture.md) — Architecture overview
- [docs/AI20K-153_API_Contract.md](./docs/AI20K-153_API_Contract.md) — API contract
- [docs/AI20K-153_ER_Diagram.md](./docs/AI20K-153_ER_Diagram.md) — ER diagram
- [docs/AI20K-153_Prompt_Templates.md](./docs/AI20K-153_Prompt_Templates.md) — Prompt template cho 3 AI service
- [docs/DEPLOYMENT.md](./docs/DEPLOYMENT.md) — Deployment guide
- [docs/BENCHMARK_REPORT.md](./docs/BENCHMARK_REPORT.md) — Benchmark
- [CLAUDE.md](./CLAUDE.md) — Hướng dẫn cho Claude Code khi làm việc trong repo
- [AGENTS.md](./AGENTS.md) — Rule cho AI coding agent
