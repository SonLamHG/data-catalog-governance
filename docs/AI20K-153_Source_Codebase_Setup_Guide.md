# AI20K-153 Source Codebase Setup Guide

Tài liệu này mô tả cách setup source codebase cho dự án AI20K-153 theo hướng triển khai thực tế, bám theo các định hướng đã chốt trong thư mục `docs/`.

Mục tiêu là giúp team trả lời rõ:

- frontend cần làm gì
- backend cần làm gì
- database cần setup thế nào
- schema DB cụ thể ra sao
- CI/CD nên dựng thế nào
- tích hợp GitHub ra sao
- pull request flow nên vận hành như thế nào

## 1. Mục tiêu kiến trúc

Codebase chính thức nên được tổ chức như sau:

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

Lý do chọn hướng này:

- dễ chia việc cho team nhỏ
- frontend và backend có vòng đời riêng
- deploy riêng được
- tránh tốn thời gian vào monorepo tooling quá sớm

## 2. Thứ tự triển khai tổng thể

Thứ tự đúng để tránh vỡ kiến trúc:

1. setup repo structure
2. setup database local bằng Docker
3. setup backend skeleton
4. setup frontend skeleton
5. tạo schema DB và migration
6. làm import metadata
7. làm dataset APIs
8. nối frontend với backend
9. tích hợp AI enrichment
10. tích hợp sensitivity classification
11. tích hợp AI-readiness scoring
12. làm governance dashboard
13. setup CI/CD
14. deploy

## 3. Setup frontend

## 3.1. Tech stack

Frontend nên dùng:

- `Next.js`
- `TypeScript`
- `Tailwind CSS`
- `shadcn/ui`
- `TanStack Query`
- `React Hook Form`
- `Zod`

## 3.2. Khởi tạo frontend

```bash
npx create-next-app@latest frontend --ts --tailwind --eslint --app
```

Sau đó cài các package chính:

```bash
cd frontend
npm install @tanstack/react-query react-hook-form zod @hookform/resolvers axios
npm install lucide-react clsx tailwind-merge
```

Khởi tạo `shadcn/ui`:

```bash
npx shadcn@latest init
```

## 3.3. Cấu trúc frontend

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

## 3.4. Frontend cần làm gì

### Foundation

- app layout
- navigation
- auth guard
- API client
- React Query provider

### Product pages

- login page
- dataset list page
- dataset detail page
- import page
- dashboard page

### Core features

- search và filter
- dataset metadata UI
- sensitivity UI
- AI-readiness UI
- lineage UI
- governance widgets

## 3.5. Thứ tự làm frontend

### Bước 1

- setup project
- layout
- route skeleton

### Bước 2

- dataset list UI
- dataset detail skeleton
- import UI

### Bước 3

- connect APIs thật
- search/filter
- readiness scorecard
- sensitivity section

### Bước 4

- dashboard
- review UI
- polish UX

## 3.6. Environment frontend

Ví dụ `.env.local`:

```env
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

## 4. Setup backend

## 4.1. Tech stack

Backend nên dùng:

- `FastAPI`
- `Python 3.12`
- `SQLAlchemy`
- `Alembic`
- `Pydantic`
- `PostgreSQL`
- `Redis` hoặc queue nếu cần background jobs

## 4.2. Khởi tạo backend

```bash
mkdir backend
cd backend
python -m venv .venv
.venv\Scripts\activate
```

Cài package:

```bash
pip install fastapi uvicorn sqlalchemy psycopg[binary] alembic pydantic pydantic-settings
pip install python-jose passlib[bcrypt] python-multipart
pip install openai
pip install celery redis
```

Lưu dependency:

```bash
pip freeze > requirements.txt
```

## 4.3. Cấu trúc backend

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

## 4.4. Backend cần làm gì

### Core platform

- config/env loading
- DB session
- auth
- API routing
- OpenAPI docs

### Product logic

- dataset import
- dataset registry
- dataset detail aggregation
- search/filter API
- governance dashboard API

### AI logic

- metadata enrichment
- sensitivity classification
- AI-readiness scoring
- review path

## 4.5. Thứ tự làm backend

### Bước 1

- setup FastAPI app
- setup config
- setup DB
- setup auth skeleton

### Bước 2

- models
- migrations
- dataset APIs
- CSV import

### Bước 3

- AI services
- sensitivity
- readiness
- lineage

### Bước 4

- dashboard APIs
- review APIs
- audit logs
- deploy config

## 4.6. Environment backend

Ví dụ `.env`:

```env
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/ai20k
REDIS_URL=redis://localhost:6379/0
OPENAI_API_KEY=your_key_here
JWT_SECRET=change_me
API_KEY_SALT=change_me_too
```

## 5. Setup database

## 5.1. Local DB bằng Docker

File `docker-compose.yml` tối thiểu:

```yaml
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

Chạy:

```bash
docker compose up -d
```

## 5.2. Alembic setup

Trong `backend/`:

```bash
alembic init alembic
alembic revision --autogenerate -m "init schema"
alembic upgrade head
```

## 6. Schema DB cụ thể

## 6.1. Các bảng lõi

### `users`

- `id`
- `email`
- `password_hash`
- `full_name`
- `is_active`
- `created_at`

### `roles`

- `id`
- `name`

### `user_roles`

- `user_id`
- `role_id`

### `datasets`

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

### `dataset_columns`

- `id`
- `dataset_id`
- `column_name`
- `data_type`
- `description`
- `nullable`
- `sample_hint`

### `dataset_tags`

- `id`
- `dataset_id`
- `tag`

### `lineage_edges`

- `id`
- `source_dataset_id`
- `source_system`
- `target_dataset_id`
- `edge_type`
- `confidence`
- `created_at`

### `sensitivity_classifications`

- `id`
- `dataset_id`
- `label`
- `confidence`
- `explanation`
- `evidence_json`
- `model_version`
- `prompt_version`
- `review_status`
- `reviewed_by`
- `classified_at`

### `readiness_assessments`

- `id`
- `dataset_id`
- `overall_score`
- `current_level`
- `confidence`
- `blocking_gaps_json`
- `recommended_actions_json`
- `model_version`
- `prompt_version`
- `review_status`
- `reviewed_by`
- `assessed_at`

### `readiness_dimension_scores`

- `id`
- `readiness_assessment_id`
- `dimension_name`
- `score`
- `explanation`

### `policy_violations`

- `id`
- `dataset_id`
- `violation_type`
- `severity`
- `message`
- `status`
- `created_at`

### `audit_logs`

- `id`
- `actor_id`
- `action`
- `entity_type`
- `entity_id`
- `payload_json`
- `created_at`

## 6.2. Migration strategy

Nên chia migration theo lớp:

1. auth + dataset core
2. sensitivity + readiness
3. governance + audit

Không nên nhét toàn bộ schema vào một migration quá lớn.

## 7. API contracts

Các object chính nên được định nghĩa sớm:

- `DatasetSummary`
- `DatasetDetail`
- `SensitivityResult`
- `ReadinessResult`
- `DashboardMetrics`
- `ImportJobResult`

Frontend chỉ nên code theo contract này.

## 8. CI/CD setup

## 8.1. Mục tiêu CI/CD

- kiểm tra code trước khi merge
- build tự động
- giảm lỗi giữa frontend và backend
- deploy tự động sau khi merge `main`

## 8.2. GitHub Actions structure

```text
.github/
└── workflows/
    ├── ci-frontend.yml
    ├── ci-backend.yml
    └── cd.yml
```

## 8.3. Frontend CI

Nên chạy:

- `npm ci`
- `npm run lint`
- `npm run build`

Nếu có typecheck riêng:

- `npm run typecheck`

## 8.4. Backend CI

Nên chạy:

- install dependencies
- `pytest`
- import/migration checks
- lint nếu có

Ví dụ các bước:

- setup Python
- install `requirements.txt`
- run tests
- verify Alembic migration state

## 8.5. CD workflow

Trigger khi merge vào `main`.

CD nên làm:

- build frontend
- build backend container
- push artifact/image
- deploy frontend
- deploy backend

## 8.6. Secrets cần có trên GitHub

- `DATABASE_URL`
- `OPENAI_API_KEY`
- `JWT_SECRET`
- deploy credentials
- cloud credentials nếu deploy AWS

## 9. Tích hợp với GitHub

## 9.1. Repo settings nên có

- branch protection cho `main`
- required status checks
- pull request review bắt buộc
- secret management trong GitHub Actions

## 9.2. Files nên có

- `.github/workflows/*`
- `.gitignore`
- `README.md`
- `AGENTS.md`
- PR template nếu cần

## 9.3. Branch strategy

Khuyến nghị:

- `main`: branch stable
- feature branch theo task:
  - `feat/catalog-import`
  - `feat/readiness-ui`
  - `feat/sensitivity-service`

## 10. Pull request flow

Theo `AGENTS.md`, trước khi làm PR phải đảm bảo hook logging đã được setup:

```bash
bash scripts/setup_hooks.sh
```

## 10.1. Flow chuẩn

1. Tạo branch mới

```bash
git checkout -b feat/catalog-import
```

2. Code và test local

3. Push branch

```bash
git push origin feat/catalog-import
```

4. Tạo Pull Request

PR description nên theo format:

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

## 10.2. Reviewer nên check gì

- contract FE/BE có lệch không
- migration có ổn không
- AI output có validation không
- readiness có đúng là first-class feature không
- route/page có chứa business logic không
- UI có loading/error/empty state không

## 11. Checklist setup ban đầu

## Frontend

- [ ] tạo app Next.js
- [ ] cài Tailwind
- [ ] cài shadcn/ui
- [ ] cài React Query
- [ ] tạo route skeleton
- [ ] tạo API client

## Backend

- [ ] tạo FastAPI app
- [ ] tạo virtualenv
- [ ] cài dependencies
- [ ] setup config
- [ ] setup DB session
- [ ] setup Alembic
- [ ] tạo migration đầu tiên

## Database

- [ ] tạo `docker-compose.yml`
- [ ] chạy PostgreSQL local
- [ ] test kết nối DB
- [ ] migrate schema

## GitHub / CI-CD

- [ ] tạo workflows
- [ ] thêm secrets
- [ ] bật branch protection
- [ ] test CI trên một PR thử

## 12. Kết luận

Setup source codebase đúng ngay từ đầu sẽ quyết định tốc độ triển khai của cả dự án.

Với AI20K-153, thứ cần giữ rất rõ là:

- `frontend/` và `backend/` tách riêng
- DB setup sớm bằng Docker + Alembic
- AI output có schema và validation
- `AI-readiness` là module lõi từ DB đến UI
- CI/CD được dựng sớm, không để dồn vào cuối

Nếu team làm đúng guide này, codebase sẽ đủ sạch để:

- phát triển song song
- tích hợp AI có kiểm soát
- review dễ
- deploy sớm
- demo ổn định
