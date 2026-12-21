#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
CLUSTER_NAME="${K8S_LAB_CLUSTER_NAME:-uade-lab}"
if [[ -f .env ]]; then
  value="$(grep -E '^K8S_LAB_CLUSTER_NAME=' .env | tail -n1 | cut -d= -f2- || true)"
  [[ -n "$value" ]] && CLUSTER_NAME="$value"
fi

echo
echo '============================================================'
echo '                 UADE COMPLETE SHUTDOWN'
echo '============================================================'
echo "This will stop/remove Compose containers and DELETE Kind cluster '${CLUSTER_NAME}'."
echo 'The .env file and named Docker volumes will be preserved.'
echo
read -r -p 'Confirmation 1/2 - Continue? Type yes: ' confirm1
[[ "$confirm1" == 'yes' ]] || { echo 'Cancelled; nothing changed.'; exit 0; }
read -r -p 'Confirmation 2/2 - Permanently delete the Kubernetes cluster? Type yes: ' confirm2
[[ "$confirm2" == 'yes' ]] || { echo 'Cancelled; nothing changed.'; exit 0; }

echo
echo '[1/2] Stopping and removing UADE Compose containers...'
docker compose down

echo
echo '[2/2] Deleting Kind cluster...'
if command -v kind >/dev/null 2>&1 && kind get clusters | grep -Fxq "$CLUSTER_NAME"; then
  kind delete cluster --name "$CLUSTER_NAME"
  echo "Kind cluster '${CLUSTER_NAME}' deleted."
else
  echo "Kind cluster '${CLUSTER_NAME}' not found; skipping."
fi

echo
echo 'UADE shutdown complete.'
echo '.env preserved; named Docker volumes preserved (docker compose down -v was NOT used).'
