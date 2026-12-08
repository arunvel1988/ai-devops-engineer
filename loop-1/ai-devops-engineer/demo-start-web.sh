#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose start demo-web
echo "demo-web started. Check http://localhost:8088"
echo "Wait for Prometheus to observe a successful probe and send the resolved notification."
