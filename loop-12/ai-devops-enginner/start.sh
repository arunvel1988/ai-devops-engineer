#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
[[ -f .env ]] || { echo "Run ./setup.sh first"; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Docker Compose V2 is required. See INSTALL.md"; exit 1; }
set -a; source .env; set +a
docker compose config --quiet

# Start PostgreSQL first, then reconcile its actual role password with .env.
# POSTGRES_PASSWORD only initializes a fresh PGDATA directory; changing .env
# does not update credentials in an existing named volume.
echo "[1/5] Starting PostgreSQL..."
docker compose up -d postgres
ready=false
for i in $(seq 1 60); do
  state=$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' uade-direct-postgres 2>/dev/null || true)
  if [[ "$state" == "healthy" ]]; then ready=true; break; fi
  sleep 2
done
[[ "$ready" == true ]] || { docker compose logs --tail=100 postgres; echo "PostgreSQL did not start"; exit 1; }

# Local socket access inside the official Postgres container uses the cluster's
# local authentication rules. Use the initialized superuser to set the desired
# password, then verify TCP/password authentication before starting the app.
docker compose exec -T postgres sh -c   'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -v new_password="$POSTGRES_PASSWORD"' <<'SQL'
SELECT format('ALTER ROLE %I WITH PASSWORD %L', current_user, :'new_password') \gexec
SQL
docker compose exec -T postgres sh -c   'PGPASSWORD="$POSTGRES_PASSWORD" psql -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -c "SELECT 1" >/dev/null'
echo "PostgreSQL credentials verified against .env."

# n8n stores its encryption key inside the persistent data volume. If this
# project is redeployed with a newly generated .env, restore the persisted key
# into .env before n8n starts, otherwise n8n refuses to boot.
./sync-n8n-key.sh
set -a; source .env; set +a
docker compose config --quiet

if [[ "${LLM_PROVIDER_NAME,,}" == "ollama" ]]; then
  echo "[2/5] Starting local Ollama provider..."
  docker compose --profile local-llm up -d ollama
  ready=false
  for i in $(seq 1 90); do
    if docker exec uade-direct-ollama ollama list >/dev/null 2>&1; then ready=true; break; fi
    sleep 2
  done
  [[ "$ready" == true ]] || { docker logs --tail 100 uade-direct-ollama; echo "Ollama did not start"; exit 1; }
  MODEL="${LLM_MODEL:-qwen3:8b}"
  if ! docker exec uade-direct-ollama ollama list | awk 'NR>1 {print $1}' | grep -Fxq "$MODEL"; then
    echo "[3/5] Downloading primary model $MODEL (first run only)..."
    docker exec uade-direct-ollama ollama pull "$MODEL"
  else
    echo "[3/5] Primary model already downloaded."
  fi
  SMALL_MODEL="${LLM_SMALL_MODEL:-qwen3:1.7b}"
  if [[ "$SMALL_MODEL" != "$MODEL" ]] && ! docker exec uade-direct-ollama ollama list | awk 'NR>1 {print $1}' | grep -Fxq "$SMALL_MODEL"; then
    echo "Downloading small fallback model $SMALL_MODEL (used automatically if primary analysis times out)..."
    docker exec uade-direct-ollama ollama pull "$SMALL_MODEL"
  fi
else
  echo "[2/5] Using external provider: ${LLM_PROVIDER_NAME} (${LLM_API_STYLE})"
  echo "[3/5] Ollama is not started; no local model download."
fi

echo "[4/5] Starting UADE application, worker, monitoring and n8n..."
docker compose up -d --build
# Verify Kubernetes connectivity from the actual UADE agent container, not just
# from the Ubuntu host. A failed cluster connection should be visible but must
# not prevent the rest of UADE from starting.
if [[ -s ./kubeconfig ]]; then
  echo "Checking Kubernetes access from inside the UADE agent..."
  if docker compose exec -T agent kubectl get nodes -o wide; then
    echo "Kubernetes connection verified from the UADE agent container."
  else
    echo "WARNING: UADE is running, but the agent could not reach the configured Kubernetes cluster. Check ./kubeconfig, API endpoint, firewall and RBAC."
  fi
else
  echo "WARNING: ./kubeconfig is empty; Kubernetes Engineer has no cluster connection."
fi
# Import the workflow JSON generated from the current .env keys into the persistent n8n database.
# The script makes a SQLite backup first; it does not delete n8n or PostgreSQL data.
./n8n-workflow.sh
echo "[5/5] Service status"
docker compose ps
cat <<EOF

UADE is starting with provider: ${LLM_PROVIDER_NAME}
  AI dashboard: http://YOUR_VM_IP:8000
  Projects:     http://YOUR_VM_IP:8000/projects
  n8n:          http://YOUR_VM_IP:5678
  Prometheus:   http://YOUR_VM_IP:9090
  Alertmanager: http://YOUR_VM_IP:9093
  Demo web:     http://YOUR_VM_IP:8088

Provider changes are made in .env using LLM_* variables only.
Incident analysis uses bounded timeouts and automatic small-model fallback.
EOF
