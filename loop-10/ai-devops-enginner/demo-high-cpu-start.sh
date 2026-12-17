#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose --profile cpu-test up -d cpu-demo
echo "Started uade-direct-cpu-demo with a 0.30 CPU-core quota."
echo "ContainerHighCPU fires when usage exceeds 0.24 CPU cores (80% of quota) for 1 minute."
echo "Watch: http://localhost:9090/alerts"
