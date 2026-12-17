#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose down
echo "Stopped UADE containers. Named volumes were preserved (no -v used)."
