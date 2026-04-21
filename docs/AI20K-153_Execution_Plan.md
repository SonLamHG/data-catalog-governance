# AI20K-153 Execution Plan

Kế hoạch triển khai duy nhất cho dự án **Quản trị dữ liệu & Catalog sẵn sàng AI** (bối cảnh e-commerce).

Hợp nhất từ: `Implementation_Planning.md` + `Sprint_Task_Breakdown.md` + `Codebase_Implementation_Plan.md` + `Source_Codebase_Setup_Guide.md`. Mọi thông tin về scope, sprint, setup, coding rules, CI/CD, phân công, checklist nằm ở đây.

Kiến trúc, tech stack, DB schema, diagrams → xem [Architecture.md](AI20K-153_Architecture.md).

---

## 1. Mục tiêu triển khai

Đến cuối dự án (6 tuần), hệ thống cần đạt:

- Web app hoàn chỉnh, deployed online (có URL)
- Đăng nhập và tra cứu catalog được
- Mỗi dataset có: metadata, sensitivity level, AI-readiness score, lineage cơ bản
- Governance dashboard
- AI hỗ trợ làm giàu metadata, classify sensitivity, đánh giá readiness

---

## 2. Triết lý triển khai

1. **Ship core workflow first** — import → catalog → search → sensitivity → AI-readiness → dashboard
2. **AI phải tạo giá trị vận hành** — structured output, explanation, confidence, review path
3. **Không over-engineer** — không microservices, không ETL thật, không real-time sync, không fine-tuning
4. **Mọi thứ quy về demo flow** — ingest → AI enrich → classify → score → search → dashboard

---

## 3. Scope chính thức (canonical)

### 3.1. Core scope — khóa cứng

**Product core:**
- Auth và role cơ bản (admin, data_steward, viewer)
- Dataset registry
- Search và filter (keyword + owner/source/sensitivity/tag)
- Dataset detail page
- Governance dashboard

**AI core:**
- AI metadata enrichment (description, tags, owner suggestion)
- Sensitivity classification có explanation + confidence
- AI-readiness scoring có: overall score, readiness level, blocking gaps, recommended actions

**Data core:**
- CSV/manual metadata import
- Dataset schema storage
- Lineage mức source-to-destination
- Audit trail cơ bản

**Delivery core:**
- FE và BE chạy end-to-end
- DB migration ổn định
- Deploy online

### 3.2. Nên có nếu tiến độ tốt

- Semantic search cho catalog
- Readiness review workflow (approve/reject AI output)
- Better dashboard widgets
- Polished lineage visualization

### 3.3. Stretch scope

- Grounded Q&A trên catalog
- AI-assisted lineage suggestion
- Duplicate / overlap detection
- Steward copilot

### 3.4. Không làm

- ETL pipeline thật
- Real-time sync nhiều hệ thống
- Complex RBAC
- Full data quality engine
- Fine-tuning model
- Multi-agent orchestration phức tạp
- Graph database

---

## 4. Dependency map

Thứ tự phụ thuộc — làm ngược sẽ có AI demo rời rạc nhưng không có product hoàn chỉnh:

```
① Foundation (repo, env, DB, auth skeleton)
    ↓
② Catalog core (dataset schema, CRUD, import)
    ↓
③ AI pipeline (enrichment, classification, readiness)
    ↓
④ Governance + dashboard (hiển thị result, review, alerts)
    ↓
⑤ Semantic / stretch AI (chỉ khi core đã ổn)
```

---

## 5. Setup guide

### 5.1. Database (Docker)

```yaml
# docker-compose.yml
services:
  db:
    image: postgres:16
    environment:
      POSTGRES_DB: ai20k
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data

volumes:
  postgres_data:
```

```bash
docker compose up -d
```

### 5.2. Backend setup

```bash
mkdir backend && cd backend
python -m venv .venv
.venv\Scripts\activate   # Windows

pip install fastapi uvicorn sqlalchemy psycopg[binary] alembic pydantic pydantic-settings
pip install python-jose passlib[bcrypt] python-multipart
pip install openai
pip install celery redis
pip freeze > requirements.txt
```

Alembic:

```bash
cd backend
alembic init alembic
alembic revision --autogenerate -m "init schema"
alembic upgrade head
```

`.env` backend:

```env
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/ai20k
REDIS_URL=redis://localhost:6379/0
OPENAI_API_KEY=your_key_here
JWT_SECRET=change_me
API_KEY_SALT=change_me_too
```

### 5.3. Frontend setup

```bash
npx create-next-app@latest frontend --ts --tailwind --eslint --app
cd frontend
npm install @tanstack/react-query react-hook-form zod @hookform/resolvers axios
npm install lucide-react clsx tailwind-merge
npx shadcn@latest init
```

`.env.local` frontend:

```env
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

Cấu trúc folder frontend và backend → xem [Architecture.md §5](AI20K-153_Architecture.md).

---

## 6. Sprint breakdown (3 sprints × 2 tuần)

### 6.1. Sprint 1: Foundation + Catalog Core (Tuần 1–2)

#### Frontend tasks

- Setup Next.js + TypeScript + Tailwind + shadcn/ui
- App shell: layout, sidebar, top nav, auth guard skeleton
- Route structure: `/login`, `/datasets`, `/datasets/[id]`, `/import`, `/dashboard`
- Catalog list page: search input, filter panel placeholder, dataset table
- Dataset detail page skeleton: metadata, schema, sensitivity placeholder, readiness placeholder, lineage placeholder
- Import page: upload CSV UI, import status block
- API client layer setup
- FE types: DatasetSummary, DatasetDetail, owner, sensitivity badge, readiness summary

**Deliverable:** Đi end-to-end các page chính, hiển thị mock/real data từ API stub.

#### Backend tasks

- Setup FastAPI + SQLAlchemy + Alembic + PostgreSQL
- Cấu trúc `backend/app/`
- Config: env vars, database session, CORS, auth skeleton
- DB schema + migration đầu tiên: users, roles, datasets, dataset_columns, dataset_tags, data_sources, lineage_edges, sensitivity_classifications, readiness_assessments
- API cơ bản: `GET /datasets`, `GET /datasets/{id}`, `POST /datasets/import`
- Import service nhận CSV metadata
- Dataset repository + catalog service
- Seed dữ liệu mẫu cho OMS / CRM / Inventory
- OpenAPI contract ban đầu cho FE

**Deliverable:** Import metadata cơ bản, đọc dataset list/detail từ DB.

#### AI tasks

- Chốt schema structured output cho: enrichment, classification, readiness
- Prompt v1 cho: enrichment, sensitivity, readiness
- Rules checklist v1 cho: sensitivity signals, readiness dimensions
- Sample dataset metadata để test AI (10–20 cases: easy, ambiguous, risky)
- Parser/validator cho AI output
- Confidence fields definition

**Deliverable:** Prompt v1, schema output, benchmark set, parser.

#### Sprint 1 Definition of Done

- [ ] FE chạy local
- [ ] BE chạy local
- [ ] DB migration ổn
- [ ] Import metadata chạy được
- [ ] Dataset list/detail có dữ liệu
- [ ] AI contracts đã chốt
- [ ] Contract FE/BE đã thống nhất

---

### 6.2. Sprint 2: AI Core Integration (Tuần 3–4)

#### Frontend tasks

- Kết nối catalog list/detail page với API thật
- Filter hoạt động thật: source system, owner, sensitivity, readiness
- Sensitivity UI: badge, explanation section, confidence section
- Readiness UI: overall score, current level, dimension breakdown, blocking gaps, recommended actions
- Lineage panel cơ bản
- Import status/result page
- Loading / error / empty states chuẩn

**Deliverable:** User thấy kết quả AI thật trên dataset detail page.

#### Backend tasks

- Tích hợp AI enrichment service vào import pipeline
- Tích hợp sensitivity classification service
- Tích hợp readiness service
- Service flow: import → enrich → classify → assess readiness → persist
- APIs: `GET /datasets/{id}/readiness`, `POST /datasets/{id}/readiness/recompute`, `POST /ai/enrich/{dataset_id}`, `POST /ai/classify/{dataset_id}`, `POST /ai/recompute-readiness/{dataset_id}`
- Lưu: sensitivity explanation, readiness gaps, recommended actions, confidence
- Background job cho import + AI processing
- Lineage source-to-destination hoàn thiện

**Deliverable:** Import dataset → sinh đầy đủ enrichment, sensitivity, readiness, lineage.

#### AI tasks

- Prompt v2 cho enrichment
- Hybrid sensitivity logic: rules pre-check → LLM reasoning → confidence gating
- Readiness scorer: dimension scoring, blocking gaps, actions
- Evaluator: classification correctness, readiness consistency
- Edge case testing: dataset tên xấu, owner thiếu, schema mơ hồ, mixed-sensitivity, aggregate-but-risky
- Tune output để UI render gọn và dễ hiểu

**Deliverable:** AI output ổn định đủ để đưa vào product flow chính.

#### Sprint 2 Definition of Done

- [ ] Import thật ra kết quả AI
- [ ] Sensitivity có explanation
- [ ] Readiness có score, gaps, actions
- [ ] FE hiển thị toàn bộ kết quả AI

---

### 6.3. Sprint 3: Governance + Deploy + Demo (Tuần 5–6)

#### Frontend tasks

- Governance dashboard: total assets, metadata completeness, sensitivity distribution, readiness distribution, alert summary
- Review flow UI: sensitivity review, readiness review
- Lineage visualization hoàn thiện
- Polish UX: table sorting, empty states, badges, cards, responsiveness
- Nếu còn thời gian: semantic search UI, grounded QA UI

**Deliverable:** Sản phẩm usable và demo được.

#### Backend tasks

- Governance dashboard aggregation APIs
- Review APIs: sensitivity review, readiness review
- Audit logs: import, AI output, manual review, override
- Auth và role checks hoàn thiện
- Deploy config + production env
- Seed demo dataset và demo users
- Nếu còn thời gian: semantic search endpoint, grounded QA endpoint

**Deliverable:** Backend production-ready cho demo.

#### AI tasks

- Đánh giá benchmark set cuối
- Tối ưu explanation cho readiness và sensitivity
- Review-aware logic: confidence thấp → mark review required
- Chuẩn hóa output cho dashboard
- Nếu còn thời gian: semantic retrieval, grounded QA, duplicate detection prototype

**Deliverable:** AI đủ ổn định để demo trực tiếp, có fallback khi output không chắc chắn.

#### Sprint 3 Definition of Done

- [ ] Dashboard chạy được
- [ ] Review flow chạy được
- [ ] App deployed online
- [ ] Demo script hoàn chỉnh
- [ ] Seed data phù hợp để show AI value

---

## 7. AI module coding guide

### 7.1. AI tasks — input/output spec

**Metadata enrichment:**
- Input: dataset name, schema, source system, sample hints
- Output: description, tags, owner suggestion, use-case summary

**Sensitivity classification:**
- Input: schema, sample hints, source context, existing metadata
- Output: label, confidence, evidence, explanation

**AI-readiness scoring:**
- Input: dataset metadata, lineage state, owner/access state, sensitivity state
- Output: overall score, level, dimension scores, blocking gaps, next actions

### 7.2. AI coding flow

```
① rules pre-check
② build prompt payload
③ call model
④ parse structured output
⑤ validate schema
⑥ merge rules + model output
⑦ persist final result
```

### 7.3. Service map

| Service | Trách nhiệm |
|---------|-------------|
| `catalog_service.py` | Dataset CRUD, import orchestration, detail aggregation |
| `classification_service.py` | Sensitivity rules, model call, explanation/confidence, review decision |
| `readiness_service.py` | Readiness rules, dimension scoring, LLM assessment, blocking gaps, actions |
| `ai_enrichment_service.py` | Business description, tags, owner suggestions, use-case summary |
| `policy_service.py` | Governance rule checks, risk flags, dashboard alerts |
| `lineage_service.py` | Source-to-destination lineage, lineage record assembly |

### 7.4. Route grouping

| Route file | Endpoints |
|------------|-----------|
| `routes/datasets.py` | list, get detail, import, update metadata |
| `routes/readiness.py` | get readiness, recompute, review |
| `routes/ai.py` | enrich, classify, recompute readiness |
| `routes/dashboard.py` | coverage, readiness distribution, sensitivity distribution, alerts |
| `routes/auth.py` | login, me |

---

## 8. CI/CD & GitHub

### 8.1. GitHub Actions

```text
.github/
└── workflows/
    ├── ci-frontend.yml    # npm ci → lint → typecheck → build
    ├── ci-backend.yml     # install → pytest → migration check → lint
    └── cd.yml             # on merge main → build → push → deploy
```

### 8.2. Secrets cần có trên GitHub

- `DATABASE_URL`
- `OPENAI_API_KEY`
- `JWT_SECRET`
- Deploy credentials
- Cloud credentials nếu deploy AWS

### 8.3. Repo settings

- Branch protection cho `main`
- Required status checks
- Pull request review bắt buộc

### 8.4. Branch strategy

- `main`: branch stable
- Feature branch theo task: `feat/catalog-import`, `feat/readiness-ui`, `feat/sensitivity-service`

### 8.5. PR flow

1. Tạo branch mới: `git checkout -b feat/catalog-import`
2. Code và test local
3. Push branch: `git push origin feat/catalog-import`
4. Tạo PR với format:
   ```md
   ## Summary
   <description of changes>

   ## Changes
   - <list of changed files>
   ```
5. GitHub Actions chạy CI
6. Reviewer check
7. Merge vào `main`
8. CD workflow deploy

**Trước khi làm PR:** đảm bảo hook logging đã setup (`bash scripts/setup_hooks.sh`)

### 8.6. Reviewer checklist

- [ ] Contract FE/BE có lệch không
- [ ] Migration có ổn không
- [ ] AI output có validation không
- [ ] Readiness có đúng là first-class module không
- [ ] Route/page có chứa business logic không
- [ ] UI có loading/error/empty state không

---

## 9. Risk planning

### 9.1. Scope creep

- **Rủi ro:** Làm quá nhiều AI features
- **Xử lý:** Chỉ khóa core AI: enrichment, sensitivity, readiness

### 9.2. AI quality

- **Rủi ro:** Output thiếu ổn định, hallucination, sensitivity sai
- **Xử lý:** Structured output, confidence score, rules guardrails, review path

### 9.3. Data quality

- **Rủi ro:** Dataset tên xấu, thiếu owner, thiếu sample
- **Xử lý:** Readiness gaps phản ánh rõ metadata thiếu, không auto-pass nếu context yếu

### 9.4. Delivery

- **Rủi ro:** Deploy trễ, FE/BE lệch contract
- **Xử lý:** Setup deploy từ sớm, contract qua OpenAPI, demo environment có seed data

---

## 10. Demo flow

Demo nên đi theo storytelling:

1. **Đăng nhập** vào hệ thống
2. **Import** một dataset metadata mới (dataset "xấu": tên khó hiểu, schema chưa có mô tả)
3. **Hệ thống AI** tự động:
   - Sinh mô tả business
   - Gợi ý tag
   - Classify sensitivity + giải thích lý do
   - Chấm AI-readiness + chỉ blocking gaps
4. **Mở dataset detail** để xem: schema, owner, sensitivity, readiness score, blocking gaps, lineage
5. **Tìm lại** dataset bằng search/filter
6. **Mở governance dashboard** để xem coverage và alerts
7. **Nếu có stretch:** demo semantic search hoặc grounded Q&A

---

## 11. Phân công team (3 người)

### Option A: Role-based (khuyến nghị nếu team mới)

| Người | Ownership |
|-------|-----------|
| **Person 1: Frontend** | `frontend/`, catalog pages, detail pages, dashboard UI, readiness UI |
| **Person 2: Backend** | `backend/`, DB, APIs, import pipeline, auth, deploy |
| **Person 3: AI** | Prompts, evaluators, enrichment, sensitivity, readiness, benchmark |

### Option B: Vertical slices

| Người | Ownership |
|-------|-----------|
| Person 1 | Catalog list + search + APIs |
| Person 2 | Dataset detail + lineage + readiness |
| Person 3 | AI pipeline + dashboard + review flow |

---

## 12. Implementation order (end-to-end)

```
 1. Setup repo structure
 2. Setup FE/BE local run
 3. Setup DB + migration
 4. Build dataset import (CSV)
 5. Build dataset list/detail
 6. Add AI enrichment
 7. Add sensitivity classification
 8. Add AI-readiness scoring
 9. Add governance dashboard
10. Add review flow
11. Deploy online
12. Polish and stretch
```

Không code sớm: semantic search, chatbot Q&A, duplicate detection, lineage suggestion, multi-agent orchestration.

---

## 13. Stretch backlog

Chỉ làm khi toàn bộ Sprint 3 core đã xong.

| Layer | Stretch tasks |
|-------|---------------|
| **Frontend** | Semantic search experience, Grounded Q&A interface, Steward copilot panel |
| **Backend** | Vector search indexing, Retrieval APIs, Q&A orchestration endpoint |
| **AI** | Embedding-based semantic search, Grounded answer generation, Duplicate detection, Lineage suggestion prototype |

---

## 14. Checklist tổng hợp

### Setup ban đầu

**Frontend:**
- [ ] Tạo app Next.js
- [ ] Cài Tailwind + shadcn/ui
- [ ] Cài React Query
- [ ] Tạo route skeleton
- [ ] Tạo API client

**Backend:**
- [ ] Tạo FastAPI app
- [ ] Tạo virtualenv + cài dependencies
- [ ] Setup config + DB session
- [ ] Setup Alembic + migration đầu tiên

**Database:**
- [ ] Tạo docker-compose.yml
- [ ] Chạy PostgreSQL local
- [ ] Test kết nối DB
- [ ] Migrate schema

**GitHub / CI-CD:**
- [ ] Tạo workflows
- [ ] Thêm secrets
- [ ] Bật branch protection
- [ ] Test CI trên một PR thử

### Cuối Sprint 1

- [ ] Repo chạy local ổn
- [ ] Schema đã khóa
- [ ] Contract FE/BE đã thống nhất
- [ ] Import flow có dữ liệu thật

### Cuối Sprint 2

- [ ] AI output ổn định
- [ ] Readiness và sensitivity có explanation
- [ ] Dataset detail đủ thuyết phục

### Cuối Sprint 3

- [ ] App deployed
- [ ] Demo flow trơn tru
- [ ] Seed data đủ
- [ ] Có fallback nếu AI output fail

---

## 15. Task ưu tiên tuyệt đối

Nếu tiến độ xấu, giữ cho bằng được:

1. Import metadata
2. Dataset registry
3. Search/filter
4. AI metadata enrichment
5. Sensitivity classification
6. AI-readiness scoring
7. Governance dashboard
8. Deploy online

---

## 16. Code review focus

Khi review codebase, ưu tiên kiểm tra:

- Contract FE/BE có lệch không
- Readiness logic có bị hard-code quá sơ sài không
- AI output có parse/validate tử tế không
- Route có bị nhét business logic không
- Module readiness có được tách thành first-class module không
- Import flow có idempotent đủ cho demo không
