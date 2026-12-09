#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker-compose stop demo-web
echo "demo-web stopped. Wait 45-60 seconds for Prometheus to fire DemoWebDown."
