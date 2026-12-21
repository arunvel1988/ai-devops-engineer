#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose --profile cpu-test stop cpu-demo 2>/dev/null || true
echo "Stopped uade-direct-cpu-demo. Prometheus should resolve ContainerHighCPU shortly."
