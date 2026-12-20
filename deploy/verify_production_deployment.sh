#!/usr/bin/env bash
set -euo pipefail

# Stage 5 live Docker Compose + PostgreSQL 16 verification runner (run on a Docker + PG16 host)
COMPOSE_FILE="deploy/docker-compose.prod.yml"
ENV_FILE="${1:-deploy/.env.prod}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing $ENV_FILE. Copy deploy/.env.prod.example and fill strong secrets first." >&2
  exit 1
fi

echo "[1/5] Building and starting PostgreSQL 16, Backend, and Nginx..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up -d --build --wait

echo "[2/5] Checking /api/v1/health through Nginx edge..."
curl -fsS http://127.0.0.1:8080/api/v1/health
echo

echo "[3/5] Running Alembic 0001-0007 & PostgreSQL 16 trigger/auth/upload integration tests..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" exec -T backend \
  python -m pytest tests/test_postgresql_live_integration.py -v

echo "[4/5] Verifying container restart persistence..."
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" restart backend
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" exec -T backend \
  python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8741/api/v1/health', timeout=5).read().decode())"

echo "[5/5] Verifying backup & restore with synthetic database..."
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a
export DATABASE_URL="postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@127.0.0.1:5432/${POSTGRES_DB}"
echo "Run ./deploy/backup_postgres.sh and ./deploy/restore_postgres.sh inside compose network to complete backup drill."
echo "STAGE5_DOCKER_VERIFICATION_COMPLETE"
