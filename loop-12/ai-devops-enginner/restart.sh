#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
# Use the canonical launcher so PostgreSQL credentials are reconciled before
# the API and worker are recreated.
exec ./start.sh
