# Complete runbook — Plane-free AI DevOps Engineer

## A. Fresh installation on Ubuntu

### 1. Prerequisites

- Ubuntu VM with Docker Engine and Docker Compose plugin
- `curl`, `unzip`, and `openssl`
- Outbound internet access to pull Docker images and call Groq
- A Groq API key for AI investigation

### 2. Extract and configure

```bash
unzip Universal_AI_DevOps_Engineer_COMPLETE_PLANE_FREE.zip
cd Universal_AI_DevOps_Engineer_Plane_First
chmod +x *.sh
./setup.sh
```

`setup.sh` creates `.env`, generates PostgreSQL/dashboard/approval/n8n secrets, and prompts for your Groq key without echoing it. The key is stored locally in `.env`.

Check configuration:

```bash
./check.sh
```

### 3. Start everything

```bash
./start.sh
```

This starts PostgreSQL, the AI incident manager, Prometheus, Alertmanager, Blackbox Exporter, Node Exporter, cAdvisor, demo-web, and n8n.

### 4. Import and activate n8n workflows

```bash
./import-n8n-workflow.sh
```

Open `http://YOUR_VM_IP:5678`. Activate both workflows:

- `UADE - Human Approval to Guardrailed Remediation`
- `UADE - Incident Event Audit`

The approval workflow is required for dashboard approve/reject actions.

### 5. Open the interfaces

| Interface | URL |
|---|---|
| Dashboard | `http://YOUR_VM_IP:8000` |
| n8n | `http://YOUR_VM_IP:5678` |
| Prometheus | `http://YOUR_VM_IP:9090` |
| Alertmanager | `http://YOUR_VM_IP:9093` |
| Demo web | `http://YOUR_VM_IP:8088` |

Get the dashboard key:

```bash
grep '^DASHBOARD_ACCESS_KEY=' .env
```

Paste the value into the dashboard unlock screen. Do not paste this key into chat or publish it.

## B. Full incident demonstration

1. Confirm the dashboard opens and services are healthy.
2. Run:

   ```bash
   ./demo-stop-web.sh
   ```

3. Wait about 45–60 seconds. Prometheus evaluates `DemoWebDown`; Alertmanager sends the firing notification to `http://agent:8000/alertmanager`.
4. Confirm the alert at `http://YOUR_VM_IP:9093`.
5. Confirm an incident ticket appears in the dashboard automatically. The ticket is stored in PostgreSQL; no manual ticket creation is required.
6. The AI agent collects Docker inventory/logs and Prometheus measurements, then sends the evidence to Groq.
7. Open the incident. Review the Groq diagnosis, evidence, proposed remediation, and risks.
8. Click **Approve restart of demo-web**. The dashboard sends the decision to n8n; n8n calls the protected agent endpoint.
9. The agent restarts only `demo-web`, checks that Docker reports it running, and waits for Prometheus `probe_success{job="demo-web"} == 1`.
10. If both checks pass and `AUTO_RESOLVE_VERIFIED=true`, the same incident ticket becomes `resolved`. Otherwise the incident remains in a failure/attention state.

To reject instead, click **Reject remediation**. The incident becomes `rejected`; no container is restarted.

## C. Where to verify ticket creation

- Dashboard: `http://YOUR_VM_IP:8000` → Incident tickets
- Agent log: `./logs.sh agent`
- Alertmanager: `http://YOUR_VM_IP:9093`
- PostgreSQL: tickets are in table `incidents`; lifecycle history is in `incident_events`

Optional database inspection:

```bash
docker compose exec postgres psql -U uade -d uade -c "SELECT identifier,status,severity,alert_name,service,created_at FROM incidents ORDER BY id DESC LIMIT 20;"
```

## D. Scripts

```bash
./start.sh                 # start/rebuild all services
./stop.sh                  # stop containers; preserve named volumes
./restart.sh               # recreate core app/alerting services
./status.sh                # Compose status + agent health
./logs.sh agent            # AI agent logs
./logs.sh alertmanager     # alert routing logs
./logs.sh prometheus       # metrics and rule evaluation logs
./logs.sh n8n              # workflow logs
./demo-stop-web.sh         # trigger demo alert
./demo-start-web.sh        # restore demo app
./demo-ticket-flow.sh      # stop demo app and wait for alert
./check.sh                 # preflight
```

## E. Migrating from the earlier Plane-based package

This package removes Plane completely. It reuses the same UADE application services and PostgreSQL database name, but stores incidents in a new `incidents` table. Existing Plane data is not imported because the new dashboard is the ticketing system.

**Important: perform the migration in the same project directory** (`Universal_AI_DevOps_Engineer_Plane_First`) if you want Docker Compose to reuse the existing `uade-postgres` named volume and n8n data volume.

1. In your current old project directory, run the OLD `./stop.sh` before overwriting files. That script stops the old UADE stack and Plane Compose stack without deleting named volumes.
2. Make a backup of the project directory and `.env`:

   ```bash
   cp .env .env.before-plane-free
   ```

3. Extract this ZIP into the same project directory, allowing source files to be replaced. Keep `.env` and do not delete Docker volumes.
4. Run:

   ```bash
   chmod +x *.sh
   ./setup.sh
   ./check.sh
   ./start.sh
   ./import-n8n-workflow.sh
   ```

5. Activate the two workflows in n8n if they are not already active.
6. Verify the new incident manager:

   ```bash
   curl http://localhost:8000/health
   docker compose ps
   ```

The new edition ignores old `PLANE_*` variables left in `.env`. The setup script preserves existing Groq credentials, database password, dashboard key, approval key, and n8n encryption key. It updates the internal n8n webhook URL for the new workflow layout.

If you extracted into a different directory, Compose may create new named volumes and cannot automatically reuse the old data volumes. Use the original project directory for the smoothest upgrade.

## F. Troubleshooting

### Alert fires but no incident appears

```bash
./logs.sh alertmanager
./logs.sh agent
curl -sS http://localhost:8000/health
```

The Alertmanager receiver must be `http://agent:8000/alertmanager`. Check that the `agent` container is healthy and can connect to PostgreSQL.

### Ticket appears but Groq investigation fails

```bash
grep '^GROQ_MODEL=' .env
# Do not print/share the GROQ_API_KEY value.
./logs.sh agent
```

Check that `GROQ_API_KEY` is valid, outbound HTTPS works, and the selected model is available to your Groq account. After editing `.env`, run `./restart.sh`.

### Approval fails

- Confirm both n8n workflows are active.
- Confirm the workflow paths are `uade-approval` and `uade-event`.
- Check `./logs.sh n8n` and `./logs.sh agent`.
- Confirm the `N8N_WEBHOOK_KEY` and `APPROVAL_API_KEY` values are present in `.env`; do not share them.

### Remediation does not run

- Confirm `demo-web` is running as a Compose-managed container named exactly `demo-web`.
- Confirm `ALLOWED_RESTART_CONTAINERS=demo-web`.
- Confirm the agent has access to `/var/run/docker.sock`.
- Remember that a ticket resolves only if Docker reports `running` and Prometheus confirms the HTTP probe succeeds.

### Port conflicts

Change the host-side port mappings in `docker-compose.yml`, then run `./restart.sh`. Keep internal service URLs and ports unchanged unless you also update the relevant configuration.

## G. Security notes

- Docker socket access is effectively host-root capability. The agent is intended for a controlled lab VM.
- Do not expose port 8000 or 5678 directly to the public internet. Use a firewall and authenticated reverse proxy/TLS if remote access is required.
- PostgreSQL has no host port published.
- Do not commit `.env` or share API keys.
- The agent has no LLM-powered shell execution. Groq only proposes a remediation; human approval and a strict container allowlist are required.
- This lab uses a sample restart action, not a general-purpose autonomous remediation engine.
