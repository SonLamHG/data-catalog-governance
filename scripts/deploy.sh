#!/usr/bin/env bash
set -euo pipefail

# =======================================================================
# AI20K-153 Production Deployment
# =======================================================================
# Idempotent — seed chỉ chạy lần đầu (khi datasets table trống)
# Chờ healthcheck thay vì sleep cứng
# =======================================================================

cd "$(dirname "$0")/.."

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

# ---------- [1/5] Pull code ----------
if [ "$SKIP_GIT_PULL" != "1" ]; then
    echo "[1/5] Pulling latest code..."
    git pull origin main
else
    echo "[1/5] Skipping git pull (SKIP_GIT_PULL=1)"
fi

# ---------- [2/5] Build & start ----------
echo "[2/5] Building and starting services..."
dc up -d --build --remove-orphans

# ---------- [3/5] Wait for healthchecks ----------
echo "[3/5] Waiting for services to become healthy..."
MAX_WAIT=120
SERVICES=(db backend frontend)
for svc in "${SERVICES[@]}"; do
    printf "  %-10s " "$svc"
    waited=0
    while [ $waited -lt $MAX_WAIT ]; do
        status=$(dc ps --format json "$svc" 2>/dev/null | grep -oE '"Health":"[^"]*"' | head -1 | cut -d'"' -f4 || true)
        if [ "$status" = "healthy" ]; then
            echo "healthy (${waited}s)"
            break
        fi
        sleep 3
        waited=$((waited + 3))
        printf "."
    done
    if [ "$status" != "healthy" ]; then
        echo " TIMEOUT"
        echo "ERROR: $svc did not become healthy within ${MAX_WAIT}s"
        dc logs --tail=50 "$svc"
        exit 1
    fi
done

# ---------- [4/5] Run migrations ----------
echo "[4/5] Running database migrations..."
dc exec -T backend alembic upgrade head

# ---------- [5/5] Seed (idempotent) ----------
if [ "$SKIP_SEED" = "1" ]; then
    echo "[5/5] Skipping seed (SKIP_SEED=1)"
else
    # Check if datasets table is empty
    count=$(dc exec -T db psql -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-ai20k}" -tAc "SELECT COUNT(*) FROM datasets" 2>/dev/null || echo "0")
    if [ "$count" = "0" ]; then
        echo "[5/5] Seeding empty database..."
        dc exec -T backend python scripts/seed.py
    else
        echo "[5/5] DB already has $count datasets — skipping seed"
    fi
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
