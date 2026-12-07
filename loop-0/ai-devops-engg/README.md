# Universal AI DevOps Engineer — Plane-first incident workflow

This project is designed for a classroom/live showcase. It uses Docker Compose only.

## The exact event flow

```text
demo-web (nginx container)
        |
        | HTTP health probe
        v
Blackbox Exporter
        |
        | probe_success metric
        v
Prometheus
        |
        | DemoWebDown alert fires after 30 seconds
        v
Alertmanager
        |
        | webhook POST
        v
Plane Relay (small API adapter; no LLM calls)
        |
        | Plane REST API: create work item + assign by member email
        v
Plane Community Edition
        |
        | AI member assigned to the ticket
        v
AI DevOps Agent (polls Plane for tickets assigned to configured email)
        |
        | collect Docker + Prometheus evidence
        v
Groq investigation
        |
        | post analysis as Plane work-item comment
        v
Human approval
        |
        | authenticated allowlisted restart
        v
Docker Engine -> restart demo-web -> Prometheus confirms HTTP probe recovers
```

**Important:** Alertmanager does not call Groq and does not call the AI investigation worker. Alertmanager calls `plane-relay`, whose only job is to create and assign the Plane ticket. The separate AI worker discovers the ticket by polling Plane for work items assigned to `PLANE_ASSIGNEE_EMAIL`. Only then does Groq investigation start.

Plane does not expose a native Prometheus Alertmanager receiver in this setup, so `plane-relay` is the small REST API adapter between Alertmanager and Plane. The actual work item is created in Plane through its API.

## Services in Docker Compose

- `demo-web`: Nginx sample application, host port 8088.
- `blackbox-exporter`: HTTP probe for `demo-web`.
- `prometheus`: scrapes metrics and evaluates `DemoWebDown`, host CPU and host memory rules.
- `alertmanager`: sends firing alerts to `plane-relay`.
- `plane-relay`: creates a Plane work item and assigns it to the AI account. Does not call Groq.
- `agent`: polls Plane for tickets assigned to the AI account, collects evidence, calls Groq and posts the investigation.
- `postgres`: deduplication and processing state.
- `node-exporter`: host metrics.
- `cadvisor`: container metrics.
- `n8n`: optional profile, not part of the core incident path.

Plane Community Edition is deployed by its official Docker Compose installer in `plane/plane-app/`. The project does not invent or replace Plane's upstream service definitions.

## 1. Prerequisites

Ubuntu VM with:
- Docker Engine and Docker Compose v2 (`docker compose version`)
- Internet access to pull images and download Plane's official installer
- Recommended for this lab: 8+ GB RAM; Plane Community Edition is a substantial stack
- A Groq API key (only needed for AI investigation)

## 2. Bootstrap Plane

From the extracted project directory:

```bash
./plane/bootstrap.sh
```

In the official installer:
1. Choose Install.
2. Allow it to generate `plane/plane-app/docker-compose.yaml` and `plane/plane-app/plane.env` (the exact generated directory may be shown by the installer; this bootstrap expects `plane-app/` relative to this folder).
3. Enter the URL you will use to open Plane, for example `http://YOUR_VM_IP:8081`.

The bootstrap configures Plane's published HTTP port to 8081. It uses the official Plane Compose deployment, not Kubernetes.

If the official installer version changes its menu or generated paths, follow its displayed instructions and check `plane/README.md`. Do not replace the official Compose stack with an unofficial approximation.

## 3. Create Plane workspace, project and AI account

Open the Plane URL you configured.

1. Create your administrator account.
2. Create a workspace, for example `devops-lab`.
3. Create a project, for example `AI DevOps Incidents`.
4. Create or invite an active project member named **AI DevOps Engineer**.
5. Ensure that member is an active, assignable member of the project.
6. Note the exact email address used by that Plane member.
7. Generate a Plane Personal Access Token from the local Plane profile settings.
8. Copy the project UUID from the project URL/details.

Plane API supports creating work items with `assignees` as an array of active project-member email addresses. This project uses that supported field so the relay can create and assign in one API call.

## 4. Configure environment

```bash
cp .env.example .env
nano .env
```

Set these values:

```env
PLANE_API_URL=http://host.docker.internal:8081
PLANE_API_KEY=your_local_plane_personal_access_token
PLANE_WORKSPACE_SLUG=devops-lab
PLANE_PROJECT_ID=your_project_uuid
PLANE_ASSIGNEE_EMAIL=the-exact-ai-devops-member-email

GROQ_API_KEY=your_existing_groq_key
GROQ_MODEL=openai/gpt-oss-120b
```

Also replace `POSTGRES_PASSWORD` and `APPROVAL_API_KEY` with long random secrets. If you plan to use n8n, replace `N8N_ENCRYPTION_KEY` too.

No Jira account or Atlassian token is needed. No Groq key is needed for ticket creation; it is needed only when the assigned ticket is investigated.

## 5. Start all services with Docker Compose

```bash
./start.sh
```

The script starts Plane's official Compose stack first, then the project Compose stack.

Check:

```bash
docker compose ps
curl http://localhost:8001/health
curl http://localhost:8000/health
```

Useful URLs:
- Plane: `http://YOUR_VM_IP:8081`
- Demo app: `http://YOUR_VM_IP:8088`
- Prometheus: `http://YOUR_VM_IP:9090`
- Alertmanager: `http://YOUR_VM_IP:9093`
- Agent health: `http://YOUR_VM_IP:8000/health`
- Plane relay health: `http://YOUR_VM_IP:8001/health`

For cloud VMs, configure firewall rules only for the UI ports you need. Do not expose the agent API or relay publicly. For a public VM, place the web UIs behind your existing Nginx/HTTPS reverse proxy where possible.

## 6. Run the real failure demo

First verify the sample app:

```bash
curl -I http://localhost:8088
```

Stop it:

```bash
./demo-stop-web.sh
```

Expected sequence:
1. Blackbox Exporter cannot fetch `http://demo-web/`.
2. Prometheus reports `probe_success{job="demo-web"} 0`.
3. After 30 seconds, Prometheus fires `DemoWebDown`.
4. Alertmanager sends the firing alert to `http://plane-relay:8001/alertmanager`.
5. Plane Relay creates a Plane work item and assigns it to `PLANE_ASSIGNEE_EMAIL`.
6. AI Agent polls Plane, sees the work item assigned to that email, and only then starts investigation.
7. Agent collects Docker container inventory/logs and Prometheus probe/target data.
8. Groq produces a diagnosis and remediation proposal.
9. Agent posts the analysis as a comment on the same Plane ticket.
10. The ticket remains open awaiting human approval. No automatic restart happens.

Check the alert:
- Prometheus: `http://localhost:9090/alerts`
- Alertmanager: `http://localhost:9093/#/alerts`
- Plane: open the AI DevOps Incidents project board.

The first alert may take roughly 45–90 seconds depending on scrape/evaluation and Alertmanager group wait timing.

## 7. Restore the app and verify recovery

```bash
./demo-start-web.sh
curl -I http://localhost:8088
```

Blackbox Exporter should report `probe_success=1` again. Prometheus will resolve the alert and Alertmanager sends a resolved notification. The relay intentionally does not create a new ticket for resolved notifications.

## 8. Approve or reject remediation

The starter allows only a restart of `demo-web` by default. It does not run arbitrary commands.

Load the approval key into your shell:

```bash
export APPROVAL_API_KEY="$(grep '^APPROVAL_API_KEY=' .env | cut -d= -f2-)"
```

List investigation jobs:

```bash
curl http://localhost:8000/jobs
```

After the AI investigation is complete, approve using the Plane identifier shown in the ticket:

```bash
./approval-examples.sh approve DEV-1
```

Or reject:

```bash
./approval-examples.sh reject DEV-1
```

Approval restarts the allowlisted container and adds a comment. Prometheus independently verifies HTTP recovery. Ticket closure is intentionally not automatic in this starter; the engineer should confirm the alert is resolved and close it in Plane.

## 9. Optional n8n

n8n is not required for the alert → Plane ticket → assigned AI → Groq investigation flow. To start it:

```bash
docker compose --profile optional up -d n8n
```

Open `http://YOUR_VM_IP:5678`. Use it later for Slack/email/Teams notifications or approval notification workflows.

## 10. Stop

```bash
./stop.sh
```

This stops both Compose stacks but retains named volumes. Do not use `down -v` unless you intend to delete databases and Plane data.

## Important notes and limits

- The AI worker polls Plane every `POLL_SECONDS` (default 15). It only processes work items whose expanded `assignees` include the configured `PLANE_ASSIGNEE_EMAIL`.
- The Plane Relay and AI Agent are separate services and separate code paths. The relay does not call Groq.
- Alert fingerprint deduplication is stored in PostgreSQL. Alertmanager repeats will not create a new ticket for the same fingerprint.
- The AI Agent records issue processing state in PostgreSQL. A failed investigation is marked `failed`; retry orchestration is a future enhancement.
- Docker socket access grants powerful control over the host. This is a lab project; protect the VM and API ports.
- Approval API requires `APPROVAL_API_KEY`; restart is limited to `ALLOWED_RESTART_CONTAINERS`.
- The agent's current verification after restart includes Docker running state. The independent Prometheus HTTP probe is the authoritative application-health check.
- The project is a learning/showcase starter, not a production-certified autonomous remediation platform.

## API references

- Plane Docker Compose self-hosting: https://developers.plane.so/self-hosting/methods/docker-compose
- Plane API v2 create work item: https://developers.plane.so/api-reference/v2/work-items/create-work-item
- Plane API v2 list work items: https://developers.plane.so/api-reference/v2/work-items/list-work-items
- Plane API v2 create comment: https://developers.plane.so/api-reference/v2/work-item-comments/create-comment
