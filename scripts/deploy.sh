#!/usr/bin/env bash
set -euo pipefail

# =======================================================================
# AI20K-153 Production Deployment
# =======================================================================
# Usage:
#   ./scripts/deploy.sh           — restart services, chỉ rebuild khi backend/
#                                   hoặc frontend/ có thay đổi (auto-detect
#                                   qua git diff).
#   ./scripts/deploy.sh --build   — force full rebuild (dùng sau khi bump
#                                   dependency hoặc base image).
#
# Idempotent — seed chỉ chạy lần đầu (khi datasets table trống).
# Chờ healthcheck thay vì sleep cứng.
# =======================================================================

cd "$(dirname "$0")/.."

# BuildKit + cache mounts cho pip / npm / .next/cache. Compose v2 đã bật
# Buildx mặc định, nhưng set explicit để tương thích host cũ hơn.
export DOCKER_BUILDKIT=1
export COMPOSE_DOCKER_CLI_BUILD=1

# ---------- Parse args ----------
FORCE_BUILD=0
for arg in "$@"; do
    case "$arg" in
        --build|-b) FORCE_BUILD=1 ;;
        -h|--help)
            sed -n '4,14p' "$0"
            exit 0
            ;;
        *) echo "Unknown arg: $arg (use --help)" >&2; exit 1 ;;
    esac
done

echo "=== AI20K-153 Deployment ==="

# ---------- Pre-flight checks ----------
if [ ! -f .env.production ]; then
    echo "ERROR: .env.production not found."
    echo "  cp .env.production.example .env.production && edit values"
    exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
    echo "ERROR: docker not installed"
    exit 1
fi

# Load env. set -a/+a để auto-export mọi biến trong file
set -a
# shellcheck disable=SC1091
. .env.production
set +a

SKIP_GIT_PULL="${SKIP_GIT_PULL:-0}"
SKIP_SEED="${SKIP_SEED:-0}"
COMPOSE_FILE="docker-compose.prod.yml"

dc() { docker compose -f "$COMPOSE_FILE" "$@"; }

# ---------- [1/6] Pull code ----------
if [ "$SKIP_GIT_PULL" != "1" ]; then
    echo "[1/6] Pulling latest code..."
    OLD_HEAD=$(git rev-parse HEAD)
    git pull origin main
    NEW_HEAD=$(git rev-parse HEAD)

    # Auto-detect rebuild: chỉ build lại nếu backend/ hoặc frontend/ đổi.
    # Bỏ qua nếu user đã pass --build (luôn rebuild) hoặc HEAD không đổi.
    if [ "$FORCE_BUILD" = "0" ] && [ "$OLD_HEAD" != "$NEW_HEAD" ]; then
        if git diff --name-only "$OLD_HEAD" "$NEW_HEAD" | grep -qE '^(backend/|frontend/)'; then
            echo "  → backend/ hoặc frontend/ thay đổi → sẽ rebuild image"
            FORCE_BUILD=1
        else
            echo "  → không có thay đổi trong backend/ hoặc frontend/ → skip rebuild"
        fi
    fi
else
    echo "[1/6] Skipping git pull (SKIP_GIT_PULL=1)"
fi

# ---------- [2/6] Build & start ----------
if [ "$FORCE_BUILD" = "1" ]; then
    echo "[2/6] Building & starting services (with --build)..."
    dc up -d --build --remove-orphans
else
    echo "[2/6] Starting services (no rebuild — pass --build để force)..."
    dc up -d --remove-orphans
fi

# ---------- [3/6] Wait for healthchecks (parallel) ----------
echo "[3/6] Waiting for services to become healthy..."
MAX_WAIT=120
SERVICES=(db warehouse backend frontend)

check_health() {
    local svc="$1"
    local waited=0
    local status=""
    while [ "$waited" -lt "$MAX_WAIT" ]; do
        status=$(dc ps --format json "$svc" 2>/dev/null | grep -oE '"Health":"[^"]*"' | head -1 | cut -d'"' -f4 || true)
        if [ "$status" = "healthy" ]; then
            printf "  %-10s healthy (%ds)\n" "$svc" "$waited"
            return 0
        fi
        sleep 3
        waited=$((waited + 3))
    done
    printf "  %-10s TIMEOUT after %ds\n" "$svc" "$MAX_WAIT"
    dc logs --tail=50 "$svc" || true
    return 1
}

# Poll cả 3 service song song. Docker-compose tự enforce dependency order
# (backend chờ db healthy, frontend chờ backend healthy) nên việc parallel
# polling không phá thứ tự khởi động — chỉ rút bớt overhead `sleep 3` cộng dồn.
pids=()
for svc in "${SERVICES[@]}"; do
    check_health "$svc" &
    pids+=("$!")
done

failed=0
for pid in "${pids[@]}"; do
    if ! wait "$pid"; then
        failed=1
    fi
done

if [ "$failed" = "1" ]; then
    echo "ERROR: One or more services did not become healthy within ${MAX_WAIT}s"
    exit 1
fi

# ---------- [4/6] Run migrations ----------
echo "[4/6] Running database migrations..."
dc exec -T backend alembic upgrade head

# ---------- [5/6] Seed (idempotent) ----------
if [ "$SKIP_SEED" = "1" ]; then
    echo "[5/6] Skipping seed (SKIP_SEED=1)"
else
    # Step 5a: full demo seed (datasets + users + lineage + mock AI). Heavy —
    # only when DB is empty. seed.py also calls seed_readiness_v2 at the tail.
    count=$(dc exec -T db psql -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-ai20k}" -tAc "SELECT COUNT(*) FROM datasets" 2>/dev/null || echo "0")
    if [ "$count" = "0" ]; then
        echo "[5/6] Seeding empty database (full demo + v2 catalog)..."
        dc exec -T backend python scripts/seed.py
    else
        # Step 5b: DB already has data — readiness v2 catalog may have new
        # measures since last deploy. Run idempotent v2-only seed.
        echo "[5/6] DB has $count datasets — running idempotent v2 catalog seed..."
        dc exec -T backend python scripts/seed_readiness_v2.py
    fi

    # Step 5c: Demo warehouse (Phase 6 connector showcase). Seed only when
    # ecom.customers is empty/missing — synthesize 50k orders + register 9
    # dataset_source_connections in catalog. Idempotent: re-running drops +
    # recreates the schema cleanly.
    wh_count=$(dc exec -T warehouse psql -U postgres -d warehouse -tAc "SELECT COUNT(*) FROM ecom.customers" 2>/dev/null | tr -d '[:space:]' || echo "0")
    if [ -z "$wh_count" ] || [ "$wh_count" = "0" ]; then
        echo "[5/6] Warehouse empty — seeding e-commerce demo data..."
        dc exec -T backend python -m scripts.seed_warehouse --volume 50000
    else
        echo "[5/6] Warehouse has $wh_count customers — skipping warehouse seed"
    fi
fi

# ---------- [6/6] Reload nginx (pick up nginx.conf changes) ----------
# Nginx image không được build lại; volume mount live nhưng nginx process
# đã load config vào memory → cần reload để áp dụng thay đổi.
echo "[6/6] Reloading nginx configuration..."
if dc exec -T nginx nginx -t 2>&1 | grep -q "syntax is ok"; then
    dc exec -T nginx nginx -s reload
    echo "  ✓ nginx reloaded (zero-downtime)"
else
    echo "  ✗ nginx config invalid:"
    dc exec -T nginx nginx -t
    echo "  Fix nginx/nginx.conf rồi re-run deploy."
    exit 1
fi

# ---------- Summary ----------
echo ""
echo "=== Deployment complete ==="
echo ""
dc ps
echo ""
HTTP_PORT="${HTTP_PORT:-80}"
HOST="http://localhost${HTTP_PORT:+:$HTTP_PORT}"
if [ "$HTTP_PORT" = "80" ]; then HOST="http://localhost"; fi
echo "Frontend:     $HOST/"
echo "Swagger UI:   $HOST/docs"
echo "API:          $HOST/api/v1/"
echo "Health check: $HOST/health"
