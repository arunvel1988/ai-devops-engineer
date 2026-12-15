#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

# Fresh-machine setup: create .env from the bundled template. If the template
# is accidentally absent, write the same defaults here so setup remains usable.
random_secret(){ openssl rand -hex 32; }
set_env(){
  local key="$1" value="$2"
  if grep -qE "^${key}=" .env; then
    sed -i "s|^${key}=.*|${key}=${value//|/\\|}|" .env
  else
    printf '%s=%s\n' "$key" "$value" >> .env
  fi
}

if ! command -v openssl >/dev/null 2>&1; then
  echo "ERROR: openssl is required to generate secure passwords. Install it with: apt-get update && apt-get install -y openssl"
  exit 1
fi

if [[ ! -f .env ]]; then
  if [[ -f .env.example ]]; then
    cp .env.example .env
  else
    cat > .env <<'ENVEOF'
POSTGRES_DB=uade
POSTGRES_USER=uade
POSTGRES_PASSWORD=GENERATED_BY_SETUP
GROQ_API_KEY=
GROQ_MODEL=openai/gpt-oss-120b
GITHUB_TOKEN=
DASHBOARD_ACCESS_KEY=GENERATED_BY_SETUP
APPROVAL_API_KEY=GENERATED_BY_SETUP
N8N_WEBHOOK_KEY=GENERATED_BY_SETUP
N8N_ENCRYPTION_KEY=GENERATED_BY_SETUP
N8N_HOST=localhost
N8N_PROTOCOL=http
N8N_SECURE_COOKIE=false
GENERIC_TIMEZONE=Asia/Kolkata
ALLOWED_RESTART_CONTAINERS=demo-web
ALLOWED_STOP_CONTAINERS=uade-cpu-demo
ALLOWED_START_CONTAINERS=demo-web
AUTO_RESOLVE_VERIFIED=true
ENVEOF
  fi
  echo "Created a new .env for this machine."
fi

for key in POSTGRES_PASSWORD DASHBOARD_ACCESS_KEY APPROVAL_API_KEY N8N_WEBHOOK_KEY N8N_ENCRYPTION_KEY; do
  val="$(grep -E "^${key}=" .env | tail -n1 | cut -d= -f2- || true)"
  if [[ -z "$val" || "$val" == GENERATED_BY_SETUP || "$val" == CHANGE_THIS* ]]; then
    set_env "$key" "$(random_secret)"
  fi
done

set_env N8N_EVENT_WEBHOOK_URL "http://n8n:5678/webhook/uade-event"
set_env N8N_APPROVAL_WEBHOOK_URL "http://n8n:5678/webhook/uade-approval"
set_env AUTO_RESOLVE_VERIFIED "true"
set_env AUTONOMY_MODE "bounded_autonomous"
set_env PROJECT_TASK_MAX_ATTEMPTS "2"
if ! grep -q '^ALLOWED_STOP_CONTAINERS=' .env; then set_env ALLOWED_STOP_CONTAINERS "uade-cpu-demo"; fi
if ! grep -q '^ALLOWED_START_CONTAINERS=' .env; then set_env ALLOWED_START_CONTAINERS "demo-web"; fi

GROQ="$(grep -E '^GROQ_API_KEY=' .env | tail -n1 | cut -d= -f2- || true)"
if [[ -z "$GROQ" || "$GROQ" == PASTE_* ]]; then
  echo "Groq API key enables AI investigation and deliverable generation."
  read -r -s -p "Paste Groq API key (hidden; press Enter to configure later): " GROQ
  echo
  [[ -n "$GROQ" ]] && set_env GROQ_API_KEY "$GROQ"
fi
unset GROQ
chmod 600 .env

cat <<'EOF'

SETUP COMPLETE
This is a fresh installation. No Plane configuration or previous-machine backup is required.

Next:
  ./check.sh
  ./start.sh
  ./import-n8n-workflow.sh

AI Projects:   http://YOUR_VM_IP:8000/projects
Container Monitor: http://YOUR_VM_IP:8000/monitoring
Tickets & AI Work:  http://YOUR_VM_IP:8000/tickets
n8n:          http://YOUR_VM_IP:5678
Prometheus:   http://YOUR_VM_IP:9090
Alertmanager: http://YOUR_VM_IP:9093
Demo app:     http://YOUR_VM_IP:8088

Dashboard key: grep '^DASHBOARD_ACCESS_KEY=' .env
Keep .env private. Restrict access to dashboard, n8n and monitoring ports.
EOF
