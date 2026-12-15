#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker-compose stop uade-cpu-demo 2>/dev/null || true
echo "Stopped uade-cpu-demo. Prometheus should resolve ContainerHighCPU shortly."
