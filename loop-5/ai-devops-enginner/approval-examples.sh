#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
KEY="$(grep '^DASHBOARD_ACCESS_KEY=' .env | cut -d= -f2-)"
curl -sS http://localhost:8000/api/dashboard/overview -H "X-Dashboard-Key: $KEY" | python3 -m json.tool
