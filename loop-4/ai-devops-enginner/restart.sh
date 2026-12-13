#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
docker-compose up -d --build --force-recreate agent worker alertmanager prometheus n8n
docker-compose ps
