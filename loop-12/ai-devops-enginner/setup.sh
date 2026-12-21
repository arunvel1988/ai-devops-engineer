#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"

# UADE first-run setup. By default this provisions a local Kind lab cluster so
# the Kubernetes Engineer can be tested without an existing cluster.
command -v apt-get >/dev/null || { echo "This setup script currently supports Ubuntu/Debian (apt-get)."; exit 1; }
if ! command -v curl >/dev/null 2>&1 || ! command -v openssl >/dev/null 2>&1 || ! command -v python3 >/dev/null 2>&1; then
  echo "Installing setup prerequisites (curl, openssl, Python 3)..."
  if [[ "$EUID" -eq 0 ]]; then
    apt-get update
    DEBIAN_FRONTEND=noninteractive apt-get install -y curl openssl python3 ca-certificates
  elif command -v sudo >/dev/null 2>&1; then
    sudo apt-get update
    sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y curl openssl python3 ca-certificates
  else
    echo "Install sudo or run this script as root to install curl, openssl and Python 3."; exit 1
  fi
fi
command -v docker >/dev/null || { echo "Docker Engine is required. Install Docker first; see INSTALL.md."; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Docker Compose V2 is required. Install the Docker Compose plugin first; see INSTALL.md."; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker daemon is not accessible. Start Docker and ensure your user can run 'docker ps' (log out/in after adding your user to the docker group)."; exit 1; }

ARCH="$(dpkg --print-architecture)"
case "$ARCH" in
  amd64) K8S_ARCH=amd64 ;;
  arm64) K8S_ARCH=arm64 ;;
  *) echo "Unsupported CPU architecture for the Kubernetes lab: $ARCH"; exit 1 ;;
esac

# Install kubectl and Kind on the Ubuntu host. Existing binaries are retained.
if ! command -v kubectl >/dev/null 2>&1; then
  echo "Installing kubectl on Ubuntu..."
  KUBECTL_VERSION="$(curl -fsSL https://dl.k8s.io/release/stable.txt)"
  curl -fsSL "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/${K8S_ARCH}/kubectl" -o /tmp/uade-kubectl
  chmod 0755 /tmp/uade-kubectl
  if [[ "$EUID" -eq 0 ]]; then install -m 0755 /tmp/uade-kubectl /usr/local/bin/kubectl; else sudo install -m 0755 /tmp/uade-kubectl /usr/local/bin/kubectl; fi
  rm -f /tmp/uade-kubectl
fi
if ! command -v kind >/dev/null 2>&1; then
  echo "Installing Kind on Ubuntu..."
  curl -fsSL "https://kind.sigs.k8s.io/dl/latest/kind-linux-${K8S_ARCH}" -o /tmp/uade-kind
  chmod 0755 /tmp/uade-kind
  if [[ "$EUID" -eq 0 ]]; then install -m 0755 /tmp/uade-kind /usr/local/bin/kind; else sudo install -m 0755 /tmp/uade-kind /usr/local/bin/kind; fi
  rm -f /tmp/uade-kind
fi

if [[ ! -f .env ]]; then cp .env.example .env; echo "Created .env"; else echo "Existing .env preserved."; fi
set_env(){ local k="$1" v="$2"; if grep -qE "^${k}=" .env; then sed -i "s|^${k}=.*|${k}=${v}|" .env; else printf '%s=%s\n' "$k" "$v" >> .env; fi; }
ensure_env(){ local k="$1" default="$2" val; val=$(grep -E "^${k}=" .env | tail -n1 | cut -d= -f2- || true); [[ -n "$val" ]] || set_env "$k" "$default"; }
for key in POSTGRES_PASSWORD DASHBOARD_ACCESS_KEY APPROVAL_API_KEY N8N_WEBHOOK_KEY N8N_ENCRYPTION_KEY GITHUB_WEBHOOK_SECRET; do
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
ensure_env LLM_ANALYSIS_TIMEOUT 300
ensure_env LLM_ANALYSIS_MAX_TOKENS 1200
# Migrate only the old shipped defaults; keep deliberate operator overrides.
if grep -q '^LLM_ANALYSIS_TIMEOUT=75$' .env; then set_env LLM_ANALYSIS_TIMEOUT 300; fi
if grep -q '^LLM_ANALYSIS_MAX_TOKENS=320$' .env; then set_env LLM_ANALYSIS_MAX_TOKENS 1200; fi
ensure_env K8S_LAB_ENABLED true
ensure_env K8S_LAB_CLUSTER_NAME uade-lab
ensure_env K8S_LAB_API_PORT 6445
ensure_env KUBECONFIG_PATH ./kubeconfig
ensure_env K8S_AUTO_INCIDENTS_ENABLED true
ensure_env K8S_AUTO_SCAN_SECONDS 60
set_env ALLOWED_RESTART_CONTAINERS uade-direct-demo-web
set_env ALLOWED_STOP_CONTAINERS uade-direct-cpu-demo,uade-direct-mem-demo
set_env ALLOWED_START_CONTAINERS uade-direct-demo-web
set_env N8N_EVENT_WEBHOOK_URL http://n8n:5678/webhook/uade-event
set_env N8N_APPROVAL_WEBHOOK_URL http://n8n:5678/webhook/uade-approval
chmod 600 .env

# Prepare a kubeconfig for the UADE agent. In local-lab mode, Kind is the
# authoritative cluster source: always export a fresh kubeconfig so stale
# 0.0.0.0/localhost endpoints cannot survive an upgrade.
K8S_LAB_ENABLED="$(grep '^K8S_LAB_ENABLED=' .env | tail -n1 | cut -d= -f2-)"
K8S_CLUSTER="$(grep '^K8S_LAB_CLUSTER_NAME=' .env | tail -n1 | cut -d= -f2-)"
K8S_PORT="$(grep '^K8S_LAB_API_PORT=' .env | tail -n1 | cut -d= -f2-)"
[[ "$K8S_PORT" =~ ^[0-9]{1,5}$ ]] && (( K8S_PORT >= 1024 && K8S_PORT <= 65535 )) || { echo "K8S_LAB_API_PORT must be a TCP port from 1024 to 65535."; exit 1; }
if [[ "${K8S_LAB_ENABLED,,}" == "true" ]]; then
  echo "Preparing Kind cluster '${K8S_CLUSTER}' on API port ${K8S_PORT}..."
  TMP_KIND_CONFIG="$(mktemp)"
  trap 'rm -f "$TMP_KIND_CONFIG"' EXIT
  cat > "$TMP_KIND_CONFIG" <<KINDCFG
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
networking:
  apiServerAddress: "0.0.0.0"
  apiServerPort: ${K8S_PORT}
nodes:
  - role: control-plane
    kubeadmConfigPatches:
      - |
        kind: ClusterConfiguration
        apiServer:
          certSANs:
            - host.docker.internal
  - role: worker
KINDCFG
  if ! kind get clusters | grep -Fxq "$K8S_CLUSTER"; then
    kind create cluster --name "$K8S_CLUSTER" --config "$TMP_KIND_CONFIG" --wait 180s
  else
    echo "Kind cluster '${K8S_CLUSTER}' already exists; preserving it."
    # stop.sh may have stopped the Kind node containers. Restart them before
    # asking Kind to read the cluster's internal admin.conf.
    while IFS= read -r node; do
      [[ -n "$node" ]] || continue
      running="$(docker inspect -f '{{.State.Running}}' "$node" 2>/dev/null || echo false)"
      if [[ "$running" != "true" ]]; then
        echo "Starting stopped Kind node: $node"
        docker start "$node" >/dev/null
      fi
    done < <(kind get nodes --name "$K8S_CLUSTER")
    kubectl wait --for=condition=Ready nodes --all --timeout=180s || true
  fi
  # The UADE Compose file bind-mounts ./kubeconfig as a FILE. Older runs may
  # have left a directory at that path; preserve it as a timestamped backup.
  if [[ -d "$PWD/kubeconfig" ]]; then
    backup="$PWD/kubeconfig.directory-backup-$(date +%Y%m%d-%H%M%S)"
    echo "Found ./kubeconfig as a directory; preserving it at $backup"
    mv "$PWD/kubeconfig" "$backup"
  fi
  # Keep the host's default kubeconfig usable, and create a separate agent copy.
  kind export kubeconfig --name "$K8S_CLUSTER"
  kind export kubeconfig --name "$K8S_CLUSTER" --kubeconfig "$PWD/kubeconfig"
  chmod 600 ./kubeconfig
  python3 - "$PWD/kubeconfig" "$K8S_PORT" <<'PYKCFG'
import pathlib, re, sys
path = pathlib.Path(sys.argv[1])
port = sys.argv[2]
text = path.read_text()
text, count = re.subn(r'(?m)^\s*server:\s*https://[^\s]+\s*$', f'    server: https://host.docker.internal:{port}', text, count=1)
if count != 1:
    raise SystemExit('Could not locate the Kubernetes API server entry in generated kubeconfig.')
path.write_text(text)
PYKCFG
  echo "Host Kubernetes context:"
  kubectl get nodes
  echo "Agent kubeconfig endpoint:"
  grep 'server:' ./kubeconfig
  echo "Checking Kind API listener on localhost:${K8S_PORT}..."
  if command -v curl >/dev/null 2>&1; then
    api_code="000"
    for attempt in $(seq 1 30); do
      api_code="$(curl -k -sS -o /dev/null -w '%{http_code}' "https://127.0.0.1:${K8S_PORT}/readyz" || true)"
      [[ "$api_code" != "000" ]] && break
      sleep 2
    done
    [[ "$api_code" != "000" ]] || { echo "Kind API is not reachable on port ${K8S_PORT}. Check Docker port publishing."; exit 1; }
  fi
else
  if [[ -d "$PWD/kubeconfig" ]]; then
    backup="$PWD/kubeconfig.directory-backup-$(date +%Y%m%d-%H%M%S)"
    echo "Found ./kubeconfig as a directory; preserving it at $backup"
    mv "$PWD/kubeconfig" "$backup"
  fi
  if [[ ! -s ./kubeconfig && -s "$HOME/.kube/config" ]]; then
    cp "$HOME/.kube/config" ./kubeconfig
  fi
  if [[ -s ./kubeconfig ]]; then
    chmod 600 ./kubeconfig
    echo "Using supplied Kubernetes kubeconfig (K8S_LAB_ENABLED=false)."
  else
    touch ./kubeconfig
    chmod 600 ./kubeconfig
    echo "No Kubernetes kubeconfig supplied; Kubernetes monitoring will remain disconnected."
  fi
fi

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

echo ""
echo "UADE setup complete."
echo "  kubectl: $(kubectl version --client --output=yaml | awk '/gitVersion:/ {print $2; exit}')"
echo "  kind:    $(kind version)"
echo "  cluster: ${K8S_CLUSTER:-external kubeconfig}"
echo "  kubeconfig: ./kubeconfig (mounted read-only into the UADE agent)"
echo "  GitHub webhook secret: generated in .env"
echo "  GitHub API token: add GITHUB_TOKEN to .env when ready"
echo "Next: ./check.sh && ./start.sh"
