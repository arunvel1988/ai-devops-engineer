#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ $# -lt 2 ]]; then
  echo "Usage: $0 approve|reject PLANE_IDENTIFIER"
  exit 1
fi
if [[ ! -f .env ]]; then echo "Missing .env"; exit 1; fi
set -a
source .env
set +a
: "${DASHBOARD_ACCESS_KEY:?Set DASHBOARD_ACCESS_KEY in .env}"
ACTION="$1"
IDENTIFIER="$2"
if [[ "$ACTION" == "approve" ]]; then
  curl -fsS -X POST "http://localhost:8000/api/dashboard/approval" \
    -H "Content-Type: application/json" \
    -H "X-Dashboard-Key: ${DASHBOARD_ACCESS_KEY}" \
    -d "{\"identifier\":\"${IDENTIFIER}\",\"action\":\"approve\",\"container_name\":\"demo-web\"}"
elif [[ "$ACTION" == "reject" ]]; then
  curl -fsS -X POST "http://localhost:8000/api/dashboard/approval" \
    -H "Content-Type: application/json" \
    -H "X-Dashboard-Key: ${DASHBOARD_ACCESS_KEY}" \
    -d "{\"identifier\":\"${IDENTIFIER}\",\"action\":\"reject\"}"
else
  echo "Action must be approve or reject"
  exit 1
fi
echo
