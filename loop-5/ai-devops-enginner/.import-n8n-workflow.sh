```bash
#!/usr/bin/env bash
set -Eeuo pipefail

cd "$(dirname "$0")"

N8N_URL="http://localhost:5678"
MAX_ATTEMPTS=60

mkdir -p backups

echo "============================================"
echo " UADE n8n Workflow Import"
echo "============================================"

# 1. Start n8n services
echo
echo "[1/6] Starting n8n and data permissions service..."

docker-compose up -d n8n-data-permissions n8n

# 2. Wait for n8n
echo
echo "[2/6] Waiting for n8n HTTP readiness..."

ready=false

for attempt in $(seq 1 "$MAX_ATTEMPTS"); do
    if curl --silent --fail "$N8N_URL/healthz" >/dev/null 2>&1; then
        ready=true
        break
    fi

    echo "Waiting... ($attempt/$MAX_ATTEMPTS)"
    sleep 5
done

if [[ "$ready" != true ]]; then
    echo "ERROR: n8n did not become healthy."
    docker-compose logs --tail=120 n8n || true
    exit 1
fi

echo "n8n is responding."

# 3. Check startup errors
echo
echo "[3/6] Checking n8n startup logs..."

if docker-compose logs --since=5m n8n 2>&1 |
    grep -Eqi 'SQLITE_ERROR|QueryFailedError|There was an error running database migrations'; then

    echo "ERROR: Database migration failure detected."
    echo "Workflow import cancelled."
    docker-compose logs --since=5m n8n || true
    exit 1
fi

# 4. Backup database
echo
echo "[4/6] Backing up n8n database..."

timestamp=$(date +%Y%m%d-%H%M%S)
container_id=$(docker-compose ps -q n8n)

if [[ -z "$container_id" ]]; then
    echo "ERROR: n8n container not found."
    exit 1
fi

database_type=$(
    docker-compose exec -T n8n printenv DB_TYPE 2>/dev/null |
    tr -d '\r' || true
)

if [[ "$database_type" == "postgresdb" ]]; then

    echo "PostgreSQL detected."

    backup="backups/n8n-postgres-${timestamp}.sql"

    # Discover the PostgreSQL service and credentials from Compose.
    postgres_service=$(docker-compose config --services | grep -E 'postgres|db' | head -n1 || true)

    if [[ -z "$postgres_service" ]]; then
        echo "ERROR: PostgreSQL service not found."
        echo "No workflow import attempted."
        exit 1
    fi

    db_name=$(docker-compose exec -T n8n printenv DB_POSTGRESDB_DATABASE | tr -d '\r')
    db_user=$(docker-compose exec -T n8n printenv DB_POSTGRESDB_USER | tr -d '\r')

    if [[ -z "$db_name" || -z "$db_user" ]]; then
        echo "ERROR: PostgreSQL database name or user is missing."
        exit 1
    fi

    docker-compose exec -T "$postgres_service" sh -c \
        'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > "$backup"

    if [[ ! -s "$backup" ]]; then
        echo "ERROR: PostgreSQL backup is empty."
        rm -f "$backup"
        exit 1
    fi

else

    echo "SQLite detected."

    backup="backups/n8n-database-${timestamp}.sqlite"

    if docker-compose exec -T n8n test -f /home/node/.n8n/database.sqlite; then

        docker cp \
            "$container_id:/home/node/.n8n/database.sqlite" \
            "$backup"

        if [[ ! -s "$backup" ]]; then
            echo "ERROR: SQLite backup is empty."
            exit 1
        fi

    else
        echo "No SQLite database found."
        echo "Continuing only if this is a first-time installation."
        backup=""
    fi
fi

if [[ -n "${backup:-}" ]]; then
    echo "Database backup saved: $backup"
fi

# 5. Verify workflow files
echo
echo "[5/6] Checking workflow JSON files..."

WORKFLOW_DIR="/workflows"

workflows=(
    "uade-human-approval.json"
    "uade-investigation-event-audit.json"
)

for workflow in "${workflows[@]}"; do

    if ! docker-compose exec -T n8n test -f "$WORKFLOW_DIR/$workflow"; then
        echo "ERROR: Missing workflow file: $workflow"
        exit 1
    fi

done

# 6. Import workflows
echo
echo "[6/6] Importing workflows..."

for workflow in "${workflows[@]}"; do

    echo "Importing $workflow ..."

    docker-compose exec -T -u node n8n \
        n8n import:workflow \
        --input="$WORKFLOW_DIR/$workflow"

done

echo
echo "============================================"
echo " Workflow import commands completed"
echo "============================================"

echo
echo "Open: http://YOUR_VM_IP:5678"

echo
echo "Next steps:"
echo "1. Open UADE - Human Approval to Guardrailed Remediation."
echo "2. Activate the workflow."
echo "3. Open UADE - Incident Event Audit."
echo "4. Activate the workflow."
echo "5. Verify webhook paths:"
echo "   uade-approval"
echo "   uade-event"

echo
echo "IMPORTANT:"
echo "- Existing n8n volumes were not deleted."
echo "- Existing credentials were not intentionally modified."
echo "- Review duplicate workflows if you have imported them before."
echo "- Never run docker-compose down -v to fix an import problem."
```
