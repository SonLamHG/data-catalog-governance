# Production Deployment — AI20K-153

Kiến trúc 4 container, chạy sau 1 nginx reverse proxy.

```
                 [Internet]
                     │
                     ▼
               ┌──────────┐
               │  nginx   │  :80 (hoặc :HTTP_PORT)
               └─┬─────┬──┘
      /api/*,    │     │    /*, /_next/*
      /docs,     │     │
      /health    ▼     ▼
           ┌────────┐ ┌──────────┐
           │backend │ │ frontend │
           │ :8000  │ │  :3000   │
           └───┬────┘ └──────────┘
               │
               ▼
           ┌────────┐
           │   db   │  (postgres:16, volume persistent)
           │ :5432  │
           └────────┘
```

## Files

| File | Vai trò |
|------|---------|
| `docker-compose.prod.yml` | Compose cho 4 service với healthcheck + depends_on chain |
| `backend/Dockerfile` | Python 3.12-slim, uvicorn 2 workers |
| `frontend/Dockerfile` | Multi-stage Node 22-alpine, Next.js standalone output, non-root user |
| `nginx/nginx.conf` | Route `/api` + `/docs` + `/health` → backend, còn lại → frontend |
| `.env.production.example` | Template env — copy sang `.env.production` và fill values |
| `scripts/deploy.sh` | Script idempotent: pull → build → wait healthy → migrate → seed (1 lần) |

## First-time deployment

```bash
# Trên server production:
git clone <repo>
cd A20-App-024
cp .env.production.example .env.production
# Edit .env.production — điền POSTGRES_PASSWORD, JWT_SECRET, OPENAI_API_KEY (optional),
# ALLOWED_ORIGINS (domain thật), HTTP_PORT (80 hoặc custom)
chmod +x scripts/deploy.sh
./scripts/deploy.sh
```

Script sẽ:
1. Pull `main` (skip nếu `SKIP_GIT_PULL=1`)
2. `docker compose up -d --build` — build FE + BE, start 4 service
3. Poll healthcheck của `db`, `backend`, `frontend` — tối đa 120s mỗi service
4. Chạy `alembic upgrade head`
5. Seed data nếu `datasets` table trống (idempotent — skip nếu đã có data)

Sau deploy, kiểm tra:
```bash
curl http://localhost/health                    # {"status":"ok"}
curl http://localhost/api/v1/datasets?page=1    # không auth required cho list
open http://localhost/                          # FE Next.js
open http://localhost/docs                      # Swagger
```

## Cập nhật code (subsequent deploys)

```bash
./scripts/deploy.sh
```

Cùng script xử lý re-deploy: pull code mới → rebuild images → rolling restart. Seed bị skip vì DB đã có data.

## Env vars tham chiếu

### Bắt buộc (script fail nếu thiếu)
| Biến | Ghi chú |
|------|---------|
| `POSTGRES_PASSWORD` | Mạnh, 24+ ký tự. `openssl rand -base64 32` |
| `JWT_SECRET` | 64+ hex. `openssl rand -hex 32` |

### Nên chỉnh cho prod
| Biến | Default | Khuyến nghị prod |
|------|---------|------------------|
| `ALLOWED_ORIGINS` | `*` | Domain thật: `https://catalog.example.com` |
| `DEBUG` | `false` | Giữ `false` |
| `HTTP_PORT` | `80` | `80` nếu không có port conflict |

### Optional
| Biến | Tác dụng |
|------|----------|
| `OPENAI_API_KEY` | Bật readiness hybrid (rules + LLM). Trống → rules-only |
| `NEXT_PUBLIC_API_URL` | Trống nếu FE/BE cùng domain (qua nginx). Điền nếu khác domain |

## Healthchecks

Compose có healthcheck cho `db`, `backend`, `frontend`. `nginx` chỉ start khi `backend` + `frontend` healthy.

Check status bất cứ lúc nào:
```bash
docker compose --env-file .env.production -f docker-compose.prod.yml ps
```

## Logs

```bash
docker compose --env-file .env.production -f docker-compose.prod.yml logs -f              # all
docker compose --env-file .env.production -f docker-compose.prod.yml logs -f backend      # single
```

## Rollback

```bash
git checkout <previous-sha>
./scripts/deploy.sh
```

Volume `postgres_prod_data` persist — data không mất khi rebuild container.

## Backup & restore DB

```bash
# Backup
docker compose --env-file .env.production -f docker-compose.prod.yml exec -T db \
  pg_dump -U postgres ai20k > backup-$(date +%Y%m%d).sql

# Restore
docker compose --env-file .env.production -f docker-compose.prod.yml exec -T db \
  psql -U postgres ai20k < backup-20260418.sql
```

## HTTPS / TLS

Chưa cấu hình trong compose. Các cách triển khai khuyến nghị:
1. **Cloud Load Balancer** (AWS ALB, GCP LB, CloudFlare) — terminate TLS ở LB, nginx giữ plain HTTP
2. **Certbot + Let's Encrypt** — mount cert vào nginx container, mở thêm port 443
3. **Traefik** — thay nginx bằng Traefik với auto-cert

Khi chuyển sang HTTPS:
- Set `ALLOWED_ORIGINS=https://your-domain.com`
- Set `X-Forwarded-Proto: https` header (nginx đã set rồi)
- Cân nhắc chuyển JWT → httpOnly secure cookie (hiện FE dùng localStorage)

## Security hardening TODO (sau MVP)

- [ ] JWT → httpOnly cookie (hiện localStorage → XSS risk)
- [ ] Rate limit trên `/auth/login` (nginx `limit_req` hoặc app-level)
- [ ] Disable `/docs`, `/redoc` trong prod (hoặc auth-protect)
- [ ] Add Content-Security-Policy + other security headers ở nginx
- [ ] Enable `DEBUG=false` đảm bảo không leak stacktraces (đã default false)
- [ ] Scheduled `pg_dump` backup → S3
- [ ] Monitoring: Prometheus metrics endpoint + Grafana
- [ ] Centralized logs: Loki/ELK

## Verify stack đã chạy được locally

Đã verify trong commit đầu:
1. FE Docker build 23s OK
2. FE standalone container hit `/login` → HTTP 200
3. Full stack up healthy: 4/4 container
4. Migration + seed: 12 datasets
5. Nginx proxy: `/health`, `/api/v1/auth/login`, `/dashboard`, `/docs`, `/login` → đều HTTP 200
6. Login qua nginx → JWT valid, list datasets → 12 items, dashboard metrics OK
