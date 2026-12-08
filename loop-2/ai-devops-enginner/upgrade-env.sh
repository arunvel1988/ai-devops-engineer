#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -f .env ]]; then echo "No .env found; run ./setup.sh"; exit 1; fi
cp .env ".env.backup.$(date +%Y%m%d%H%M%S)"
./setup.sh
# Old Plane-specific variables may remain in .env but are ignored by this edition.
echo "Environment upgraded. Existing Groq key and generated secrets were preserved."
