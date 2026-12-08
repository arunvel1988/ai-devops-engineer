#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose down
echo "Stopped UADE containers. Named volumes were preserved (no -v used)."
echo "If you still have the old Plane stack running, stop it separately from its old plane/plane-app directory."
