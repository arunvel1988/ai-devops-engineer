#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
SERVICE="${1:-agent}"
docker compose logs -f --tail=100 "$SERVICE"
