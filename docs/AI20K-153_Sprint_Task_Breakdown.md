# AI20K-153 Sprint Task Breakdown

Tài liệu này breakdown task triển khai theo từng sprint cho 3 nhóm chính:

- `frontend`
- `backend`
- `ai`

Giả định:

- tổng thời gian: `6 tuần`
- chia thành `3 sprint`, mỗi sprint `2 tuần`
- scope khóa cứng:
  - catalog
  - sensitivity classification
  - AI-readiness scoring
  - governance dashboard
  - deploy online

## 1. Nguyên tắc chia sprint

### Sprint 1

Mục tiêu:

- dựng nền tảng
- chốt contract
- hoàn thiện catalog core skeleton

### Sprint 2

Mục tiêu:

- tích hợp AI core vào workflow chính
- đưa readiness và sensitivity lên UI

### Sprint 3

Mục tiêu:

- hoàn thiện governance, review flow, deploy, polish demo
- nếu còn thời gian thì làm stretch feature

## 2. Sprint 1: Foundation + Catalog Core

## 2.1. Frontend tasks

- Setup `Next.js + TypeScript + Tailwind + shadcn/ui`
- Dựng app shell:
  - layout
  - sidebar
  - top navigation
  - auth guard skeleton
- Tạo route structure:
  - `/login`
  - `/datasets`
  - `/datasets/[id]`
  - `/import`
  - `/dashboard`
- Dựng UI catalog list page:
  - search input
  - filter panel placeholder
  - dataset table
- Dựng UI dataset detail page skeleton:
  - metadata section
  - schema section
  - sensitivity placeholder
  - readiness placeholder
  - lineage placeholder
- Dựng import page:
  - upload CSV UI
  - import status block
- Setup API client layer
- Setup FE types cho:
  - dataset summary
  - dataset detail
  - owner
  - sensitivity badge
  - readiness summary

### Frontend deliverable cuối Sprint 1

- đi được end-to-end các page chính
- hiển thị được mock data hoặc data thật từ API stub

## 2.2. Backend tasks

- Setup `FastAPI + SQLAlchemy + Alembic + PostgreSQL`
- Tạo cấu trúc `backend/app/`
- Setup config:
  - env vars
  - database session
  - CORS
  - auth skeleton
- Thiết kế DB schema đầu tiên:
  - users
  - roles
  - datasets
  - dataset_columns
  - dataset_tags
  - data_sources
  - lineage_edges
  - sensitivity_classifications
  - readiness_assessments
- Tạo migration đầu tiên
- Tạo API cơ bản:
  - `GET /datasets`
  - `GET /datasets/{id}`
  - `POST /datasets/import`
- Viết import service nhận CSV metadata
- Viết dataset repository và catalog service
- Seed dữ liệu mẫu cho OMS / CRM / Inventory
- Tạo OpenAPI contract ban đầu cho FE dùng

### Backend deliverable cuối Sprint 1

- import được metadata cơ bản
- đọc được dataset list và detail từ DB

## 2.3. AI tasks

- Chốt schema structured output cho:
  - metadata enrichment
  - sensitivity classification
  - AI-readiness assessment
- Thiết kế prompt v1 cho:
  - enrichment
  - sensitivity
  - readiness
- Xây rules checklist v1 cho:
  - sensitivity signals
  - readiness dimensions
- Tạo bộ sample dataset metadata để test AI
- Xây parser/validator cho AI output
- Định nghĩa confidence fields
- Chuẩn bị benchmark mini set cho:
  - 10-20 dataset cases
  - gồm easy, ambiguous, risky cases

### AI deliverable cuối Sprint 1

- có prompt v1
- có schema output
- có benchmark set và parser

## 2.4. Sprint 1 definition of done

- FE chạy được local
- BE chạy được local
- DB migration ổn
- import metadata chạy được
- dataset list/detail có dữ liệu
- AI contracts đã chốt

## 3. Sprint 2: AI Core Integration

## 3.1. Frontend tasks

- Kết nối thật catalog list page với API
- Kết nối dataset detail page với API
- Thêm filter hoạt động thật:
  - source system
  - owner
  - sensitivity
  - readiness
- Dựng sensitivity UI:
  - badge
  - explanation section
  - confidence section
- Dựng readiness UI:
  - overall score
  - current level
  - dimension breakdown
  - blocking gaps
  - recommended actions
- Dựng lineage panel cơ bản
- Dựng import status/result page
- Tạo loading / error / empty states chuẩn

### Frontend deliverable cuối Sprint 2

- user thấy được kết quả AI thật trên dataset detail page

## 3.2. Backend tasks

- Tích hợp AI enrichment service vào import pipeline
- Tích hợp sensitivity classification service
- Tích hợp readiness service
- Viết service flow:
  - import metadata
  - enrich metadata
  - classify sensitivity
  - assess readiness
  - persist result
- Viết API:
  - `GET /datasets/{id}/readiness`
  - `POST /datasets/{id}/readiness/recompute`
  - `POST /ai/enrich/{dataset_id}`
  - `POST /ai/classify/{dataset_id}`
  - `POST /ai/recompute-readiness/{dataset_id}`
- Lưu:
  - sensitivity explanation
  - readiness gaps
  - recommended actions
  - confidence
- Tạo background job cho import + AI processing
- Hoàn thiện lineage source-to-destination

### Backend deliverable cuối Sprint 2

- import một dataset xong sẽ sinh đầy đủ:
  - enrichment
  - sensitivity
  - readiness
  - lineage cơ bản

## 3.3. AI tasks

- Hoàn thiện prompt v2 cho enrichment
- Hoàn thiện hybrid sensitivity logic:
  - rules pre-check
  - LLM reasoning
  - confidence gating
- Hoàn thiện readiness scorer:
  - dimension scoring
  - blocking gaps
  - actions
- Xây evaluator cho:
  - classification correctness
  - readiness consistency
- Test edge cases:
  - dataset tên xấu
  - owner thiếu
  - schema mơ hồ
  - mixed-sensitivity
  - aggregate-but-risky
- Tune output để UI render được gọn và dễ hiểu

### AI deliverable cuối Sprint 2

- AI output ổn định đủ để đưa vào product flow chính

## 3.4. Sprint 2 definition of done

- import thật ra kết quả AI
- sensitivity có explanation
- readiness có score, gaps, actions
- FE hiển thị được toàn bộ các kết quả này

## 4. Sprint 3: Governance + Review + Deploy + Demo

## 4.1. Frontend tasks

- Hoàn thiện governance dashboard:
  - total assets
  - metadata completeness
  - sensitivity distribution
  - readiness distribution
  - alert summary
- Dựng review flow UI cho:
  - sensitivity review
  - readiness review
- Hoàn thiện lineage visualization
- Polish UX:
  - table sorting
  - empty states
  - badges
  - cards
  - responsiveness
- Nếu còn thời gian:
  - semantic search UI
  - grounded QA UI

### Frontend deliverable cuối Sprint 3

- sản phẩm usable và demo được

## 4.2. Backend tasks

- Viết governance dashboard aggregation APIs
- Viết review APIs:
  - sensitivity review
  - readiness review
- Bổ sung audit logs cho:
  - import
  - AI output
  - manual review
  - override
- Hoàn thiện auth và role checks
- Chuẩn bị deploy config
- Thiết lập production env
- Seed demo dataset và demo users
- Nếu còn thời gian:
  - semantic search endpoint
  - grounded QA endpoint

### Backend deliverable cuối Sprint 3

- backend production-ready cho demo

## 4.3. AI tasks

- Đánh giá lại benchmark set cuối
- Tối ưu explanation cho readiness và sensitivity
- Thêm review-aware logic:
  - nếu confidence thấp thì mark review required
- Chuẩn hóa output cho dashboard
- Nếu còn thời gian:
  - semantic retrieval pipeline
  - grounded QA pipeline
  - duplicate detection prototype

### AI deliverable cuối Sprint 3

- AI đủ ổn định để demo trực tiếp
- có fallback khi output không chắc chắn

## 4.4. Sprint 3 definition of done

- dashboard chạy được
- review flow chạy được
- app deployed online
- có demo script hoàn chỉnh
- có seed data phù hợp để show AI value

## 5. Stretch task backlog

Chỉ làm khi toàn bộ Sprint 3 core đã xong.

### Frontend stretch

- Semantic search experience
- Grounded Q&A interface
- Steward copilot panel

### Backend stretch

- Vector search indexing
- Retrieval APIs
- Q&A orchestration endpoint

### AI stretch

- Embedding-based semantic search
- Grounded answer generation
- Duplicate/overlap detection
- Lineage suggestion prototype

## 6. Gợi ý phân công theo team 3 người

## Option A: Role-based ownership

### Person 1: Frontend owner

- ownership `frontend/`
- catalog pages
- detail pages
- dashboard UI
- readiness UI

### Person 2: Backend owner

- ownership `backend/`
- DB
- APIs
- import pipeline
- auth
- deploy

### Person 3: AI owner

- prompts
- evaluators
- enrichment
- sensitivity
- readiness
- benchmark and tuning

## Option B: Vertical slices

### Person 1

- catalog list + search + APIs

### Person 2

- dataset detail + lineage + readiness

### Person 3

- AI pipeline + dashboard + review flow

Option A thường ít conflict hơn nếu team còn mới.

## 7. Checklist cuối mỗi sprint

## Cuối Sprint 1

- repo chạy local ổn chưa
- schema đã khóa chưa
- contract FE/BE đã thống nhất chưa
- import flow có dữ liệu thật chưa

## Cuối Sprint 2

- AI output có ổn định chưa
- readiness và sensitivity có explanation chưa
- dataset detail đã đủ thuyết phục chưa

## Cuối Sprint 3

- app đã deployed chưa
- demo flow có trơn tru chưa
- seed data có đủ hay không
- có plan fallback nếu AI output fail không

## 8. Task ưu tiên tuyệt đối

Nếu tiến độ xấu, giữ cho bằng được các task này:

- import metadata
- dataset registry
- search/filter
- AI metadata enrichment
- sensitivity classification
- AI-readiness scoring
- governance dashboard
- deploy online

## 9. Kết luận

Sprint planning tốt cho dự án này phải đảm bảo 2 điều:

- core workflow chạy thật từ đầu đến cuối
- AI nằm trong workflow đó, không phải lớp demo rời

Nghĩa là đến cuối dự án, team phải demo được:

- ingest một dataset
- AI hiểu dataset đó
- AI đánh giá sensitivity
- AI chấm AI-readiness
- user tìm thấy và hiểu dataset đó trong web app
