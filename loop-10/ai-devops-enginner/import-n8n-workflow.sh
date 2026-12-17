#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
exec ./n8n-workflow.sh
