#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker-compose exec -T n8n n8n import:workflow --input=/workflows/uade-human-approval.json
docker-compose exec -T n8n n8n import:workflow --input=/workflows/uade-investigation-event-audit.json
cat <<'EOF'

Imported workflows. Open http://YOUR_VM_IP:5678 and:
1. Open "UADE - Human Approval to Guardrailed Remediation" and activate it.
2. Open "UADE - Incident Event Audit" and activate it.
3. Confirm the webhook paths are uade-approval and uade-event.
EOF
