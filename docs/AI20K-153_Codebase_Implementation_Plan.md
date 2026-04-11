# AI20K-153 Codebase Implementation Plan

Tài liệu này brainstorm cách triển khai source codebase dựa trên toàn bộ định hướng hiện có trong thư mục `docs/`.

Mục tiêu của tài liệu không phải mô tả lại product, mà là trả lời câu hỏi thực dụng:

- bắt đầu code từ đâu
- nên dựng folder và module như thế nào
- thứ tự implement từng lớp ra sao
- module nào là lõi
- các phần AI nên đi vào codebase thế nào để không bị rối

## 1. Nguyên tắc triển khai codebase

Codebase nên bám 5 nguyên tắc:

1. `Frontend` và `backend` tách riêng
2. `AI-readiness` là first-class module, không phải field phụ
3. `Business logic` không nằm trong route hoặc page
4. `AI output` luôn phải có schema và validation
5. `Core workflow` phải chạy end-to-end trước khi làm stretch feature

Core workflow cần code được sớm là:

`import metadata -> enrich metadata -> classify sensitivity -> score AI-readiness -> store -> show in UI -> search -> dashboard`

## 2. Source codebase mục tiêu

```text
repo/
├── frontend/
├── backend/
├── docs/
├── scripts/
├── infra/
├── .github/
├── .env.example
└── docker-compose.yml
```

## 3. Frontend implementation plan

## 3.1. Frontend folder mục tiêu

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
└── next.config.ts
```

## 3.2. Frontend build order

### Phase 1

- setup Next.js + TypeScript + Tailwind
- app layout
- auth pages
- catalog list UI
- dataset detail UI skeleton

### Phase 2

- connect API thật
- search/filter
- dataset detail sections:
  - metadata
  - schema
  - sensitivity
  - readiness
  - lineage

### Phase 3

- dashboard
- review UI
- polish states
- responsive layout

## 3.3. Frontend module responsibility

### `features/catalog`

Chứa:

- dataset list page
- search bar
- filter panel
- pagination/sorting

### `features/datasets`

Chứa:

- dataset detail page
- import page
- metadata cards
- schema viewer

### `features/readiness`

Chứa:

- readiness scorecard
- dimension score breakdown
- blocking gaps list
- recommended actions list
- readiness review UI

### `features/governance`

Chứa:

- dashboard widgets
- alert summary
- policy risk panels

### `features/lineage`

Chứa:

- lineage graph
- source-to-destination cards

## 3.4. Frontend coding rules

- page chỉ compose feature components
- feature component không gọi API trực tiếp nếu đã có service layer
- readiness UI phải tách riêng, không nhét lẫn vào component dashboard chung
- all loading/error/empty states phải được xử lý rõ

## 4. Backend implementation plan

## 4.1. Backend folder mục tiêu

```text
backend/
├── app/
│   ├── api/
│   │   ├── routes/
│   │   └── deps/
│   ├── core/
│   ├── models/
│   ├── schemas/
│   ├── services/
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
├── alembic/
├── tests/
├── requirements.txt
└── Dockerfile
```

## 4.2. Backend build order

### Phase 1

- setup FastAPI
- setup DB session
- create models
- create migrations
- create dataset APIs
- create CSV import flow

### Phase 2

- integrate enrichment pipeline
- integrate sensitivity pipeline
- integrate readiness pipeline
- save AI outputs

### Phase 3

- dashboard aggregation
- review endpoints
- auth/role checks
- deploy config

## 4.3. Backend service map

### `catalog_service.py`

Xử lý:

- dataset CRUD/read
- dataset import orchestration
- dataset detail aggregation

### `classification_service.py`

Xử lý:

- sensitivity rules
- model call for classification
- explanation/confidence
- review-required decision

### `readiness_service.py`

Xử lý:

- readiness rules
- dimension scoring
- LLM assessment
- blocking gaps
- recommended actions

### `ai_enrichment_service.py`

Xử lý:

- business description
- tags
- owner suggestions
- use-case summary

### `policy_service.py`

Xử lý:

- governance rule checks
- risk flags
- dashboard alerts

### `lineage_service.py`

Xử lý:

- source-to-destination lineage
- lineage record assembly

## 4.4. Backend route grouping

### `routes/datasets.py`

- list datasets
- get detail
- import datasets
- update metadata

### `routes/readiness.py`

- get readiness
- recompute readiness
- review readiness

### `routes/ai.py`

- enrich dataset
- classify dataset
- recompute readiness

### `routes/dashboard.py`

- coverage metrics
- readiness distribution
- sensitivity distribution
- alerts

### `routes/auth.py`

- login
- me

## 4.5. Backend coding rules

- route chỉ gọi service
- service chỉ gọi repository và AI layer
- repository không chứa business rule
- prompt không viết inline trong service
- mọi AI output phải parse qua schema

## 5. AI module implementation plan

## 5.1. AI modules nên code thành lớp riêng

AI không nên là vài hàm rải rác trong service.

Nên có:

- `ai/clients/`: wrapper model API
- `ai/parsers/`: parse structured response
- `ai/evaluators/`: benchmark and confidence logic
- `prompts/`: prompt templates theo task

## 5.2. AI tasks chính trong code

### Metadata enrichment

Input:

- dataset name
- schema
- source system
- sample hints

Output:

- description
- tags
- owner suggestion
- use-case summary

### Sensitivity classification

Input:

- schema
- sample hints
- source context
- existing metadata

Output:

- label
- confidence
- evidence
- explanation

### AI-readiness scoring

Input:

- dataset metadata
- lineage state
- owner/access state
- sensitivity state

Output:

- overall score
- level
- dimension scores
- blocking gaps
- next actions

## 5.3. AI coding flow

Nên implement theo flow:

1. rules pre-check
2. build prompt payload
3. call model
4. parse structured output
5. validate schema
6. merge rules + model output
7. persist final result

## 5.4. AI guardrails trong code

- không gửi raw sensitive data toàn phần vào model
- sample values phải mask hoặc truncate
- nếu output thiếu field bắt buộc thì fail safe
- nếu confidence thấp thì mark review required

## 6. Database implementation plan

## 6.1. Tables ưu tiên implement sớm

Sprint đầu nên có:

- `users`
- `roles`
- `datasets`
- `dataset_columns`
- `dataset_tags`
- `lineage_edges`
- `sensitivity_classifications`
- `readiness_assessments`

Sprint sau mới thêm sâu hơn:

- `readiness_dimension_scores`
- `policy_violations`
- `audit_logs`
- `import_jobs`
- `ai_job_runs`

## 6.2. DB migration strategy

- migration đầu cho auth + dataset core
- migration hai cho sensitivity + readiness
- migration ba cho governance + audit

Không nên nhồi hết schema vào một migration lớn ngay từ đầu.

## 7. API contract implementation plan

Contract phải được khóa sớm cho các object này:

- `DatasetSummary`
- `DatasetDetail`
- `SensitivityResult`
- `ReadinessResult`
- `DashboardMetrics`
- `ImportJobResult`

Frontend chỉ nên code theo contract này, không suy đoán field.

## 8. Implementation order theo end-to-end flow

Thứ tự code tốt nhất là:

1. setup repo structure
2. setup FE/BE local run
3. setup DB
4. build dataset import
5. build dataset list/detail
6. add enrichment
7. add sensitivity
8. add readiness
9. add dashboard
10. add review flow
11. deploy
12. polish and stretch

## 9. Những phần tuyệt đối không nên code quá sớm

- semantic search
- chatbot Q&A
- duplicate detection
- lineage suggestion
- multi-agent orchestration
- full policy engine abstraction

Các phần này chỉ nên vào code khi core đã chạy thật.

## 10. Code review focus

Khi review codebase này, nên ưu tiên kiểm tra:

- contract FE/BE có lệch không
- readiness logic có bị hard-code quá sơ sài không
- AI output có parse/validate tử tế không
- route có bị nhét business logic không
- module readiness có được tách thành first-class module không
- import flow có idempotent đủ cho demo không

## 11. Deliverable của codebase tốt

Codebase được xem là đi đúng hướng khi:

- folder structure rõ ràng
- module ownership rõ
- AI code không bị rải rác
- readiness có module riêng ở FE và BE
- import -> AI -> UI là một flow thật, không phải mock ghép
- deploy được mà không cần sửa cấu trúc lớn vào phút cuối

## 12. Kết luận

Plan implement source codebase tốt nhất cho dự án này là:

- tổ chức code theo `frontend/` và `backend/`
- build theo workflow trước, không build theo danh sách feature rời
- xem `AI-readiness` là một module lõi ở mọi lớp:
  - database
  - backend service
  - API
  - frontend UI
- giữ các AI stretch features ở cuối để bảo toàn delivery

Nếu codebase đi đúng plan này, team sẽ có khả năng cao hoàn thành một sản phẩm vừa có chất AI, vừa đủ chắc để demo và phát triển tiếp.
