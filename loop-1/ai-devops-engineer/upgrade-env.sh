#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Created .env from .env.example. Add your actual Groq and Plane values before starting."
fi
cp .env ".env.backup.$(date +%Y%m%d-%H%M%S)"
add_if_missing() {
  local key="$1" value="$2"
  if ! grep -qE "^${key}=" .env; then
    printf '\n%s=%s\n' "$key" "$value" >> .env
    echo "Added $key"
  elif grep -qE "^${key}=(CHANGE_THIS|PASTE_)" .env; then
    sed -i "s|^${key}=.*|${key}=${value}|" .env
    echo "Replaced placeholder for $key"
  else
    echo "Kept existing $key"
  fi
}
add_if_missing APPROVAL_API_KEY "$(openssl rand -hex 32)"
add_if_missing DASHBOARD_ACCESS_KEY "$(openssl rand -hex 32)"
add_if_missing N8N_WEBHOOK_KEY "$(openssl rand -hex 32)"
add_if_missing N8N_APPROVAL_WEBHOOK_URL "http://n8n:5678/webhook/uade-approval"
add_if_missing N8N_EVENT_WEBHOOK_URL "http://n8n:5678/webhook/uade-event"
add_if_missing PROMETHEUS_URL "http://prometheus:9090"
add_if_missing PLANE_DONE_STATE "Done"
add_if_missing AUTO_CLOSE_VERIFIED "true"
# The previous package defaulted this setting to false. Enable the requested
# full lifecycle by default when upgrading that old default; operators can
# explicitly switch it back off afterwards if they choose.
if grep -qE '^AUTO_CLOSE_VERIFIED=false$' .env; then
  sed -i 's/^AUTO_CLOSE_VERIFIED=false$/AUTO_CLOSE_VERIFIED=true/' .env
  echo "Enabled AUTO_CLOSE_VERIFIED=true so verified incidents close in Plane."
fi
add_if_missing N8N_ENCRYPTION_KEY "$(openssl rand -hex 32)"
add_if_missing N8N_HOST "localhost"
add_if_missing GENERIC_TIMEZONE "Asia/Kolkata"
echo
echo "Environment updated safely. Existing Plane/Groq values were preserved."
echo "View new secrets with: grep -E '^(DASHBOARD_ACCESS_KEY|N8N_WEBHOOK_KEY|N8N_ENCRYPTION_KEY)=' .env"
echo "Keep .env private; do not paste secrets into chat or commit them to Git."
