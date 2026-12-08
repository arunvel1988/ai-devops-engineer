#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker compose ps
printf '\nAgent health: '
curl -fsS http://localhost:8000/health || true
printf '\n'
