#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose exec -T n8n n8n import:workflow --input=/workflows/uade-human-approval.json
docker compose exec -T n8n n8n import:workflow --input=/workflows/uade-investigation-event-audit.json
echo
echo "Workflow imported. Open http://YOUR_VM_IP:5678, open both workflows and confirm they are Active."
