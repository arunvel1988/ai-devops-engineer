#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

[[ -f .env ]] || { echo "Missing .env. Run ./setup.sh first."; exit 1; }

echo "Rebuilding config images with readable in-image configuration files..."
docker compose build prometheus alertmanager blackbox-exporter n8n

echo "Re-running the n8n data-volume ownership initializer..."
docker compose rm -sf n8n-data-permissions >/dev/null 2>&1 || true
docker compose up -d n8n-data-permissions

echo "Starting/recreating services..."
docker compose up -d --force-recreate prometheus alertmanager blackbox-exporter n8n

echo "Done. Inspect with: docker compose ps && docker compose logs --tail=80 prometheus n8n"
