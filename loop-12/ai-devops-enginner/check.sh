#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
command -v docker >/dev/null || { echo "Docker is required"; exit 1; }
command -v python3 >/dev/null || { echo "Python 3 is required"; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Docker Compose V2 required; see INSTALL.md"; exit 1; }
[[ -f .env ]] || { echo "Run ./setup.sh first"; exit 1; }
if grep -qi '^K8S_LAB_ENABLED=true$' .env; then
  command -v kubectl >/dev/null || { echo "kubectl missing; rerun ./setup.sh"; exit 1; }
  command -v kind >/dev/null || { echo "kind missing; rerun ./setup.sh"; exit 1; }
  [[ -s ./kubeconfig ]] || { echo "Kubernetes kubeconfig missing; rerun ./setup.sh"; exit 1; }
fi
docker compose config --quiet
python3 -m compileall -q app
for wf in n8n/workflows/*.json; do python3 -m json.tool "$wf" >/dev/null; done
for key in POSTGRES_PASSWORD DASHBOARD_ACCESS_KEY APPROVAL_API_KEY N8N_WEBHOOK_KEY N8N_ENCRYPTION_KEY LLM_BASE_URL LLM_MODEL LLM_API_STYLE; do
  v=$(grep -E "^${key}=" .env | tail -n1 | cut -d= -f2- || true)
  [[ -n "$v" && "$v" != GENERATED_BY_SETUP ]] || { echo "Missing $key; check .env and rerun ./setup.sh"; exit 1; }
done
if grep -RqiE 'api.groq.com|GROQ_API_KEY|litellm|OLLAMA_BASE_URL|OLLAMA_MODEL' app; then
  echo "ERROR: vendor-specific LLM config remains in app runtime"; exit 1
fi
if grep -RFn '__UADE_' n8n/workflows; then
  echo "ERROR: workflow key placeholders remain; run ./setup.sh first"; exit 1
fi
if grep -RFn '{{ $env.' n8n/workflows; then
  echo "ERROR: n8n workflow still depends on $env interpolation"; exit 1
fi
echo "Preflight passed: provider-neutral Python, Compose V2, .env and all n8n workflow JSON files."
