#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose --profile cpu-test up -d cpu-demo
echo "Started uade-cpu-demo with a 0.50 CPU limit."
echo "Wait about 90-150 seconds for ContainerHighCPU to fire."
echo "Watch: http://localhost:9090/alerts and http://localhost:8000"
