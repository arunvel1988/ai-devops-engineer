#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose down
if [[ -f plane/plane-app/docker-compose.yaml ]]; then
  docker compose -f plane/plane-app/docker-compose.yaml --env-file plane/plane-app/plane.env down
fi
echo "Stopped Compose stacks. Persistent named volumes were retained."
