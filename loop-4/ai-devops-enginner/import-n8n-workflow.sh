#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

# Ensure n8n is running and its persistent data volume has been initialized.
docker-compose up -d n8n-data-permissions n8n

echo "Importing workflows as the unprivileged n8n node user..."
docker-compose exec -u node -T n8n n8n import:workflow --input=/workflows/uade-human-approval.json
docker-compose exec -u node -T n8n n8n import:workflow --input=/workflows/uade-investigation-event-audit.json
cat <<'EOF2'

Imported workflows. Open http://YOUR_VM_IP:5678 and:
1. Open "UADE - Human Approval to Guardrailed Remediation" and activate it.
2. Open "UADE - Incident Event Audit" and activate it.
3. Confirm the webhook paths are uade-approval and uade-event.
EOF2
