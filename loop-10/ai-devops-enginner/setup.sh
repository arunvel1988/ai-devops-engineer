#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
command -v openssl >/dev/null || { echo "Install openssl: sudo apt-get install -y openssl"; exit 1; }
if [[ ! -f .env ]]; then cp .env.example .env; echo "Created .env"; else echo "Existing .env preserved."; fi
set_env(){ local k="$1" v="$2"; if grep -qE "^${k}=" .env; then sed -i "s|^${k}=.*|${k}=${v}|" .env; else printf '%s=%s\n' "$k" "$v" >> .env; fi; }
ensure_env(){ local k="$1" default="$2" val; val=$(grep -E "^${k}=" .env | tail -n1 | cut -d= -f2- || true); [[ -n "$val" ]] || set_env "$k" "$default"; }
for key in POSTGRES_PASSWORD DASHBOARD_ACCESS_KEY APPROVAL_API_KEY N8N_WEBHOOK_KEY N8N_ENCRYPTION_KEY; do
  val=$(grep -E "^${key}=" .env | tail -n1 | cut -d= -f2- || true)
  if [[ -z "$val" || "$val" == GENERATED_BY_SETUP || "$val" == CHANGE_THIS* ]]; then set_env "$key" "$(openssl rand -hex 32)"; fi
done
ensure_env LLM_PROVIDER_NAME Ollama
ensure_env LLM_API_STYLE openai
ensure_env LLM_BASE_URL http://ollama:11434/v1
ensure_env LLM_API_KEY ollama
ensure_env LLM_MODEL qwen3:8b
ensure_env LLM_TIMEOUT 75
ensure_env LLM_MAX_TOKENS 180
ensure_env LLM_SMALL_MODEL qwen3:1.7b
ensure_env LLM_SMALL_TIMEOUT 75
ensure_env LLM_ANALYSIS_TIMEOUT 75
ensure_env LLM_ANALYSIS_MAX_TOKENS 180
set_env ALLOWED_RESTART_CONTAINERS uade-direct-demo-web
set_env ALLOWED_STOP_CONTAINERS uade-direct-cpu-demo,uade-direct-mem-demo
set_env ALLOWED_START_CONTAINERS uade-direct-demo-web
set_env N8N_EVENT_WEBHOOK_URL http://n8n:5678/webhook/uade-event
set_env N8N_APPROVAL_WEBHOOK_URL http://n8n:5678/webhook/uade-approval
chmod 600 .env
# n8n Code/IF nodes use literal credentials. Keep generated workflow JSON aligned with .env.
python3 - <<'PYKEYS'
import json, pathlib
env = {}
for line in pathlib.Path(".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1); env[k] = v
for path in pathlib.Path("n8n/workflows").glob("*.json"):
    data = json.loads(path.read_text())
    for node in data.get("nodes", []):
        params = node.get("parameters", {})
        node_name = node.get("name", "").lower()
        if node.get("type") == "n8n-nodes-base.if" and any(x in node_name for x in ("authoriz", "valid", "internal event")):
            for condition in params.get("conditions", {}).get("conditions", []):
                if condition.get("id") in ("valid-shared-secret", "event-secret", "auth-check"):
                    condition["rightValue"] = env["N8N_WEBHOOK_KEY"]
        for header in params.get("headerParameters", {}).get("parameters", []):
            if header.get("name", "").lower() == "x-uade-key":
                header["value"] = env["N8N_WEBHOOK_KEY"]
            elif header.get("name", "").lower() == "x-approval-key":
                header["value"] = env["APPROVAL_API_KEY"]
    path.write_text(json.dumps(data, indent=2) + "\n")
PYKEYS
echo "Setup complete. AI provider is configured through LLM_* settings."
echo "n8n workflow JSON now contains the generated literal keys (keep these files private)."
echo "Next: ./check.sh then ./start.sh (start.sh also preserves the encryption key in an existing n8n volume)."
