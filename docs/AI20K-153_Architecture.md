# AI20K-153 Architecture

Tài liệu kiến trúc duy nhất cho dự án **Quản trị dữ liệu & Catalog sẵn sàng AI** (bối cảnh e-commerce).

Hợp nhất từ: `Technical_Blueprint.md` + `Diagram.md`. Mọi quyết định kiến trúc, tech stack, DB schema, AI pipeline, API design, và deployment nằm ở đây.

---

## 1. Tóm tắt bài toán kỹ thuật

Doanh nghiệp e-commerce có dữ liệu rải rác ở nhiều hệ thống: `OMS`, `PIM`, `CRM`, `Inventory`, `HR`, `Finance`.

Từ góc độ kỹ thuật, đây là bài toán kết hợp giữa:

- `metadata management`
- `catalog search`
- `data governance`
- `AI-assisted enrichment`
- `internal platform engineering`

Không phải ETL, không phải data warehouse, không phải MLOps. MVP giữ phạm vi: `catalog + AI-readiness + classification + lineage + policy visibility`.

---

## 2. MVP scope kỹ thuật

### 2.1. MVP phải có

1. **Catalog ingestion** — import metadata từ CSV hoặc form admin
2. **Dataset registry** — mỗi dataset có: tên, mô tả, owner, source system, schema, sensitivity, AI-readiness, lineage
3. **Search and filter** — keyword search + lọc theo owner, source system, sensitivity, tag
4. **AI metadata enrichment** — sinh mô tả business, gợi ý tag/domain, gợi ý owner
5. **Sensitivity classification** — 4 mức (Public / Internal / Confidential / Restricted) có explanation
6. **AI-readiness assessment** — chấm 5 tầng (Findable → Safe), trả về score + level + blocking gaps + actions
7. **Governance dashboard** — asset coverage, metadata gaps, risk flags, readiness distribution

### 2.2. MVP không làm

- ETL đồng bộ thời gian thực
- Deep integration với mọi hệ thống
- Fine-grained RBAC phức tạp
- Full data quality engine
- Auto-remediation policy
- Chatbot tự do truy vấn toàn bộ data
- Multi-tenant architecture

---

## 3. Tech stack

### 3.1. Frontend

| Tech | Vai trò |
|------|---------|
| `Next.js 15+` | Web app framework, auth, dashboard, deploy nhanh |
| `TypeScript` | Type safety cho domain model metadata/policy |
| `Tailwind CSS` + `shadcn/ui` | UI chuyên nghiệp nhanh cho dashboard nội bộ |
| `TanStack Query` | Catalog search, filter, detail page, state |
| `React Hook Form` + `Zod` | Form validation, contract FE-BE |
| `React Flow` hoặc `Mermaid` | Lineage visualization |

### 3.2. Backend

| Tech | Vai trò |
|------|---------|
| `FastAPI` | Internal API, OpenAPI docs, AI service integration |
| `Python 3.12` | AI, classification, ingestion, rule engine cùng hệ sinh thái |
| `SQLAlchemy` + `Alembic` | ORM + DB migration |
| `Pydantic` | Request/response/schema chuẩn hóa |
| `PostgreSQL` | Metadata catalog storage |
| `Redis` (optional) | Queue/cache cho background jobs |
| `Celery` hoặc `RQ` | Background jobs (import, enrichment, classification) |

### 3.3. AI

| Tech | Vai trò |
|------|---------|
| `OpenAI GPT` | Metadata generation, classification reasoning, readiness assessment |
| Embedding model | Semantic search (phase 2) |
| Rule engine (Python) | Guardrails cho sensitivity, readiness pre-check |

### 3.4. Deploy

| Component | Platform |
|-----------|----------|
| Frontend | `Vercel` |
| Backend | `Render` / `Railway` / `Fly.io` |
| Database | `Neon` / `Supabase Postgres` |
| File storage | `S3-compatible` (nếu cần CSV upload) |
| Queue/Cache | `Upstash Redis` (nếu cần background jobs) |

---

## 4. Kiến trúc hệ thống

### 4.1. Logical architecture

- `Frontend Web App` (Next.js)
- `Backend API` (FastAPI)
- `AI Enrichment Service` (module trong backend)
- `Background Worker` (Celery/RQ)
- `PostgreSQL`
- `Optional Redis`

MVP là **modular monolith**, không microservices. Team nhỏ, scope biến động, cần đổi nhanh.

### 4.2. End-to-end product flow

```mermaid
flowchart LR
    A[Source Systems<br/>OMS / PIM / CRM / Inventory / HR / Finance] --> B[Ingestion Layer<br/>CSV import / connector / scheduled scan]
    B --> C[Metadata Extraction<br/>schema / sample fields / owner hint / last update]
    C --> D[AI Agent Orchestrator]
    D --> E[LLM Metadata Generation<br/>business description / tags / semantic summary]
    D --> F[Sensitivity Classifier<br/>Public / Internal / Confidential / Restricted]
    D --> R[AI-Readiness Engine<br/>Findable / Understandable / Accessible / Trustworthy / Safe]
    D --> G[Lineage Builder<br/>source-to-destination mapping]
    D --> H[Policy Engine<br/>access rules / compliance checks]
    E --> I[(Catalog Metadata Store)]
    F --> I
    R --> I
    G --> I
    H --> J[(Governance Events / Alerts)]
    I --> K[Web App]
    J --> K
    I --> L[Internal Read-only API]
    K --> M[Data Steward]
    K --> N[IT Admin / CIO]
    K --> O[Business Analyst / Marketing]
    K --> P[Leadership Dashboard]
```

### 4.3. Runtime flow

1. Admin import file CSV metadata hoặc tạo data source config
2. Backend tạo `import_job`
3. Worker đọc job, chuẩn hóa dữ liệu
4. AI service enrich metadata
5. Rule engine + LLM classify sensitivity
6. AI-readiness engine đánh giá 5 tầng
7. Catalog record được upsert vào DB
8. FE hiển thị asset lên catalog
9. Governance dashboard tổng hợp coverage và violations

### 4.4. Sequence diagram: AI agent trong MVP

```mermaid
sequenceDiagram
    participant S as Source System
    participant X as Scanner
    participant A as AI Agent
    participant C as Classifier
    participant R as Readiness Engine
    participant L as Lineage Service
    participant M as Catalog Store
    participant G as Governance Engine
    participant U as Web App User

    S->>X: Expose metadata or CSV export
    X->>A: Send technical metadata
    A->>A: Generate business summary, tags, owner hints
    A->>C: Request sensitivity classification
    C-->>A: Sensitivity level + confidence
    A->>R: Request AI-readiness assessment
    R-->>A: Readiness level + gaps + actions
    A->>L: Register source-to-destination lineage
    L-->>A: Lineage record
    A->>M: Upsert catalog asset
    M-->>G: Trigger policy evaluation
    G-->>M: Compliance status / violations
    U->>M: Search dataset
    M-->>U: Dataset detail + lineage + sensitivity + readiness + policy state
```

### 4.5. Module breakdown

```mermaid
flowchart TB
    subgraph FE[Frontend]
        FE1[Catalog Search UI]
        FE2[Dataset Detail UI]
        FE3[Lineage Viewer]
        FE4[Governance Dashboard]
        FE6[AI-Readiness Scorecard]
        FE5[Auth and Role-based Views]
    end

    subgraph BE[Backend Services]
        BE1[Auth API]
        BE2[Catalog API]
        BE3[Search Service]
        BE4[Ingestion Orchestrator]
        BE5[Policy Engine]
        BE6[Alert Service]
        BE7[Readiness Service]
    end

    subgraph AI[AI/ML Components]
        AI1[Metadata Generator]
        AI2[Sensitivity Classifier]
        AI3[AI-Readiness Assessor]
        AI4[Optional semantic search later]
    end

    subgraph DATA[Data Layer]
        D1[(Catalog DB)]
        D2[(Audit / Alert Store)]
        D3[(Lineage Store)]
        D4[(Readiness History Store)]
    end

    FE1 --> BE2
    FE2 --> BE2
    FE3 --> BE2
    FE4 --> BE5
    FE6 --> BE7
    FE5 --> BE1

    BE4 --> AI1
    BE4 --> AI2
    BE4 --> AI3
    BE2 --> D1
    BE2 --> D3
    BE5 --> D2
    BE6 --> D2
    BE7 --> D4
    AI1 --> D1
    AI2 --> D1
    AI3 --> D4
    BE5 --> D1
```

---

## 5. Cấu trúc codebase

### 5.1. Root

```text
repo/
├── frontend/                   # Next.js frontend
├── backend/                    # FastAPI backend
├── docs/                       # product, architecture, diagrams
├── scripts/                    # setup, migration helpers, local tooling
├── infra/                      # docker, deploy manifests
├── .github/                    # CI/CD workflows
├── .env.example
└── docker-compose.yml
```

Frontend và backend tách riêng vì: team nhỏ cần chia việc rõ, vòng lặp phát triển khác nhau, deploy riêng được.

### 5.2. Backend

```text
backend/
├── app/
│   ├── api/
│   │   ├── routes/             # HTTP endpoints, giữ mỏng
│   │   └── deps/               # dependency injection
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   └── database.py
│   ├── models/                 # ORM models
│   ├── schemas/                # Pydantic request/response
│   ├── services/               # Business logic
│   │   ├── catalog_service.py
│   │   ├── classification_service.py
│   │   ├── readiness_service.py
│   │   ├── ai_enrichment_service.py
│   │   ├── policy_service.py
│   │   └── lineage_service.py
│   ├── repositories/           # DB access, tách khỏi service
│   ├── prompts/                # Prompt templates theo domain
│   │   ├── enrichment/
│   │   ├── classification/
│   │   └── readiness/
│   ├── ai/
│   │   ├── clients/            # Model API wrappers
│   │   ├── parsers/            # Structured output parsing + validation
│   │   ├── evaluators/         # Benchmark, confidence, failure analysis
│   │   └── embeddings/         # Semantic retrieval (phase 2)
│   ├── workers/                # Background jobs
│   └── main.py
├── alembic/
├── tests/
├── requirements.txt
└── Dockerfile
```

### 5.3. Frontend

```text
frontend/
├── src/
│   ├── app/                    # Route segments, layouts, page composition
│   ├── components/             # UI dùng chung, không gắn domain
│   ├── features/
│   │   ├── auth/
│   │   ├── catalog/            # List, search, filters
│   │   ├── datasets/           # Detail, import, metadata editing
│   │   ├── lineage/            # Lineage viewer, lineage panel
│   │   ├── governance/         # Policy alerts, dashboard widgets
│   │   └── readiness/          # Scorecard, gaps, actions, review UI
│   ├── lib/
│   ├── hooks/
│   ├── services/               # API client calls
│   ├── types/                  # FE types, sync từ API schema
│   └── styles/
├── public/
├── tests/
├── package.json
└── next.config.ts
```

### 5.4. Coding rules

**Backend:**
- Route chỉ gọi service, không chứa business logic
- Service gọi repository + AI layer
- Repository không chứa business rule
- Prompt nằm trong `prompts/`, không hard-code inline
- Mọi AI output phải parse qua Pydantic schema

**Frontend:**
- Page chỉ compose feature components
- Feature component dùng service layer, không gọi API trực tiếp
- Readiness UI tách riêng, không nhét vào governance
- Mọi loading/error/empty states phải xử lý rõ

**Chung:**
- FE và BE giao tiếp qua OpenAPI contract
- Readiness là first-class module ở cả FE và BE

---

## 6. Database schema

### 6.1. Các bảng cốt lõi

**Auth:**

| Bảng | Trường |
|------|--------|
| `users` | id, email, password_hash, full_name, is_active, created_at |
| `roles` | id, name |
| `user_roles` | user_id, role_id |

**Owners:**

| Bảng | Trường |
|------|--------|
| `owners` | id, name (unique), type (team/department/individual), department (nullable), created_at |

Owner là team/department (vd: "commerce-ops"), không cần login account. Tách riêng khỏi `users`.

**Catalog:**

| Bảng | Trường |
|------|--------|
| `datasets` | id, name, slug, description, business_description, source_system, owner_id (FK → owners, nullable), sensitivity_level, readiness_level, readiness_score, status, last_scanned_at, last_reviewed_at, created_at, updated_at |
| `dataset_columns` | id, dataset_id, column_name, data_type, description, nullable, sample_hint |
| `dataset_tags` | id, dataset_id, tag |
| `lineage_edges` | id, source_dataset_id (FK → datasets, **nullable**), source_system, source_reference (**nullable** — freeform ID cho external sources), target_dataset_id (FK → datasets), edge_type, confidence, created_at |

**AI:**

| Bảng | Trường |
|------|--------|
| `sensitivity_classifications` | id, dataset_id, label, confidence, explanation, evidence_json, **personal_data_category**, **iso_controls**, **applicable_regulations**, **handling_instructions**, model_version, prompt_version, review_status, reviewed_by, classified_at |
| `readiness_assessments` | id, dataset_id, overall_score, current_level, confidence, blocking_gaps_json, recommended_actions_json, model_version, prompt_version, review_status, reviewed_by, assessed_at |
| `readiness_dimension_scores` | id, readiness_assessment_id, dimension_name, score, explanation |

> Các trường **in đậm** thêm vào migration `b3f7a92e1d05` (ISO/IEC compliance). Tất cả nullable để tương thích ngược với records cũ.

**Governance:**

| Bảng | Trường |
|------|--------|
| `policy_violations` | id, dataset_id, violation_type, severity, message, status, created_at |
| `audit_logs` | id, actor_id, action, entity_type, entity_id, payload_json, created_at |

**Operations (sprint 2+):**

| Bảng | Trường |
|------|--------|
| `import_jobs` | id, filename, status, total_rows, processed_rows, errors_json, created_at, completed_at |
| `ai_job_runs` | id, dataset_id, job_type, status, result_json, model_version, started_at, completed_at |

### 6.2. Migration strategy

Chia migration theo lớp, không nhồi hết vào một migration lớn:

1. **Migration 1:** auth + owners + dataset core (users, roles, user_roles, **owners**, datasets, dataset_columns, dataset_tags)
2. **Migration 2:** sensitivity + readiness + lineage (sensitivity_classifications, readiness_assessments, readiness_dimension_scores, lineage_edges)
3. **Migration 3:** governance + audit + operations (policy_violations, audit_logs, import_jobs, ai_job_runs)

### 6.3. Data model notes

- `owners` tách riêng khỏi `users` — owner là team/department, không cần account. `datasets.owner_id` FK → `owners.id`
- `lineage_edges.source_dataset_id` là **nullable** — khi source là external system chưa trong catalog, dùng `source_system` + `source_reference` (string) để mô tả nguồn gốc
- `sensitivity_classifications` lưu cả kết quả, confidence, model version, explanation, classified_at — để audit và version được. Từ migration `b3f7a92e1d05` bổ sung thêm `personal_data_category` (ISO/IEC 27701:2019), `iso_controls`, `applicable_regulations`, `handling_instructions` (ISO/IEC 27002:2022 A.5.13) để tuân thủ tiêu chuẩn quốc tế
- `readiness_assessments` lưu overall_score, current_level, dimension_scores, blocking_gaps, recommended_actions, model_version, prompt_version
- Không embed toàn bộ schema JSON nếu còn muốn search và validate
- ER diagram chi tiết xem [ER_Diagram.md](AI20K-153_ER_Diagram.md)

---

## 7. AI architecture

### 7.1. AI dùng để làm gì trong MVP

1. **Metadata generation** — mô tả business, tóm tắt vai trò, gợi ý tag/domain
2. **Sensitivity classification** — phân loại 4 mức, dựa trên tên bảng/cột, sample values, source system, business context
3. **Owner/domain inference** — gợi ý team quản lý
4. **AI-readiness assessment** — đánh giá 5 tầng, chỉ ra blocking gaps và next actions

### 7.2. Hybrid rules + AI pipeline

```
① Rules pre-check — ISO/IEC 27001:2022 A.5.12 + 27701:2019 §7.3/§7.4
    Phát hiện PII/payment/health/biometric signals cứng
    Xác định personal_data_category (none | personal_data | sensitive_personal_data)
    ↓
② Build prompt payload (chỉ gửi context cần thiết)
    ↓
③ Call LLM (structured output — classification-v2)
    Model: gpt-4o-mini
    ↓
④ Parse + validate output bằng Pydantic schema
    ↓
⑤ Merge rules + model output
    Label: LLM không được downgrade dưới rules floor
    personal_data_category: lấy mức nhạy cảm hơn giữa rules và LLM
    ↓
⑥ Tính ISO compliance fields (deterministic)
    iso_controls        ← _get_iso_controls(label, pdc)
    applicable_regs     ← _get_applicable_regulations(label, pdc)
    handling_instr      ← _get_handling_instructions(label)   [ISO 27002 A.5.13]
    ↓
⑦ Gắn confidence score → nếu < 0.7 → đẩy manual review
    ↓
⑧ Persist final result (audit trail — không overwrite)
```

### 7.3. Ingestion and enrichment flow

```mermaid
flowchart TD
    A[Start scheduled scan or manual import] --> B{Data source reachable?}
    B -- No --> B1[Log scan failure<br/>raise ingestion alert] --> Z[End]
    B -- Yes --> C[Collect technical metadata<br/>dataset name / schema / location / timestamps]
    C --> D{Enough metadata?}
    D -- No --> D1[Mark dataset as partial metadata<br/>needs steward review] --> I
    D -- Yes --> E[Send metadata context to AI agent]
    E --> F[Generate business description and tags]
    F --> G[Infer owner candidate and domain]
    G --> H[Create or update catalog record]
    D1 --> I[Attach provenance and source system]
    H --> I
    I --> J[Build basic lineage<br/>system source to catalog asset]
    J --> K[Save dataset version]
    K --> L[Queue sensitivity classification]
    L --> M[Queue AI-readiness assessment]
    M --> N[Store readiness level<br/>gaps and recommended actions]
    N --> O[Publish searchable asset to catalog]
    O --> Z[End]
```

### 7.4. Sensitivity classification flow

```mermaid
flowchart TD
    A[Dataset enters classification queue] --> B[Extract signals<br/>column names / sample values / source domain / tags]
    B --> C[Classifier + rules engine]
    C --> D{Predicted sensitivity level}
    D -- Public --> P[Mark Public]
    D -- Internal --> I[Mark Internal]
    D -- Confidential --> C1[Mark Confidential]
    D -- Restricted --> R[Mark Restricted]

    P --> E[Apply baseline access policy]
    I --> E
    C1 --> F[Require tighter access scope<br/>audit logging]
    R --> G[Block broad access<br/>require explicit approval]

    E --> H{Policy violation detected?}
    F --> H
    G --> H

    H -- No --> J[Store classification result<br/>update catalog badge]
    H -- Yes --> K[Create governance alert]
    K --> L[Notify IT Admin / Data Steward]
    L --> M[Review exception or remediation]
    M --> J
    J --> N[Expose result to UI and internal API]
```

**Rule-based signals (ISO/IEC 27001:2022 A.5.12 + ISO/IEC 27701:2019):**

| Mức | Nhóm tín hiệu | Ví dụ token |
|-----|--------------|-------------|
| `restricted` | Thanh toán / tài chính (PCI-DSS) | `card_number`, `cvv`, `bank_account`, `routing_number` |
| `restricted` | Định danh chính phủ | `ssn`, `national_id`, `passport`, `tax_id` |
| `restricted` | Y tế / sức khỏe (ISO 27701 §7.4) | `health`, `medical`, `diagnosis`, `patient`, `medication`, `mental_health` |
| `restricted` | Sinh trắc học / di truyền (ISO 27701 §7.4) | `biometric`, `fingerprint`, `dna`, `genetic`, `face_scan` |
| `restricted` | Tiền án tiền sự (ISO 27701 §7.4) | `criminal_record`, `conviction`, `arrest_record` |
| `confidential` | PII thông thường (ISO 27701 §7.3) | `email`, `phone`, `address`, `date_of_birth`, `full_name`, `ip_address` |
| `confidential` | Danh mục đặc biệt — nhân khẩu học (ISO 27701 §7.4) | `race`, `ethnicity`, `religion`, `sexual_orientation`, `political_view`, `trade_union` |
| `internal` | Source system nội bộ | `CRM`, `OMS`, `ERP`, `HRIS` |

**AI-based signals:**
- Hiểu semantic meaning của tên cột mơ hồ
- Phân biệt dataset aggregate với raw user-level
- Phát hiện rủi ro từ ngữ cảnh business
- Xác định `personal_data_category` theo ISO/IEC 27701:2019 §7.3/§7.4

### 7.5. AI-readiness assessment flow

```mermaid
flowchart TD
    A[Dataset metadata snapshot ready] --> B[Run rules-based readiness checks]
    B --> C[Evaluate 5 dimensions]
    C --> C1[Findable]
    C --> C2[Understandable]
    C --> C3[Accessible]
    C --> C4[Trustworthy]
    C --> C5[Safe]

    C1 --> D[LLM assesses semantic completeness]
    C2 --> D
    C3 --> D
    C4 --> D
    C5 --> D

    D --> E[Generate overall readiness score]
    E --> F[Produce blocking gaps]
    F --> G[Recommend next actions]
    G --> H{Human review needed?}
    H -- Yes --> I[Send to data steward review queue]
    H -- No --> J[Persist readiness result]
    I --> J
    J --> K[Expose score in dataset page and dashboard]
```

**AI-readiness dimensions:**

| Dimension | Rules checks | LLM assesses |
|-----------|-------------|--------------|
| **Findable** | Có trong catalog? Search được? Có tag? | — |
| **Understandable** | Có business description? Có field context? | Metadata đủ nghĩa cho AI team hiểu? |
| **Accessible** | Có owner? Có access path? | — |
| **Trustworthy** | Có lineage? Có provenance? Có freshness? | Source-of-truth rõ không? |
| **Safe** | Có sensitivity label? Có policy mapping? | Usable/restricted cho AI use case? |

**AI-readiness progression:**

```mermaid
flowchart TD
    A[1. Findable<br/>dataset is registered and searchable]
    B[2. Understandable<br/>metadata is complete and meaningful]
    C[3. Accessible<br/>access path is defined and programmatic]
    D[4. Trustworthy<br/>lineage is traceable]
    E[5. Safe<br/>AI usage boundary is explicit]

    A --> B --> C --> D --> E
```

### 7.6. AI output format

Mọi AI output phải là structured JSON. Ví dụ:

```json
{
  "business_description": "Order-level dataset for completed customer purchases",
  "tags": ["orders", "sales", "customer"],
  "suggested_owner_team": "commerce-ops",
  "sensitivity": {
    "label": "confidential",
    "confidence": 0.89,
    "evidence": [
      "contains customer-level order history",
      "can be linked to profile data",
      "includes sensitive pricing behavior"
    ]
  },
  "readiness": {
    "overall_score": 68,
    "current_level": "understandable",
    "dimension_scores": {
      "findable": 92,
      "understandable": 74,
      "accessible": 40,
      "trustworthy": 55,
      "safe": 61
    },
    "blocking_gaps": [
      "No confirmed owner assigned",
      "No API or approved access path",
      "Lineage only available at source-system level",
      "Sensitivity classification not yet human-reviewed"
    ],
    "recommended_actions": [
      "Assign data steward or owner",
      "Add approved access request path",
      "Confirm downstream lineage",
      "Review sensitivity label before AI usage"
    ]
  }
}
```

### 7.7. AI guardrails

- Không gửi raw sensitive data toàn phần vào model
- Sample values phải mask hoặc truncate
- Nếu output thiếu field bắt buộc → fail safe
- Nếu confidence thấp → mark review required
- AI đề xuất, human phê duyệt — không auto-approve sensitivity hay access

### 7.8. Edge cases AI cần xử lý

- Dataset tên mơ hồ: `table_01`, `cust_hist_final_v2`
- Aggregate nhưng vẫn suy ra thông tin nhạy cảm nếu join
- Metadata thiếu owner
- Tên cột viết tắt nội bộ: `cust_id`, `cid`, `gmv`
- Schema thay đổi theo thời gian
- Một dataset pha trộn public và restricted
- CSV import sai encoding hoặc delimiter
- Dataset duplicate ngữ nghĩa nhưng khác tên

### 7.9. Model selection

MVP bắt đầu với:
- 1 model text generation / structured output (OpenAI GPT)
- Chưa cần fine-tune
- Chưa cần multi-agent phức tạp
- Embedding model cho semantic search ở phase sau

---

## 8. API design

### 8.1. Catalog

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| GET | `/datasets` | List datasets |
| GET | `/datasets/{id}` | Dataset detail |
| POST | `/datasets/import` | Import CSV metadata |
| PATCH | `/datasets/{id}` | Update metadata |

### 8.2. Search

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| GET | `/search?q=...` | Keyword search |
| GET | `/filters` | Available filter options |

### 8.3. AI-readiness

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| GET | `/datasets/{id}/readiness` | Get readiness result |
| POST | `/datasets/{id}/readiness/recompute` | Re-run readiness assessment |
| POST | `/datasets/{id}/readiness/review` | Submit steward review |

### 8.4. AI jobs

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| POST | `/ai/enrich/{dataset_id}` | Enrich metadata |
| POST | `/ai/classify/{dataset_id}` | Classify sensitivity |
| POST | `/ai/recompute-readiness/{dataset_id}` | Recompute readiness |

### 8.5. Governance

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| GET | `/policies` | List policies |
| POST | `/policies` | Create policy |
| GET | `/violations` | List violations |
| POST | `/datasets/{id}/review` | Review dataset |

### 8.6. Auth

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| POST | `/auth/login` | Login |
| GET | `/auth/me` | Current user |

### 8.7. API contract objects

Contract phải được khóa sớm cho:
- `DatasetSummary`
- `DatasetDetail`
- `SensitivityResult`
- `ReadinessResult`
- `DashboardMetrics`
- `ImportJobResult`

Frontend chỉ code theo contract, không suy đoán field.

---

## 9. Search strategy

### MVP: Keyword + filter

- Keyword search theo tên dataset
- Filter: source system, owner, sensitivity, readiness, tag

### Phase 2: Semantic search

- Embedding cho dataset description + schema summary + tags
- Lexical retrieval → vector retrieval → re-ranking

Không làm semantic search quá sớm vì metadata ban đầu chưa sạch, team dễ tốn thời gian tuning thay vì hoàn thiện catalog coverage.

---

## 10. Governance & security

### 10.1. Nguyên tắc

- `least privilege`
- `auditability`
- `human-in-the-loop`
- `deny by default` với asset nhạy cảm
- `explainability` cho mọi quyết định auto-classification

### 10.2. Role MVP

| Role | Quyền |
|------|-------|
| `admin` | Quản lý user, policy, import source |
| `data_steward` | Review metadata, owner, sensitivity, lineage |
| `viewer` | Chỉ search và xem asset được phép |

### 10.3. MVP policy scope

MVP chỉ cần 3 loại policy:
1. Ai được xem metadata asset nào
2. Dataset sensitivity nào cần review thủ công
3. Dataset nào không được dùng cho AI training

### 10.4. User search & access journey

```mermaid
flowchart LR
    A[User logs in] --> B{Role}
    B -- Viewer / Analyst --> C[Search catalog by keyword]
    B -- Data Steward --> D[Search + edit owned metadata]
    B -- IT Admin --> E[Search + manage policy / alerts]

    C --> F[Filter by owner / sensitivity / tags]
    D --> F
    E --> F

    F --> G[Open dataset detail]
    G --> H[Read description / schema / owner / lineage / sensitivity]
    H --> I{Allowed to access?}
    I -- Yes --> J[Use metadata / call internal API / request downstream access]
    I -- No --> K[Show restriction reason<br/>policy / owner / sensitivity]
    K --> L[Submit access request or contact owner]
    J --> M[Dataset discovered in under 60s]
    L --> N[Governance-reviewed access path]
```

### 10.5. Security checklist

- Auth bắt buộc
- API key cho internal API
- Không log raw sensitive sample values
- Secrets qua env vars hoặc secret manager
- Rate limit endpoint AI/import
- Audit log cho: import, edit metadata, sensitivity override, policy change

---

## 11. Deployment

### 11.1. Mục tiêu

- Có URL public accessible
- Dễ demo, dễ rollback
- Chi phí thấp
- Có thể chạy background job

### 11.2. Environment variables

**Frontend:**
- `NEXT_PUBLIC_API_BASE_URL`

**Backend:**
- `DATABASE_URL`
- `REDIS_URL`
- `OPENAI_API_KEY`
- `JWT_SECRET`
- `API_KEY_SALT`
- `STORAGE_BUCKET` (nếu cần)

### 11.3. CI/CD

```text
.github/
└── workflows/
    ├── ci-frontend.yml    # npm ci → lint → typecheck → build
    ├── ci-backend.yml     # install → pytest → migration check → lint
    └── cd.yml             # trigger on merge main → build → push → deploy
```

---

## 12. Testing strategy

### Backend
- Unit test cho rules classification
- Integration test cho import pipeline
- API test cho catalog CRUD/search
- Contract test cho structured AI output parser

### Frontend
- Component test cho filter/search table
- E2E test cho flow: login → import → search → detail → review

### AI-specific
- Golden test cho prompt output
- Regression set cho dataset nhạy cảm
- Edge case tests: tên cột khó hiểu, schema rỗng, mixed-sensitivity, multilingual metadata

---

## 13. Quyết định kỹ thuật cần khóa sớm

1. CSV import là nguồn ingest chính cho MVP
2. `frontend/` và `backend/` là cấu trúc chính thức
3. Readiness là first-class module, không gộp mơ hồ vào governance
4. AI output phải là structured output
5. Sensitivity và readiness đều dùng `rules + LLM + human review`
6. Lineage MVP chỉ làm `source-to-destination`
7. Semantic search chỉ làm khi core đã ổn
8. MVP chỉ có 1 API duy nhất với JWT auth (không tách internal API riêng)
9. Chỉ ingest metadata, không ingest raw data
10. Sample values gửi cho AI phải mask/truncate
