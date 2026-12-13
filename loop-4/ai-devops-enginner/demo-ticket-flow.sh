#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
./demo-stop-web.sh
sleep 50
echo "Alertmanager alerts: http://localhost:9093/#/alerts"
echo "Incident dashboard: http://localhost:8000"
echo "Check agent logs: ./logs.sh agent"
