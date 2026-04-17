#!/bin/bash
set -e

echo "=== AI20K-153 Deployment ==="

# Check .env.production exists
if [ ! -f .env.production ]; then
    echo "ERROR: .env.production not found. Copy from .env.production.example and fill in values."
    exit 1
fi

# Export env vars for docker compose
export $(grep -v '^#' .env.production | xargs)

echo "[1/4] Pulling latest code..."
git pull origin main

echo "[2/4] Building and starting services..."
docker compose -f docker-compose.prod.yml up -d --build

echo "[3/4] Running database migrations..."
sleep 5  # wait for db to be ready
docker compose -f docker-compose.prod.yml exec -T backend alembic upgrade head

echo "[4/4] Seeding data..."
docker compose -f docker-compose.prod.yml exec -T backend python scripts/seed.py

echo ""
echo "=== Deployment complete ==="
echo "Health check: curl http://localhost/health"
echo "Swagger UI:   http://localhost/docs"
echo "API:          http://localhost/api/v1/"
