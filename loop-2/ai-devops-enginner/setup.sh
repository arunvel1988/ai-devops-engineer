#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
random_secret(){ openssl rand -hex 32; }
set_env(){ local key="$1" value="$2"; if grep -qE "^${key}=" .env; then sed -i "s|^${key}=.*|${key}=${value}|" .env; else printf '\n%s=%s\n' "$key" "$value" >> .env; fi; }
if [[ ! -f .env ]]; then cp .env.example .env; fi
for key in POSTGRES_PASSWORD DASHBOARD_ACCESS_KEY APPROVAL_API_KEY N8N_WEBHOOK_KEY N8N_ENCRYPTION_KEY; do
  val="$(grep -E "^${key}=" .env | tail -n1 | cut -d= -f2- || true)"
  if [[ -z "$val" || "$val" == GENERATED_BY_SETUP || "$val" == CHANGE_THIS* ]]; then set_env "$key" "$(random_secret)"; fi
done
set_env N8N_EVENT_WEBHOOK_URL "http://n8n:5678/webhook/uade-event"
set_env N8N_APPROVAL_WEBHOOK_URL "http://n8n:5678/webhook/uade-approval"
set_env AUTO_RESOLVE_VERIFIED "true"
GROQ="$(grep -E '^GROQ_API_KEY=' .env | tail -n1 | cut -d= -f2- || true)"
if [[ -z "$GROQ" || "$GROQ" == PASTE_* ]]; then
  echo "Groq API key is used for AI investigation. You can leave it blank and add it later to .env."
  read -r -s -p "Paste Groq API key (hidden, Enter to skip): " GROQ
  echo
  [[ -n "$GROQ" ]] && set_env GROQ_API_KEY "$GROQ"
fi
unset GROQ
chmod 600 .env
cat <<'EOF'

Setup complete. No Plane configuration is required.
Next:
  ./check.sh
  ./start.sh
  ./import-n8n-workflow.sh

Dashboard:    http://YOUR_VM_IP:8000
n8n:          http://YOUR_VM_IP:5678
Prometheus:   http://YOUR_VM_IP:9090
Alertmanager: http://YOUR_VM_IP:9093
Demo app:     http://YOUR_VM_IP:8088

Dashboard key: grep '^DASHBOARD_ACCESS_KEY=' .env
Keep .env private. Do not publish the dashboard or Docker API to the internet without access controls.
EOF
