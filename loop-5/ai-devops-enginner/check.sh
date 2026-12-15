#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
command -v docker >/dev/null || { echo "Docker Engine is required"; exit 1; }
command -v python3 >/dev/null || { echo "Python 3 is required for source validation"; exit 1; }
command -v curl >/dev/null || { echo "curl is required for n8n health checks and demos"; exit 1; }
command -v docker-compose >/dev/null || { echo "docker-compose is required (the hyphenated Compose command). Install the standalone docker-compose CLI before continuing."; exit 1; }
docker-compose version >/dev/null
[[ -f .env ]] || { echo "Missing .env; run ./setup.sh"; exit 1; }
docker-compose config --quiet
python3 -m compileall -q app
python3 -m json.tool n8n/workflows/uade-human-approval.json >/dev/null
python3 -m json.tool n8n/workflows/uade-investigation-event-audit.json >/dev/null
[[ -f dashboard/projects.html && -f app/project_ai.py ]] || { echo "Missing AI project orchestration files"; exit 1; }
for key in POSTGRES_PASSWORD DASHBOARD_ACCESS_KEY APPROVAL_API_KEY N8N_WEBHOOK_KEY N8N_ENCRYPTION_KEY; do
  value="$(grep -E "^${key}=" .env | tail -n1 | cut -d= -f2- || true)"
  [[ -n "$value" && "$value" != GENERATED_BY_SETUP && "$value" != CHANGE_THIS* ]] || { echo "Invalid or missing $key"; exit 1; }
done
if grep -q '^GROQ_API_KEY=PASTE_' .env || ! grep -q '^GROQ_API_KEY=.' .env; then echo "WARNING: GROQ_API_KEY is not configured; incidents will receive a fallback diagnosis."; fi
echo "Preflight passed. docker-compose config and required secrets are valid."
echo "Dedicated AI worker, read-only Groq tools, project orchestration, six AI employees, artifacts and incident knowledge are included."
