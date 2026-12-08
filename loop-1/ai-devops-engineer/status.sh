#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "=== UADE application stack ==="
docker compose ps
if [[ -f plane/plane-app/docker-compose.yaml ]]; then
  echo
  echo "=== Plane Community Edition stack ==="
  docker compose -f plane/plane-app/docker-compose.yaml --env-file plane/plane-app/plane.env ps
else
  echo "Plane has not been bootstrapped yet."
fi
