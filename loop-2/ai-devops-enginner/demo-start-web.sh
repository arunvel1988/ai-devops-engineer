#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose start demo-web
echo "demo-web started. Prometheus should send a resolved notification after the probe succeeds."
