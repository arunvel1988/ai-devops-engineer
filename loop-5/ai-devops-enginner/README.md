# Universal AI DevOps Engineer — Autonomous Platform Edition

A Docker Compose platform for DevOps operations and AI project delivery. It combines incident management, monitoring, Groq-powered investigations, an AI Manager, six specialist AI employees, project planning, dependency-aware task queues, generated project deliverables, PostgreSQL persistence, and n8n workflow integration.

## What you can manage

- Tasks, incidents, bugs, changes, service requests, maintenance, security work, deployments, CI/CD pipeline failures, documentation, access requests, and general operational work.
- DevOps areas: Linux & Systems, Docker & Containers, Kubernetes & Platforms, GitHub & CI/CD, Cloud & Infrastructure, Terraform & IaC, Networking & DNS, Monitoring & Observability, Security & Compliance, Databases & Storage, Release & Deployment, Backup & Recovery, Automation & Scripting.
- Add descriptions, command output, Linux logs, GitHub Actions run details, acceptance criteria, due dates, projects, assignees, priorities, comments, and workflow status.
- Ask Groq to investigate any ticket. It analyzes ticket context, supplied logs, Docker inventory, Prometheus metrics, and (when configured) GitHub Actions run logs.
- **Generate real implementation deliverables for tickets and project tasks:** Bash scripts, Python automation, Ansible, Terraform, Docker Compose, GitHub Actions, SQL, configuration and runbooks. Project task outputs are saved as downloadable artifacts.

## Jira-like workspace

- Board with Backlog, To do, In progress, Blocked, In review, and Done columns.
- Drag and drop tickets between columns.
- List view, search, filters, project views, priorities, assignees, and ticket details.
- Create and edit tickets, add comments, and view AI investigation and evidence.
- Alertmanager automatically creates incident tickets in the same workspace.

## Docker Compose command requirement

This project intentionally uses the **hyphenated `docker-compose` command** in every shell script, runbook, and command example. Install the standalone `docker-compose` CLI and verify it with `docker-compose version` before running setup. Use only the hyphenated command shown throughout the supplied commands. The Docker Engine CLI is still used by the Python Docker SDK through the mounted Docker socket for container inspection and approved actions.

## Quick start

```bash
chmod +x *.sh
./setup.sh
./check.sh
./start.sh
./import-n8n-workflow.sh
```

Open the n8n UI and activate both imported workflows if they are not active. Get the dashboard key with:

```bash
grep '^DASHBOARD_ACCESS_KEY=' .env
```

URLs:

- Dashboard: `http://YOUR_VM_IP:8000`
- AI Projects & Employees: `http://YOUR_VM_IP:8000/projects`
- n8n: `http://YOUR_VM_IP:5678`
- Prometheus: `http://YOUR_VM_IP:9090`
- Alertmanager: `http://YOUR_VM_IP:9093`
- Demo web: `http://YOUR_VM_IP:8088`


### Permission-safe configuration and n8n import

Prometheus, Alertmanager and Blackbox Exporter configuration files are copied into their images at build time, so their non-root processes do not need to traverse host project directories (including projects extracted under `/root`). n8n workflow JSON files are also copied into its image as read-only files. The n8n named data volume is initialized with ownership for UID 1000 (`node`) before n8n starts. No `chmod 777` workaround is required.

If upgrading an existing installation, extract the updated project files over the existing project (keep your `.env`), then run:

```bash
chmod +x *.sh
./repair-permissions.sh
./import-n8n-workflow.sh
```

The repair script preserves PostgreSQL, Prometheus and n8n named volumes. It does not run `docker-compose down -v`.

## GitHub Actions log integration (optional)

Add a GitHub fine-grained personal access token with read-only access to Actions metadata/logs for the required repository:

```dotenv
GITHUB_TOKEN=github_pat_...
```

Restart the app with `./restart.sh`. When creating a ticket, provide `owner/repository` and the Actions run ID. AI investigation will retrieve run metadata and downloadable job logs. If no token is configured, paste the relevant GitHub Actions output into the ticket description instead.

## Ticket workflow

1. Create a ticket from the dashboard, or let Alertmanager create an incident automatically.
2. Add logs, command output, run links, impact, and expected result.
3. Select **Investigate with AI** (or leave the create-ticket AI option enabled).
4. Groq returns an analysis, likely causes, checks, recommended next steps, and risks.
5. In the ticket's **Build / Generate Deliverable** panel, choose an output (for example Bash script), add environment details, and generate the actual implementation. Review, copy, or download the saved artifact.
6. Update status, assignee, priority, comments, and due date as work progresses.
6. For monitoring incidents with an allowlisted remediation, a human can approve/reject through n8n. The agent verifies recovery before marking the ticket done.

## Demo: HTTP outage

```bash
./demo-stop-web.sh
```

Wait for the Blackbox alert and inspect the automatically created ticket. Restore the app with:

```bash
./demo-start-web.sh
```

## Demo: high CPU container

```bash
./demo-high-cpu-start.sh
```

Wait for `ContainerHighCPU` to fire. Inspect the ticket and approve the allowlisted stop action from the dashboard. Stop manually with:

```bash
./demo-high-cpu-stop.sh
```

## Fresh installation on another machine

This ZIP is self-contained for a new Ubuntu/Docker host. It includes `.env.example`; `./setup.sh` creates a machine-specific `.env` and generates fresh passwords and access keys. If the template is missing for any reason, the setup script also contains fallback defaults and can still create `.env`. No backup, upgrade, Plane, workspace, or project configuration is required.

```bash
unzip UADE_DevOps_Engineer_Improvements_1_to_5_UI_Refresh.zip
cd ai-devops-enginner
chmod +x *.sh
./setup.sh
./check.sh
./start.sh
./import-n8n-workflow.sh
```

Open n8n and activate both imported workflows if they are not already active. To install on a different machine, extract the same ZIP there and run these commands again; that machine gets its own generated secrets and `.env`. Add the optional GitHub token to `.env` only if GitHub Actions log retrieval is needed.

## Security notes

- AI analysis is advisory. It must not execute arbitrary shell commands.
- Container remediation is restricted to explicit allowlists in `.env`.
- The Docker socket is highly privileged even when mounted read-only. Keep this host trusted and do not expose agent APIs or Docker socket publicly.
- Use a firewall or reverse proxy with authentication/TLS before exposing the dashboard or n8n beyond a trusted network.
- Never commit `.env`, API tokens, logs containing secrets, or customer data.

## Validation scope

The package includes Python, YAML, JSON, shell, and browser-JavaScript source. Static validation can be run with `./check.sh`; live Groq, GitHub, Docker, Prometheus, and n8n integration still needs to be tested in your environment.


## Two main dashboard links

After starting the stack, use these two application views (both protected by the dashboard access key):

- **Container Monitor:** `http://YOUR_VM_IP:8000/monitoring` — live Docker Engine inventory, running/stopped state, image, health, published ports and restart count. Refreshes automatically every 12 seconds.
- **Tickets & AI Work:** `http://YOUR_VM_IP:8000/tickets` — Jira-style ticket board/list, AI DevOps Engineer ownership, concise AI recommendation, approval state, activity, comments and generated deliverables.

New manual tickets and Alertmanager-created incident tickets are assigned to **AI DevOps Engineer** by default. The AI recommendation is formatted into a short summary, one recommended action, ordered steps, evidence, safe read-only commands, risk, approval requirement, rollback and verification.

The monitoring view reads Docker state through the Docker socket mounted into the agent container. It is read-only; it does not expose stop/restart controls.


## Engineering improvements in this build

This build evolves the supplied project rather than replacing its architecture.

### 1. Separated API and AI worker
- `agent` handles FastAPI, dashboard APIs, tickets and approvals.
- `worker` runs as a separate `uade-ai-worker` service and claims queued work with PostgreSQL `FOR UPDATE SKIP LOCKED`.
- Worker leases are timestamped. Jobs abandoned by a crashed worker are recovered; investigations retry up to three attempts with backoff.
- Use `./logs.sh worker` to inspect AI worker logs.

### 2. Groq read-only tool calling
Groq can request up to four read-only tools per investigation: Docker inventory, Docker inspect, recent container logs, Prometheus instant query and host health snapshot. Tool outputs are returned to Groq for its final concise JSON recommendation. No tool in this registry changes infrastructure.

### 3. Richer evidence collection
Evidence now includes capture time, affected and demo container logs whether running or stopped, container exit/OOM/health/restart details, ports, best-effort CPU and memory stats, host CPU/memory/filesystem/load and top container CPU/memory metrics, plus optional GitHub Actions metadata/logs.

### 4. Generic approval proposals
Tickets can hold expiring action proposals with action type, target, parameters, rationale, risk and rollback. When evidence supports a safe demo action, Groq can include a structured action proposal in its JSON recommendation; the ticket UI offers a one-click way to turn that suggestion into an approval request. The UI also supports proposing Docker restart/start/stop actions manually. Proposals are validated against the existing `.env` allowlists, routed through the n8n human-approval workflow, executed only after approval, and verified against Docker state. Start actions default to `demo-web`; stop actions default to `uade-cpu-demo`; restart actions default to `demo-web`.

### 5. Persistent incident knowledge
Verified remediations and tickets moved to Done can be saved to `incident_knowledge`. PostgreSQL full-text search retrieves similar past incidents and adds them as reference context to later AI investigations. Open `/knowledge` in the dashboard to search saved cases. This implementation uses PostgreSQL full-text search and does not require pgvector or an embedding service.

### n8n workflow changes
- The event workflow validates its internal key, then calls the FastAPI audit endpoint so ticket and AI lifecycle events are stored in PostgreSQL.
- The approval workflow forwards an action proposal ID when present, supporting the generic proposal lifecycle as well as the original demo approval flow.

### UI refresh
The dashboard now uses a clean light workspace, deep indigo navigation, violet primary actions, mint health accents, plus an Incident Knowledge view and Action Proposals section in ticket details.

### Testing note
This remains a Docker Compose testing environment. Existing published ports and the Docker socket mount are intentionally unchanged; no reverse proxy or deployment hardening has been introduced. Review allowlists before allowing actions beyond the included demo containers.

## Investigation worker import fix

`app/llm.py` imports the shared configuration, JSON parser, and HTTP client explicitly.
If upgrading an existing installation, rebuild both `agent` and `worker` containers:

```bash
docker-compose up -d --build agent worker
docker-compose logs -f worker
```

The `UADE - AI Investigation and Remediation Event Audit` n8n workflow is an event-notification/audit workflow. It receives `investigation_completed` or `investigation_failed` notifications from the Python worker; the actual investigation and Groq request run in `app/worker.py` -> `app/main.py` -> `app/llm.py`. You do not need to re-import n8n workflows for this Python import fix.


## Autonomous AI project orchestration (new)

Open `http://YOUR_VM_IP:8000/projects` and enter the dashboard key from `.env`. Submit a project name and a detailed requirement. The AI Manager calls Groq to produce a structured plan with specialist assignments and dependencies. The Python worker then processes queued tasks in dependency order using the AI Developer, AI DevOps Engineer, AI SRE Engineer, AI Security Engineer and AI QA Engineer personas. Each completed task creates a downloadable artifact, task summary, agent-run record and project event in PostgreSQL. Failed tasks are retried once automatically and can be manually requeued from the project page.

The API endpoints are:

- `GET /api/agents` — agent roster and task statistics.
- `GET /api/projects` — project portfolio and completion counts.
- `POST /api/projects` — ask Groq to plan a project and queue its tasks.
- `GET /api/projects/{id}` — project, tasks, artifacts and activity.
- `POST /api/projects/{id}/tasks/{task_id}/retry` — requeue a failed task.
- `GET /api/projects/{id}/artifacts/{artifact_id}` — download a generated deliverable.

Try the included demo:

```bash
./demo-project.sh
```

### Autonomy boundary (important)

This release automates project planning, task assignment, agent execution of Groq generation jobs, dependency scheduling, artifact creation, retries and workflow notifications. It does **not** run arbitrary AI-generated shell/code on the Docker host, push commits, create GitHub pull requests, or deploy production applications automatically. Those execution integrations require a separately isolated runner, scoped GitHub permissions, target-environment configuration and explicit policies. Existing incident remediation remains restricted to the Docker allowlists and n8n approval flow. Do not mount additional host paths or expand allowlists just to make an AI-generated command work.

The `AUTONOMY_MODE=bounded_autonomous` setting enables the autonomous project worker. “Autonomous” means the agents progress through their assigned planning and deliverable tasks without manual task-by-task prompting; it does not mean unrestricted root access to the host.

### Upgrade notes

This release adds idempotent PostgreSQL tables for projects, project tasks, agent runs, project artifacts and project events. Existing incident, ticket and knowledge tables are retained. Keep your existing `.env` and named volumes. Do not run `docker-compose down -v`. Rebuild the application and worker:

```bash
./check.sh
docker-compose up -d --build agent worker
docker-compose logs -f worker
```

The n8n import script now waits for `/healthz`, checks recent migration errors and backs up `database.sqlite` before importing. It does not repair an already inconsistent n8n SQLite migration history. If n8n reports a duplicate-column migration error, stop and preserve the `n8n_data` volume; do not delete the database or run `docker-compose down -v`.
