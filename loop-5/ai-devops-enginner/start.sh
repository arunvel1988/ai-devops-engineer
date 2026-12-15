#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ -f .env ]] || { echo "Missing .env. Run ./setup.sh"; exit 1; }
docker-compose config --quiet
echo "Starting Universal AI DevOps Engineer (API + dedicated AI worker)..."
docker-compose up -d --build
echo
docker-compose ps
cat <<'EOF'

Dashboard:    http://localhost:8000
AI Projects:  http://localhost:8000/projects
n8n:          http://localhost:5678
Prometheus:   http://localhost:9090
Alertmanager: http://localhost:9093
Demo app:     http://localhost:8088

Next run ./import-n8n-workflow.sh, then activate both workflows in n8n.
EOF
