#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ -f .env ]] || { echo "Run ./setup.sh first"; exit 1; }
KEY="$(awk -F= '$1=="DASHBOARD_ACCESS_KEY" {sub(/^[^=]*=/,""); print; exit}' .env)"
[[ -n "$KEY" ]] || { echo "DASHBOARD_ACCESS_KEY is missing"; exit 1; }
curl -fsS -X POST http://localhost:8000/api/tickets \
  -H "X-Dashboard-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"title":"Investigate Linux SSH authentication failures","type":"task","priority":"high","area":"Linux & Systems","project":"Linux Operations","assignee":"Operator","description":"Demo task: investigate intermittent SSH authentication failures. Review auth logs, sshd configuration, PAM, DNS and recent changes. Add actual journalctl/auth.log output here for a grounded analysis.","run_ai":true,"created_by":"Operator"}'
echo
echo "Demo ticket created. Open http://localhost:8000, open the ticket, then use Build / Generate Deliverable to create a Bash script or another implementation."
