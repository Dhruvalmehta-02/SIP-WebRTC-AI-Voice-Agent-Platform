#!/usr/bin/env bash
set -euo pipefail

echo "=== SIP AI Voice Agent — Setup ==="

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env — set GROQ_API_KEY before starting"
fi

echo "Starting Docker services..."
docker compose up -d --build

echo "Waiting for backend..."
sleep 15

echo "Running Alembic migrations..."
docker compose exec backend alembic upgrade head

echo ""
echo "=== Ready ==="
echo "  Frontend:  http://localhost:3000"
echo "  Backend:   http://localhost:8000/docs"
echo "  Nginx:     http://localhost"
echo "  SIP:       localhost:5060 (user: softphone1 / secret123, dial 100)"
