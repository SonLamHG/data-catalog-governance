# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AI-powered Data Catalog & Governance Platform (AI20K-153) for e-commerce datasets. FastAPI backend with PostgreSQL, AI services for metadata enrichment/sensitivity classification/readiness assessment, and RBAC-based access control.

## Commands

### Database (prerequisite)
```bash
docker-compose up -d          # Start PostgreSQL 16 on port 5433
```

### Backend
```bash
cd backend
pip install -r requirements.txt
alembic upgrade head           # Run database migrations
python scripts/seed.py         # Seed sample data (datasets, columns, users)
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Testing
```bash
cd backend
pytest                         # Run all tests
pytest tests/test_foo.py       # Run single test file
pytest -k "test_name"          # Run specific test
```

### Agent CLI (separate from backend)
```bash
pip install -r requirements.txt   # Root requirements.txt
python -m src.agent
```

### API Docs
Swagger UI at http://localhost:8000/docs after starting the backend.

## Architecture

### Backend (`backend/app/`)

Layered architecture: **Routes -> Services -> Repositories -> Models**

- **`api/routes/`** — FastAPI routers, all under `/api/v1`. Endpoints: auth, datasets, search, ai, dashboard, violations, readiness
- **`services/`** — Business logic: enrichment, classification, readiness assessment (5-tier scoring), lineage tracking, audit logging, policy enforcement
- **`repositories/`** — SQLAlchemy query layer (dataset_repo, lineage_repo, readiness_repo)
- **`models/`** — SQLAlchemy ORM: datasets, users/roles, sensitivity_classifications, readiness_assessments, lineage_edges, policy_violations, operations (audit)
- **`schemas/`** — Pydantic v2 request/response schemas with enums
- **`core/config.py`** — Settings via pydantic-settings from `.env`
- **`core/database.py`** — SQLAlchemy async engine + session factory
- **`core/security.py`** — JWT (HS256, 24h expiry) + bcrypt password hashing
- **`api/deps.py`** — Dependency injection: `get_db`, `get_current_user`, `require_role()`
- **`ai/clients/openai_client.py`** — OpenAI API wrapper for AI services

### Agent CLI (`src/`)

Standalone agentic loop supporting both Claude and OpenAI APIs. Model auto-detected from `DEFAULT_MODEL` env var (prefix `claude-` vs `gpt-`/`o1`/`o3`/`o4`). Tools: search_web, calculate, fetch_url.

### Database

PostgreSQL 16 via docker-compose, mapped to port **5433** (not default 5432). Connection string: `postgresql+psycopg://postgres:postgres@localhost:5433/ai20k`. Migrations managed by Alembic in `backend/alembic/`.

### Authentication & RBAC

All protected endpoints use `require_role("admin", "data_steward")` or similar from `api/deps.py`. Three roles: admin, data_steward, viewer. JWT bearer tokens via Authorization header.

## AI Logging (mandatory)

Prompts are automatically logged via hooks configured in `.claude/settings.json`. Logs go to `.ai-log/session.jsonl` and submit on `git push`. Run `bash scripts/setup_hooks.sh` once before creating PRs. Never commit `.ai-log/*.jsonl` files.

## PR Requirements

- Title: short description
- Body must include summary of changes and list of changed files
- Ensure `bash scripts/setup_hooks.sh` has been run before creating PRs
