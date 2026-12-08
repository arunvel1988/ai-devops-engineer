#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "=== Prerequisites ==="
command -v docker >/dev/null
docker compose version
[[ -f .env ]] || { echo "Missing .env. Run ./setup.sh"; exit 1; }
[[ -f plane/plane-app/docker-compose.yaml ]] || { echo "Plane not installed. Run ./plane/bootstrap.sh"; exit 1; }
echo
echo "=== Compose configuration ==="
docker compose config --quiet
docker compose -f plane/plane-app/docker-compose.yaml --env-file plane/plane-app/plane.env config --quiet
echo "Compose configuration is valid."
echo
echo "=== Required environment values ==="
for key in GROQ_API_KEY PLANE_API_KEY PLANE_WORKSPACE_SLUG PLANE_PROJECT_ID PLANE_ASSIGNEE_EMAIL; do
  value="$(grep -E "^${key}=" .env | tail -n1 | cut -d= -f2- || true)"
  if [[ -z "$value" || "$value" == PASTE_* || "$value" == your-* || "$value" == ai-devops@example.local ]]; then
    echo "MISSING/PLACEHOLDER: $key"
  else
    echo "SET: $key"
  fi
done
echo
echo "Preflight complete. If any required Plane/Groq value is missing, update .env before ./start.sh."
