#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -f .env ]]; then
  echo "Missing .env. Run: cp .env.example .env && nano .env"
  exit 1
fi
if [[ ! -f plane/plane-app/docker-compose.yaml || ! -f plane/plane-app/plane.env ]]; then
  echo "Plane Community Edition has not been bootstrapped."
  echo "Run: ./plane/bootstrap.sh"
  exit 1
fi

echo "[1/2] Starting Plane Community Edition (official Docker Compose stack)..."
docker compose -f plane/plane-app/docker-compose.yaml --env-file plane/plane-app/plane.env up -d

echo "[2/2] Starting monitoring, Plane relay, AI worker, n8n and demo app..."
docker compose up -d --build

echo
echo "Stack started. Check with: docker compose ps"
echo "Dashboard:    http://localhost:8000"
echo "n8n:          http://localhost:5678"
echo "demo-web:     http://localhost:8088"
echo "Prometheus:   http://localhost:9090"
echo "Alertmanager: http://localhost:9093"
echo "Plane:        see WEB_URL in plane/plane-app/plane.env"
