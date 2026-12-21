#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose --profile mem-test stop mem-demo 2>/dev/null || true
echo "Stopped uade-direct-mem-demo. ContainerHighMemory should resolve shortly."
