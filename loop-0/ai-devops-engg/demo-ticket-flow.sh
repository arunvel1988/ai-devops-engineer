#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "This script triggers the real monitored failure."
echo "Stopping demo-web; it does not call the Plane API or agent directly."
./demo-stop-web.sh
