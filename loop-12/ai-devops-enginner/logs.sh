#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
service="${1:-agent}"
docker compose logs --tail 150 -f "$service"
