> **Compose CLI convention:** All project scripts and command examples use `docker-compose` (with a hyphen). Ensure the standalone `docker-compose` executable is installed; verify with `docker-compose version`.

# Runbook — Universal AI DevOps Engineer Work Management

## 1. Fresh install (repeat on every new machine)

```bash
unzip UADE_DevOps_Engineer_Improvements_1_to_5_UI_Refresh.zip
cd ai-devops-enginner
chmod +x *.sh
./setup.sh
./check.sh
./start.sh
./import-n8n-workflow.sh
```

The ZIP includes `.env.example`. `./setup.sh` creates a new `.env`, generates unique passwords and keys for this machine, and optionally asks for the Groq API key. It has embedded fallback defaults too, so it can still create `.env` if `.env.example` is accidentally absent. No upgrade, backup, Plane credentials, or previous machine state is needed. Activate both imported workflows in n8n if they are not active.

## 2. Dashboard login

```bash
grep '^DASHBOARD_ACCESS_KEY=' .env
```

Open `http://YOUR_VM_IP:8000` and enter the key.

## 3. Create any DevOps ticket

Click **Create ticket**. Select the work type and DevOps area, set priority/project/assignee/due date, and describe the work. You can paste Linux journal output, `systemctl` failures, Docker logs, Terraform errors, deployment output, GitHub Actions logs, or acceptance criteria. Leave **Ask Groq AI to investigate** checked to queue analysis immediately.

For GitHub Actions automatic log retrieval, add a fine-grained read-only `GITHUB_TOKEN` to `.env`, restart, and supply `owner/repository` plus the Actions run ID on the ticket form.

## 4. Work the board

Use Board or List. Drag cards between Backlog, To do, In progress, Blocked, In review, and Done. Open a ticket to edit status, priority, assignee, project, due date, run AI analysis, and add comments.

## 5. Automatic incidents

Alertmanager sends firing alerts to `/alertmanager`. The API creates a ticket in PostgreSQL immediately; the AI worker then collects Docker/Prometheus evidence and runs Groq analysis. Alert-originated remediation is only available for the configured allowlisted demo containers and requires human approval through n8n.

## 6. Demos

HTTP outage:

```bash
./demo-stop-web.sh
# inspect ticket on dashboard
./demo-start-web.sh
```

High CPU:

```bash
./demo-high-cpu-start.sh
# wait for ContainerHighCPU, inspect ticket, approve stop in dashboard
./demo-high-cpu-stop.sh
```

## 7. Maintenance

```bash
./status.sh
./logs.sh agent
./logs.sh worker
./logs.sh n8n
./restart.sh
./stop.sh
```

`./stop.sh` does not remove named volumes. Never use `docker-compose down -v` unless you intentionally want to delete persistent application data.


## Generate implementation deliverables for any work item

The ticket detail view includes a **Build / Generate Deliverable** panel. This is separate from AI investigation: it asks Groq to create the actual implementation artifact for the ticket.

Supported output types:
- Bash shell scripts
- Python automation
- Ansible playbooks
- Terraform HCL
- Docker Compose YAML
- GitHub Actions workflow YAML
- SQL
- Nginx configuration
- systemd unit/timer files
- General configuration files
- Operational runbooks
- Recommend the best format

Workflow:
1. Create any task ticket and describe the expected result, target OS/platform, relevant paths, service names, ports, repositories, constraints and acceptance criteria.
2. Open the ticket and choose the output type in **Build / Generate Deliverable**.
3. Add any task-specific requirements and click **Generate implementation**.
4. The generated artifact is stored against the ticket in PostgreSQL.
5. Review the assumptions, file name, implementation, validation steps and rollback instructions.
6. Copy the code or download the generated file.

Generated artifacts are never executed automatically. Review scripts and configuration in a safe environment before running or deploying them. The feature can generate deliverables from ticket context even if a separate AI investigation has not been run.


## Dashboard views

- Container status: `http://YOUR_VM_IP:8000/monitoring`
- Ticket management and AI suggestions: `http://YOUR_VM_IP:8000/tickets`
- Incident Knowledge Base: `http://YOUR_VM_IP:8000/knowledge`

All new tickets (including alert-generated incidents) are initially assigned to **AI DevOps Engineer**. Open a ticket to see the AI's concise recommendation card: status, summary, exact recommended action, steps, facts, confidence, risk, approval requirement, rollback and verification.


## Permission recovery (existing installation)

If Prometheus cannot read its YAML config or n8n cannot import workflows, keep the existing `.env` and named volumes. Extract the updated project files, then run:

```bash
chmod +x *.sh
./repair-permissions.sh
./import-n8n-workflow.sh
```

Prometheus/Alertmanager/Blackbox configs and n8n workflow files are baked into their images. The n8n data volume is initialized as UID/GID 1000 for the `node` process. Avoid `chmod -R 777` and do not use `docker-compose down -v`.


## New in this version

1. The API and AI worker are separate containers. Confirm both with `docker-compose ps`; inspect AI processing with `./logs.sh worker`.
2. Groq can call bounded read-only Docker and Prometheus tools while investigating.
3. Evidence collection now includes targeted logs, container health/restarts/exit details, host metrics and top container CPU/memory metrics.
4. Open a ticket and use **Action Proposals** to propose an allowlisted Docker restart/start/stop. Approve or reject through n8n. Proposal execution is recorded and checked against actual Docker state.
5. Mark a ticket Done or use **Save to Knowledge Base**. Search prior cases at `http://YOUR_VM_IP:8000/knowledge`.

To apply this source update to an existing Compose installation, extract this ZIP over the same project folder (leave your existing `.env` file in place), then run:

```bash
chmod +x *.sh
./check.sh
./start.sh
./import-n8n-workflow.sh
```

Activate the updated **UADE - Human Approval to Guardrailed Remediation** and **UADE - Incident Event Audit** workflows in n8n. Check `docker-compose ps` for `uade-ai-worker` and use `./logs.sh worker` if AI tickets remain queued.


## AI Projects & Employees

1. Open `http://YOUR_VM_IP:8000/projects`.
2. Enter the dashboard access key from `.env`.
3. Submit a project name and detailed requirement.
4. AI Manager creates a dependency-aware task plan and queues specialist agents.
5. The worker generates artifacts automatically. Review task status and download outputs in the project detail view.
6. If a task fails twice, inspect `docker-compose logs --tail=150 worker`, then use Retry task in the project page.

This release autonomously plans and generates project artifacts. It does not execute arbitrary generated code on the host or automatically deploy to production.
