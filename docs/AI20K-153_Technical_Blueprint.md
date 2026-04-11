# AI20K-153 Product Canvas v2: Technical Blueprint

Tài liệu này tổng hợp các kiến thức kỹ thuật cần để xây dựng MVP cho bài toán `Quản trị dữ liệu và catalog sẵn sàng AI` trong bối cảnh e-commerce, dựa trên nội dung của `AI20K-153_Product_Canvas_v2.md` và định hướng `AI-first` của dự án.

Mục tiêu của tài liệu là trả lời các câu hỏi thực dụng:

- MVP nên xây gì trước
- Frontend nên dùng gì
- Backend nên dùng gì
- AI được áp dụng vào đâu, vì sao, và triển khai như thế nào
- Dữ liệu nên được tổ chức ra sao
- Dự án nên deploy như thế nào
- Codebase nên chia thế nào để dễ phát triển theo nhóm

## 1. Tóm tắt bài toán kỹ thuật

Doanh nghiệp e-commerce có dữ liệu nằm rải rác ở nhiều hệ thống như `OMS`, `PIM`, `CRM`, `Inventory`, `HR`, `Finance`. Vấn đề không chỉ là “lưu dữ liệu”, mà là:

- Không biết có dataset nào tồn tại
- Không biết dataset thuộc ai
- Không biết mức độ nhạy cảm của dataset
- Không biết lineage cơ bản của dataset
- Không enforce được governance một cách nhất quán
- Không đủ điều kiện để các team AI/analytics dùng dữ liệu nhanh và an toàn

Từ góc độ kỹ thuật, đây là bài toán kết hợp giữa:

- `metadata management`
- `catalog search`
- `data governance`
- `AI-assisted enrichment`
- `internal platform engineering`

Nó không phải bài toán ETL hoàn chỉnh, không phải data warehouse hoàn chỉnh, và cũng không phải MLOps đầy đủ. MVP nên giữ phạm vi đúng như đề bài: `catalog + AI-readiness + classification + lineage + policy visibility`.

## 2. Định nghĩa MVP nên làm gì

### 2.1. MVP phải có

MVP hợp lý nên có 7 capability cốt lõi:

1. `Catalog ingestion`
   - Import metadata từ CSV hoặc form admin
   - Có thể hỗ trợ scan dữ liệu mẫu từ 2-3 nguồn chính như `OMS`, `CRM`, `Inventory`

2. `Dataset registry`
   - Mỗi dataset có record rõ ràng:
     - tên
     - mô tả
     - owner
     - source system
     - schema
     - sensitivity level
     - trạng thái AI-readiness
     - lineage cơ bản

3. `Search and filter`
   - Tìm dataset theo tên
   - Lọc theo owner, source system, sensitivity, tag

4. `AI-assisted metadata enrichment`
   - AI hỗ trợ sinh mô tả business-friendly
   - Gợi ý tag/domain
   - Gợi ý owner hoặc data steward candidate

5. `Sensitivity classification`
   - Gán `Public / Internal / Confidential / Restricted`
   - Có giải thích ngắn vì sao bị gán nhãn đó

6. `AI-readiness assessment`
   - Chấm dataset theo 5 tầng:
     - `Findable`
     - `Understandable`
     - `Accessible`
     - `Trustworthy`
     - `Safe`
   - Trả về:
     - overall score
     - current level
     - blocking gaps
     - recommended next actions

7. `Governance dashboard`
   - Hiển thị asset coverage
   - Hiển thị dataset chưa đủ metadata
   - Hiển thị policy violations hoặc risk flags
   - Hiển thị phân bố readiness level

### 2.2. MVP không nên làm

Không nên cố làm các phần này ngay:

- ETL đồng bộ dữ liệu thời gian thực
- Deep integration với mọi hệ thống doanh nghiệp
- Fine-grained RBAC phức tạp
- Full data quality engine
- Auto-remediation policy
- Chatbot tự do truy vấn toàn bộ data landscape
- Multi-tenant architecture

Nếu làm quá nhiều, team sẽ sa vào hạ tầng thay vì giải quyết core problem.

## 3. Stack đề xuất cho MVP

## 3.1. Frontend nên dùng gì

### Lựa chọn đề xuất

- `Next.js 15+`
- `TypeScript`
- `Tailwind CSS`
- `shadcn/ui`
- `TanStack Query`
- `React Hook Form + Zod`
- `Mermaid` hoặc `React Flow` cho lineage visualization

### Vì sao phù hợp

- `Next.js` phù hợp cho web app có auth, dashboard, form, table, và deploy nhanh
- `TypeScript` giảm lỗi domain model khi làm với metadata và policy states
- `Tailwind + shadcn/ui` giúp ra UI chuyên nghiệp nhanh, hợp bài toán dashboard nội bộ
- `TanStack Query` phù hợp cho catalog search, filter, detail page, refresh state
- `Zod` giúp validate dữ liệu form và giữ contract rõ giữa FE và BE
- `React Flow` phù hợp nếu lineage cần trực quan hơn Mermaid trong production UI

### Các màn hình FE quan trọng

- Login
- Catalog list page
- Dataset detail page
- Dataset import page
- Governance dashboard
- AI-readiness review page
- Admin policy page
- User management page

### Component quan trọng

- Search bar
- Filter panel
- Dataset table
- Sensitivity badge
- Owner card
- Lineage graph
- Policy alert panel
- Readiness score card
- Blocking gaps panel
- Recommended actions panel

## 3.2. Backend nên dùng gì

### Lựa chọn đề xuất

- `FastAPI`
- `Python 3.12`
- `SQLAlchemy`
- `Pydantic`
- `PostgreSQL`
- `Alembic`
- `Redis` nếu cần queue/cache nhẹ
- `Celery` hoặc `RQ` cho background jobs

### Vì sao phù hợp

- `FastAPI` rất hợp với bài toán internal API, metadata APIs, OpenAPI docs, và tích hợp AI service
- `Python` phù hợp khi AI, classification, ingestion, rule engine đều nằm cùng hệ sinh thái
- `PostgreSQL` đủ mạnh cho metadata catalog MVP
- `Pydantic` rất phù hợp để chuẩn hóa request/response/schema
- `Alembic` cần thiết nếu schema evolving nhanh trong giai đoạn MVP
- Background jobs cần thiết vì classification, enrichment, import không nên block request web

### API groups nên có

- `auth`
- `users`
- `datasets`
- `catalog-search`
- `lineage`
- `policies`
- `alerts`
- `imports`
- `ai-jobs`

### Backend responsibility rõ ràng

- Nhận metadata import từ admin hoặc connector
- Chuẩn hóa metadata thô
- Lưu catalog records
- Gọi AI service để enrich metadata
- Chạy rules/classification/readiness assessment
- Trả dữ liệu đã chuẩn hóa cho FE
- Audit hành động quan trọng

## 3.3. Database nên thiết kế thế nào

### Các bảng cốt lõi

- `users`
- `roles`
- `datasets`
- `dataset_versions`
- `dataset_columns`
- `dataset_tags`
- `data_sources`
- `owners`
- `lineage_edges`
- `sensitivity_classifications`
- `readiness_assessments`
- `readiness_dimension_scores`
- `policy_rules`
- `policy_violations`
- `import_jobs`
- `ai_job_runs`
- `audit_logs`

### Trường quan trọng trong `datasets`

- `id`
- `name`
- `slug`
- `description`
- `business_description`
- `source_system`
- `owner_id`
- `sensitivity_level`
- `readiness_level`
- `readiness_score`
- `status`
- `last_scanned_at`
- `last_reviewed_at`
- `created_at`
- `updated_at`

### Các lưu ý data model

- Dùng `dataset_versions` để giữ lịch sử metadata vì mô tả, sensitivity hoặc lineage có thể thay đổi
- `sensitivity_classifications` nên lưu cả:
  - kết quả
  - confidence
  - model version
  - explanation
  - classified_at
- `readiness_assessments` nên lưu cả:
  - overall_score
  - current_level
  - dimension_scores
  - blocking_gaps
  - recommended_actions
  - model_version
  - prompt_version
  - reviewed_by
  - assessed_at
- `lineage_edges` nên bắt đầu đơn giản: `source -> target`
- Không nên embed toàn bộ schema JSON vô tổ chức nếu còn muốn search và validate tốt

## 4. AI áp dụng vào đâu

AI trong bài toán này không phải để “chat cho hay”, mà để xử lý các phần đắt công sức và khó scale bằng tay.

### 4.1. AI dùng để làm gì trong MVP

1. `Metadata generation`
   - Viết mô tả dataset thân thiện với business
   - Tóm tắt vai trò của dataset
   - Gợi ý tag/domain

2. `Sensitivity classification`
   - Phân loại dataset theo 4 mức sensitivity
   - Dựa trên tên bảng, tên cột, sample values, source system, business context

3. `Owner/domain inference`
   - Gợi ý dataset này thuộc team nào quản lý

4. `Data readiness assessment`
   - Đánh giá dataset đang ở mức Findable / Understandable / Accessible / Trustworthy / Safe
   - Chỉ ra blocking gaps và next actions để dùng được cho AI/ML

### 4.2. AI không nên làm hoàn toàn tự động

- Không nên để AI tự cấp quyền truy cập
- Không nên để AI tự sửa metadata nhạy cảm mà không có review
- Không nên chỉ dùng LLM để classify sensitivity mà bỏ qua rule-based guardrails
- Không nên đưa raw sensitive data lớn vào prompt

### 4.3. Cách triển khai AI đúng cho bài toán này

### Kiến trúc nên là hybrid `rules + AI`

Flow đúng hơn:

1. Thu metadata kỹ thuật
2. Chạy rule-based pre-check
3. Chỉ gửi phần context cần thiết vào model
4. Nhận về kết quả có cấu trúc
5. Validate output bằng schema
6. Gắn confidence score
7. Nếu confidence thấp thì đẩy sang manual review

### AI-readiness là core feature, không phải badge phụ

AI-readiness không nên chỉ là một field đơn giản kiểu `ready/not-ready`.

Nó nên là một lớp đánh giá riêng, vì sản phẩm cần trả lời được:

- dataset này có thể dùng cho AI chưa
- chưa dùng được thì thiếu gì
- cần hành động gì để nâng mức readiness

Thiết kế hợp lý là:

- `rules` kiểm tra điều kiện tối thiểu
- `LLM` đánh giá semantic completeness và usability
- `human review` override khi cần

### AI-readiness dimensions nên chấm thế nào

`Findable`
- Có trong catalog chưa
- Search được chưa
- Có tag/domain chưa

`Understandable`
- Có business description chưa
- Có field/schema context chưa
- AI team có thể hiểu được dataset dùng làm gì chưa

`Accessible`
- Có owner rõ chưa
- Có access path hoặc request path chưa
- Có thể lấy metadata hoặc access programmatically chưa

`Trustworthy`
- Có lineage chưa
- Có provenance và freshness chưa
- Có source-of-truth rõ chưa

`Safe`
- Có sensitivity classification chưa
- Có policy mapping chưa
- Có xác nhận usable/restricted cho AI use case chưa

### Output AI-readiness nên có cấu trúc

Ít nhất nên trả:

- `overall_score`
- `current_level`
- `dimension_scores`
- `blocking_gaps`
- `recommended_actions`
- `confidence`

### Ví dụ cho sensitivity classification

Rule-based signals:

- cột chứa `email`, `phone`, `address`, `dob`
- cột chứa `card`, `payment`, `token`
- nguồn từ `CRM`, `OMS`, `Finance`
- mô tả chứa từ khóa chỉ PII hoặc thanh toán

AI-based signals:

- hiểu semantic meaning của tên cột mơ hồ
- phân biệt dataset aggregate với raw user-level dataset
- phát hiện rủi ro từ ngữ cảnh business

### Kết quả output AI nên ở dạng structured

Ví dụ:

```json
{
  "business_description": "Order-level dataset for completed customer purchases",
  "tags": ["orders", "sales", "customer"],
  "suggested_owner_team": "commerce-ops",
  "sensitivity_level": "confidential",
  "readiness_level": "understandable",
  "confidence": 0.84,
  "explanation": [
    "Contains order-level customer information",
    "Likely joinable with customer profile data",
    "Needs tighter access control before AI training"
  ]
}
```

### 4.4. Dùng model gì

Tùy ngân sách và yêu cầu, có thể dùng:

- `OpenAI GPT` cho metadata generation và classification reasoning
- Embedding model cho semantic search ở phase sau

MVP nên bắt đầu với:

- 1 model text generation / structured output
- chưa cần fine-tune
- chưa cần multi-agent phức tạp

### 4.5. Edge cases AI cần xử lý

- Dataset tên rất mơ hồ như `table_01`, `cust_hist_final_v2`
- Dữ liệu aggregate nhưng vẫn suy ra thông tin nhạy cảm nếu join với bảng khác
- Metadata thiếu owner
- Tên cột viết tắt nội bộ
- Schema thay đổi theo thời gian
- Một dataset có dữ liệu pha trộn public và restricted
- CSV import sai encoding hoặc sai delimiter
- Dataset duplicate về mặt ngữ nghĩa nhưng khác tên

## 5. Search nên làm thế nào

### MVP search

MVP chỉ cần:

- keyword search
- filter theo:
  - source system
  - owner
  - sensitivity
  - readiness
  - tag

### Phase 2

Sau khi MVP ổn mới thêm:

- semantic search bằng embeddings
- synonym mapping
- suggested related datasets

### Vì sao không nên làm semantic search quá sớm

- Dữ liệu metadata ban đầu chưa sạch thì embedding search cũng không tốt
- Team dễ tốn thời gian tuning search thay vì hoàn thiện catalog coverage
- Product value ban đầu nằm ở discoverability và governance, không nằm ở fancy retrieval

## 6. Governance và Security cần hiểu gì

Đây là phần rất quan trọng vì sản phẩm đụng vào metadata của dữ liệu nhạy cảm.

### 6.1. Những nguyên tắc cơ bản

- `least privilege`
- `auditability`
- `human-in-the-loop`
- `deny by default` với asset nhạy cảm
- `explainability` cho mọi quyết định auto-classification

### 6.2. Role tối thiểu cho MVP

- `admin`
  - quản lý user, policy, import source
- `data_steward`
  - review metadata, owner, sensitivity, lineage
- `viewer`
  - chỉ search và xem asset được phép xem

### 6.3. Security checklist

- Auth bắt buộc
- API key cho internal API
- Không log raw sensitive sample values bừa bãi
- Mã hóa secret bằng env vars hoặc secret manager
- Rate limit endpoint AI/import
- Audit log cho:
  - import
  - edit metadata
  - sensitivity override
  - policy change
  - access request

### 6.4. Governance logic nên bắt đầu thế nào

MVP chỉ cần 3 loại policy:

- ai được xem metadata asset nào
- dataset sensitivity nào cần review thủ công
- dataset nào không được dùng cho AI training

Cần tránh viết policy engine quá trừu tượng ngay từ đầu.

## 7. Kiến trúc hệ thống đề xuất

### 7.1. Logical architecture

- `Frontend Web App`
- `Backend API`
- `AI Enrichment Service`
- `Background Worker`
- `PostgreSQL`
- `Optional Redis`
- `Object storage` nếu cần lưu file import

### 7.2. Runtime flow

1. Admin import file CSV metadata hoặc tạo data source config
2. Backend tạo `import_job`
3. Worker đọc job, chuẩn hóa dữ liệu
4. AI service enrich metadata
5. Rule engine classify sensitivity
6. Catalog record được upsert vào DB
7. FE hiển thị asset lên catalog
8. Governance dashboard tổng hợp coverage và violation

### 7.3. Monolith hay microservices

MVP nên là `modular monolith`, không nên microservices.

Lý do:

- Team nhỏ
- Scope còn biến động
- AI, ingestion, governance, CRUD đều cần đổi rất nhanh
- Microservices làm tăng chi phí deploy, tracing, auth, networking

## 8. Nên deploy như thế nào

## 8.1. Mục tiêu deploy của MVP

- Có URL public hoặc internal accessible
- Dễ demo
- Dễ rollback
- Chi phí thấp
- Có thể chạy background job

## 8.2. Phương án deploy thực dụng

### Frontend

- Deploy `Next.js` trên `Vercel`

### Backend

- Deploy `FastAPI` trên:
  - `Render`
  - `Railway`
  - hoặc `Fly.io`

### Database

- `Neon`, `Supabase Postgres`, hoặc `Render Postgres`

### File storage

- `S3-compatible storage` nếu cần upload/import CSV

### Queue/Cache

- `Upstash Redis` hoặc Redis managed service nếu cần background jobs

### Secret management

- Dùng environment variables từ platform deploy

## 8.3. Nếu muốn deploy đơn giản hơn nữa

Có thể deploy cả frontend và backend trên cùng một hạ tầng:

- Next.js frontend
- FastAPI backend container
- PostgreSQL managed

Đây là cấu hình đủ tốt cho hackathon hoặc pilot sớm.

## 8.4. CI/CD nên có gì

- Lint FE
- Lint BE
- Type check FE
- Test API cơ bản
- Migration check
- Build FE
- Build backend image

## 8.5. Các biến môi trường thường cần

### Frontend

- `NEXT_PUBLIC_API_BASE_URL`

### Backend

- `DATABASE_URL`
- `REDIS_URL`
- `OPENAI_API_KEY`
- `JWT_SECRET`
- `API_KEY_SALT`
- `STORAGE_BUCKET`
- `STORAGE_REGION`

## 9. Cấu trúc codebase nên chia thế nào

Với bài toán này và timeline `6 tuần`, tôi khuyến nghị chốt theo hướng `frontend/` và `backend/` tách biệt ngay từ đầu. Đây nên là cấu trúc chính thức của dự án, không chỉ là phương án “đơn giản hơn”.

Lý do:

- team nhỏ, cần chia việc nhanh và rõ
- frontend và backend có vòng lặp phát triển khác nhau
- dễ deploy riêng từng phần
- dễ onboarding hơn
- giảm thời gian dựng tooling so với monorepo nhiều lớp

Nói ngắn gọn:

- `frontend/` chịu trách nhiệm UI/UX, auth flow phía client, catalog UI, dashboard, lineage và readiness visualization
- `backend/` chịu trách nhiệm API, auth, ingestion, AI pipeline, persistence, governance logic

### Cấu trúc root đề xuất

```text
repo/
├── frontend/                   # Next.js frontend
├── backend/                    # FastAPI backend
├── docs/                       # product, architecture, diagrams
├── scripts/                    # setup, migration helpers, local tooling
├── infra/                      # docker, deploy manifests, reverse proxy
├── .github/                    # CI/CD workflows
├── .env.example
└── docker-compose.yml
```

### Vì sao không ưu tiên monorepo `apps/` / `packages/` ở giai đoạn này

- chưa có nhu cầu shared package phức tạp
- chưa cần tách worker thành service độc lập
- shared types có thể đi qua `OpenAPI` trước
- team dễ tốn thời gian vào tổ chức repo thay vì shipping product

Nếu sau này dự án lớn hơn, vẫn có thể refactor từ:

```text
frontend/ + backend/
```

thành:

```text
apps/ + packages/
```

mà không làm sai hướng ban đầu.

### Cấu trúc backend gợi ý

```text
backend/
├── app/
│   ├── api/
│   │   ├── routes/
│   │   └── deps/
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   └── database.py
│   ├── models/
│   ├── schemas/
│   ├── services/
│   │   ├── catalog_service.py
│   │   ├── lineage_service.py
│   │   ├── policy_service.py
│   │   ├── classification_service.py
│   │   ├── readiness_service.py
│   │   └── ai_enrichment_service.py
│   ├── repositories/
│   ├── prompts/
│   │   ├── enrichment/
│   │   ├── classification/
│   │   └── readiness/
│   ├── ai/
│   │   ├── clients/
│   │   ├── parsers/
│   │   ├── evaluators/
│   │   └── embeddings/
│   ├── workers/
│   └── main.py
├── alembic.ini
├── alembic/
├── tests/
├── requirements.txt
└── Dockerfile
```

### Giải thích cấu trúc backend

- `api/routes/`: các endpoint HTTP, giữ mỏng, không nhét business logic dài
- `core/`: config, security, database session, shared app setup
- `models/`: ORM models
- `schemas/`: Pydantic request/response schemas
- `services/`: business logic chính của catalog, sensitivity, readiness, governance
- `repositories/`: truy cập DB, tách khỏi service để test dễ hơn
- `prompts/`: lưu prompt template theo domain bài toán, tránh hard-code
- `ai/clients/`: wrapper cho model APIs
- `ai/parsers/`: parse structured outputs và validation
- `ai/evaluators/`: logic benchmark, confidence checks, failure analysis
- `ai/embeddings/`: semantic retrieval, duplicate detection nếu triển khai
- `workers/`: background jobs cho import, enrichment, classification, readiness recompute
- `tests/`: unit, integration, contract tests

### Cấu trúc frontend gợi ý

```text
frontend/
├── src/
│   ├── app/
│   ├── components/
│   ├── features/
│   │   ├── auth/
│   │   ├── catalog/
│   │   ├── datasets/
│   │   ├── lineage/
│   │   ├── governance/
│   │   └── readiness/
│   ├── lib/
│   ├── hooks/
│   ├── services/
│   ├── types/
│   └── styles/
├── public/
├── tests/
├── package.json
├── next.config.ts
└── Dockerfile
```

### Giải thích cấu trúc frontend

- `app/`: route segments, layouts, page composition
- `components/`: UI dùng chung, không gắn cứng domain
- `features/`: chia theo business domain để team dễ làm song song
- `features/catalog/`: catalog list, search, filters
- `features/datasets/`: dataset detail, import, metadata editing
- `features/lineage/`: lineage viewer và lineage panel
- `features/governance/`: policy alerts, dashboard widgets
- `features/readiness/`: readiness scorecard, gaps, actions, review UI
- `services/`: API client calls sang backend
- `types/`: FE-facing types, nên sync từ API schema nếu có thể
- `tests/`: component tests, integration tests, e2e tests

### Cách FE và BE phối hợp với nhau

- contract chính nên đi qua `OpenAPI`
- frontend không tự đoán shape dữ liệu
- readiness, sensitivity, lineage nên có response schema rõ ràng
- mọi AI output hiển thị ra UI phải đi qua backend validation trước

### Cách chia việc theo structure này

Đây là lợi ích thực tế nhất của cấu trúc `frontend/` và `backend/`.

Có thể chia song song như sau:

- 1 người làm `frontend/catalog + dataset detail`
- 1 người làm `frontend/governance + readiness UI`
- 1 người làm `backend/api + DB + AI services`

Hoặc nếu có 2 người:

- 1 người ownership `frontend/`
- 1 người ownership `backend/`

### Quy tắc giữ codebase không bị rối

- route chỉ gọi service, không chứa business logic dài
- service không query DB trực tiếp nếu đã có repository layer
- prompt phải nằm trong `backend/app/prompts/`
- logic AI parsing/validation không nằm trong route
- frontend chia theo `features/`, không dồn hết vào `components/`
- readiness phải là first-class module, không nhét lẫn vào governance một cách mơ hồ

### Nguyên tắc chia module

- Chia theo `business domain`, không chia theo kiểu “utils khắp nơi”
- Tách `services` và `repositories`
- Tách `AI-specific logic` khỏi HTTP routes
- Mọi prompt template nên nằm riêng, không hard-code rải rác
- `AI-readiness` nên là module riêng ở cả FE và BE
- FE và BE giao tiếp qua API contract rõ ràng, không coupling ngầm bằng field ad-hoc

## 10. Cần những API nào cho MVP

### Catalog APIs

- `GET /datasets`
- `GET /datasets/{id}`
- `POST /datasets/import`
- `PATCH /datasets/{id}`

### Search APIs

- `GET /search?q=...`
- `GET /filters`

### Governance APIs

- `GET /policies`
- `POST /policies`
- `GET /violations`
- `POST /datasets/{id}/review`

### AI-readiness APIs

- `GET /datasets/{id}/readiness`
- `POST /datasets/{id}/readiness/recompute`
- `POST /datasets/{id}/readiness/review`

### AI APIs hoặc internal jobs

- `POST /ai/enrich/{dataset_id}`
- `POST /ai/classify/{dataset_id}`
- `POST /ai/recompute-readiness/{dataset_id}`

### Auth APIs

- `POST /auth/login`
- `GET /auth/me`

## 11. Testing strategy nên ra sao

### Backend

- Unit test cho rules classification
- Integration test cho import pipeline
- API test cho catalog CRUD/search
- Contract test cho structured AI output parser

### Frontend

- Component test cho filter/search table
- E2E test cho flow:
  - login
  - import
  - search
  - open dataset detail
  - review classification

### AI-specific test

- Golden test cho prompt output
- Regression set cho dataset nhạy cảm
- Test các edge case về:
  - tên cột khó hiểu
  - schema rỗng
  - mixed-sensitivity datasets
  - multilingual metadata

## 12. Roadmap phát triển hợp lý

### Phase 1: Functional MVP

- Login
- Dataset CRUD
- CSV import
- Search and filter
- AI-readiness scoring
- Manual lineage
- Basic sensitivity classification
- Dashboard cơ bản

### Phase 2: AI-assisted catalog

- AI metadata generation
- Suggested tags
- Suggested owner
- Review workflow
- Confidence-based approval queue
- Semantic search

### Phase 3: Better discoverability and governance

- Semantic search
- Better lineage graph
- Policy templates
- Access request workflow
- AI readiness scoring

## 13. Những quyết định kỹ thuật nên chốt sớm

- Chỉ ingest metadata hay ingest sample rows
- Có cho AI thấy sample values hay chỉ schema
- Sensitivity classification dùng rule-only, AI-only, hay hybrid
- Readiness score là rule-based hay human-reviewed
- Lineage sẽ nhập tay, CSV import, hay suy luận bán tự động
- Internal API sẽ chỉ read-only hay có write scopes

Nếu không chốt sớm, team sẽ dễ xây chồng chéo.

## 14. Khuyến nghị cuối cùng

### Nếu mục tiêu là làm MVP tốt và demo mạnh

Nên chốt stack như sau:

- FE: `Next.js + TypeScript + Tailwind + shadcn/ui`
- BE: `FastAPI + PostgreSQL + SQLAlchemy + Pydantic`
- Worker: `Python background jobs`
- AI: `LLM structured output + rule-based validation`
- Deploy:
  - FE trên `Vercel`
  - BE trên `Render/Railway/Fly.io`
  - DB trên `Neon/Supabase Postgres`

### Những điểm tạo khác biệt khi chấm sản phẩm

- Search nhanh, dễ dùng
- Metadata rõ ràng, business-friendly
- Sensitivity classification có giải thích
- AI-readiness score có blocking gaps và next actions
- Governance dashboard dễ hiểu
- Lineage nhìn trực quan
- Có ranh giới rõ giữa `AI hỗ trợ` và `human approval`

### Một nguyên tắc quan trọng

Đây là sản phẩm `data platform nội bộ có AI hỗ trợ`, không phải chatbot thuần AI. Nếu kiến trúc xoay quanh “chat trước, data sau” thì rất dễ lệch khỏi bài toán gốc.
