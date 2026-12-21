#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
N8N=uade-direct-n8n
mkdir -p backups
if ! docker inspect "$N8N" >/dev/null 2>&1; then echo "n8n container missing. Run ./start.sh first."; exit 1; fi
status=$(docker inspect -f '{{.State.Status}}' "$N8N")
if [[ "$status" != running ]]; then echo "n8n is $status. Start the stack first."; exit 1; fi
ready=false
for i in $(seq 1 60); do if curl -fsS http://localhost:5678/healthz >/dev/null 2>&1; then ready=true; break; fi; sleep 5; done
[[ "$ready" == true ]] || { docker logs --tail 100 "$N8N"; exit 1; }
ts=$(date +%Y%m%d-%H%M%S)
docker stop "$N8N" >/dev/null
if ! docker cp "$N8N:/home/node/.n8n/database.sqlite" "backups/n8n-$ts.sqlite"; then
  docker start "$N8N" >/dev/null || true
  echo "SQLite backup failed; import cancelled"; exit 1
fi
docker start "$N8N" >/dev/null
for i in $(seq 1 60); do if curl -fsS http://localhost:5678/healthz >/dev/null 2>&1; then break; fi; sleep 5; done
count=0
for path in n8n/workflows/*.json; do
  wf=$(basename "$path")
  docker exec "$N8N" test -f "/workflows/$wf" || { echo "Missing /workflows/$wf inside image. Rebuild n8n with ./start.sh"; exit 1; }
  docker exec -u node "$N8N" n8n import:workflow --input="/workflows/$wf"
  count=$((count+1))
done
echo "Imported $count workflow files. Review/activate them in the n8n UI if needed."
echo "SQLite backup: backups/n8n-$ts.sqlite"
