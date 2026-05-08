# Production Deployment — AI20K-153

Kiến trúc 5 container, chạy sau 1 nginx reverse proxy.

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
       ┌───────┴────────┐
       ▼                ▼
   ┌────────┐      ┌──────────┐
   │   db   │      │warehouse │  (Phase 6 demo data —
   │ :5432  │      │  :5432   │   separate cluster, sample
   │catalog │      │  ecom.*  │   e-commerce data)
   └────────┘      └──────────┘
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
| `POSTGRES_PASSWORD` | Catalog DB. Mạnh, 24+ ký tự. `openssl rand -base64 32` |
| `JWT_SECRET` | 64+ hex. `openssl rand -hex 32` |
| `WAREHOUSE_PG_PASSWORD` | Warehouse PG admin (Phase 6). Khác `POSTGRES_PASSWORD` để tách blast radius |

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
| `WH_READER_PASSWORD` | Read-only role catalog dùng để query warehouse. Default `demo_pw` (đổi thực sự cho prod) |

## Demo warehouse — kết nối DSN

Phase 6 connector showcase. Warehouse là Postgres riêng, chứa sample data
e-commerce (50k orders, 50k customers, 16k products, …). Catalog kết nối qua
`dataset_source_connections.dsn_ref` với DSN dạng read-only:

```
postgresql+psycopg://wh_reader:<WH_READER_PASSWORD>@warehouse:5432/warehouse
```

### Khi nào dùng DSN này

1. **Tự động**: `seed_warehouse.py` chạy 1 lần lúc deploy → register 9 dataset
   với DSN này (resolve qua `WAREHOUSE_READONLY_URL` env vào `dataset_source_connections.dsn_ref`)
2. **Thủ công ở UI**: vào `/connect` wizard → paste DSN này vào field DSN +
   bất kỳ table name nào trong schema `ecom` (vd: `ecom.customers`,
   `ecom.orders`) → Test → Register

### Hostname gotcha

| Context | DSN dùng |
|---------|----------|
| **Trong Docker network** (backend container → warehouse container) | `warehouse:5432` ← service name |
| **Từ host machine** (dev test, psql client trên laptop) | `localhost:5434` ← host port mapping |

`localhost:5434` chỉ hoạt động ở dev profile (`docker-compose --profile=warehouse up`)
khi container expose port. Trong prod compose, port không expose ra host →
backend BẮT BUỘC dùng service name `warehouse:5432`.

### Tables có thể truy cập (schema `ecom`)

```
ecom.customers          50,000 rows  (PK: customer_id, freshness: updated_at)
ecom.orders             50,000 rows  (PK: order_id, freshness: updated_at)
ecom.order_items        ~52,000 rows (composite PK: order_id + order_item_id)
ecom.payments           ~52,000 rows (composite PK)
ecom.reviews            ~30,000 rows
ecom.products           16,000 rows
ecom.geolocation        50,000 rows
ecom.sellers            1,500 rows
ecom.product_categories 10 rows
```

### Default credentials

```
user:     wh_reader
password: ${WH_READER_PASSWORD}    # default: demo_pw (env override)
host:     warehouse                # service name in Docker network
host:     localhost                # from host machine (dev only)
port:     5432 (Docker) | 5434 (host mapping)
database: warehouse
schema:   ecom
```

**Bảo mật**: `wh_reader` chỉ có quyền `SELECT` trên schema `ecom`. Nếu DSN
leak, attacker không thể write/delete data warehouse + không thể truy cập
catalog DB (cluster khác, cred khác). Provision qua `seed_warehouse.py`.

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
