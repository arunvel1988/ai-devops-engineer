#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose --profile mem-test up -d mem-demo
echo "Started uade-direct-mem-demo (128 MiB limit, ~108 MiB used = ~84%)."
echo "ContainerHighMemory fires when usage stays above 80% of the limit for 1 minute."
echo "Watch: http://localhost:9090/alerts"
