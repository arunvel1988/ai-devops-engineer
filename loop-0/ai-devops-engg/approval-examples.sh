#!/usr/bin/env bash
set -euo pipefail
if [[ $# -lt 2 ]]; then
  echo "Usage: $0 approve|reject PLANE_IDENTIFIER"
  exit 1
fi
ACTION="$1"
IDENTIFIER="$2"
: "${APPROVAL_API_KEY:?Export APPROVAL_API_KEY from your .env first}"
if [[ "$ACTION" == "approve" ]]; then
  curl -fsS -X POST "http://localhost:8000/approvals/${IDENTIFIER}/approve" \
    -H "Content-Type: application/json" \
    -H "X-Approval-Key: ${APPROVAL_API_KEY}" \
    -d '{"action":"restart_container","container_name":"demo-web"}'
elif [[ "$ACTION" == "reject" ]]; then
  curl -fsS -X POST "http://localhost:8000/approvals/${IDENTIFIER}/reject" \
    -H "Content-Type: application/json" \
    -H "X-Approval-Key: ${APPROVAL_API_KEY}" \
    -d '{}'
else
  echo "Action must be approve or reject"
  exit 1
fi
echo
