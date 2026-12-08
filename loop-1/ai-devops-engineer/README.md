# Universal AI DevOps Engineer — Command Center Edition

A Docker Compose-only AI DevOps incident-response lab with a polished dark command-center dashboard, Plane Community Edition, Prometheus monitoring, Alertmanager ticket creation, Groq investigation, n8n approval orchestration, and allowlisted Docker remediation.

> This package is an upgrade of the Plane-first lab. It preserves the key rule: **Alertmanager creates and assigns the Plane ticket first. The Groq investigation starts only after the separate agent discovers that ticket assigned to the configured AI DevOps Engineer account.**

## Quick start — use the helper scripts

For the complete fresh-install and upgrade instructions, see **[RUN_STEPS.md](RUN_STEPS.md)**.

Fresh installation:

```bash
chmod +x *.sh plane/bootstrap.sh
./setup.sh
./plane/bootstrap.sh
# Create the Plane workspace/project/member and set the real Plane values in .env
./check.sh
./start.sh
./import-n8n-workflow.sh
```

Existing installation:

```bash
chmod +x *.sh plane/bootstrap.sh
./upgrade-env.sh
./check.sh
./restart.sh
# Import workflows only if they have not already been imported:
./import-n8n-workflow.sh
```

Use `./stop.sh`, `./restart.sh`, `./status.sh`, `./logs.sh agent`, `./demo-stop-web.sh`, and `./demo-start-web.sh` for day-to-day operations. You do not need to manually run `docker compose up` for normal use.

## 1. What is included

| Component | Responsibility | URL (VM IP) |
|---|---|---|
| Command Center | Incident queue, AI findings, metrics, approval/rejection UI | `:8000` |
| Plane CE | Incident ticketing and assignment | `:8081` (configured by Plane installer) |
| n8n | Approval/rejection orchestration and incident event audit workflows | `:5678` |
| Prometheus | Metrics, probes and alert rules | `:9090` |
| Alertmanager | Routes firing alerts to the Plane relay | `:9093` |
| Demo Nginx | Sample application used to trigger incidents | `:8088` |
| Plane Relay | Creates/assigns Plane tickets only; no Groq call | internal `:8001` |
| AI Agent | Polls assigned Plane tickets, gathers evidence, calls Groq, posts comments | internal `:8000` |
| PostgreSQL | Incident deduplication, agent state, approval history | internal `:5432` |
| Blackbox Exporter | HTTP health probe for demo-web | internal `:9115` |
| Node Exporter / cAdvisor | Host and container metrics | internal `:9100` / `:8080` |

All components except Plane CE are in the root `docker-compose.yml`. Plane CE is installed using the official Plane Docker Compose installer under `plane/plane-app/`.

## 2. End-to-end architecture

```text
                           INFRASTRUCTURE
             demo-web / Docker / host / containers
                            |
                            v
                Blackbox Exporter + Prometheus
                            |
                   DemoWebDown fires
                            |
                            v
                       Alertmanager
                            |
                            v
                  Plane Relay (no LLM)
                            |
              Create Plane ticket + assign to
                   AI DevOps Engineer
                            |
                            v
                   Plane Community Edition
                            |
                Agent polls Plane assignments
                (must match configured email)
                            |
                            v
             Docker + Prometheus evidence collection
                            |
                            v
                      Groq investigation
                            |
              Findings posted on same Plane ticket
                            |
                            v
                  Command Center dashboard
                   Human approval required
                            |
                            v
                Dashboard backend -> n8n webhook
                            |
             n8n validates shared webhook secret
                            |
                            v
               Agent approval API validates key,
                incident state and container allowlist
                            |
                            v
               Docker Engine restarts demo-web only
                            |
                            v
                 Prometheus verifies recovery
                            |
                 +----------+----------+
                 |                     |
             Probe healthy         Probe fails
                 |                     |
                 v                     v
          Plane ticket moves      Plane ticket stays
          to completed state      open for attention
                 |
                 v
       Resolution comment + audit event
```

### Why the responsibilities are separated

- **Plane Relay:** Alertmanager's only application action is to create and assign a Plane work item. It does not call Groq.
- **AI Agent:** It independently polls Plane and starts Groq investigation only for tickets assigned to `PLANE_ASSIGNEE_EMAIL`.
- **n8n:** It orchestrates approval/rejection and receives investigation/remediation lifecycle events. The included approval workflow is in the execution path; this is not a decorative n8n container.
- **Command Center:** It reads the agent's incident database and Prometheus metrics. Its approval buttons call the backend; they do not expose the approval secret to browser JavaScript.
- **Remediation API:** It is the final enforcement point. It checks the approval key, incident state, requested action, and `ALLOWED_RESTART_CONTAINERS`. The LLM cannot run arbitrary shell commands.

## 3. Prerequisites

- Ubuntu VM with Docker Engine and Docker Compose v2.
- Internet access to pull images and install Plane CE.
- Recommended: 8 GB+ RAM for this lab; Plane CE itself is a substantial stack.
- A valid Groq API key.
- A Plane workspace, project and active project member for the AI DevOps Engineer.

Check Docker:

```bash
docker --version
docker compose version
```

## 4. Upgrade an existing installation without losing secrets

This archive deliberately uses the same project folder name as the previous Plane-first package. **Recommended:** extract it into your existing `Universal_AI_DevOps_Engineer_Plane_First` folder and allow source files to be overwritten. Do not delete the folder. The archive does not contain `.env` or Plane's generated `plane/plane-app/` files, so those remain in place. Do not overwrite `.env.example` with your real `.env` because it contains your actual Groq and Plane settings.

From that existing project directory, run:

```bash
chmod +x *.sh
./upgrade-env.sh
```

`upgrade-env.sh` backs up `.env`, preserves existing Groq/Plane/database values, and adds any missing dashboard/n8n secrets and URLs. It replaces only known placeholder values for generated security keys. It also migrates the previous package's default `AUTO_CLOSE_VERIFIED=false` to `true` and adds `PLANE_DONE_STATE=Done`, so the full workflow closes the Plane ticket after successful verification. It does not print secret values. Keep `.env` private.

If you extract to a different directory instead, copy both `.env` and the generated `plane/plane-app/` directory from the old project. Stop the old root stack with `docker compose down` before starting the new one, so the fixed container names are available.

Review the following settings locally:

```bash
grep -E '^(PLANE_API_URL|PLANE_WORKSPACE_SLUG|PLANE_PROJECT_ID|PLANE_ASSIGNEE_EMAIL|GROQ_MODEL|DASHBOARD_ACCESS_KEY|N8N_WEBHOOK_KEY|N8N_ENCRYPTION_KEY)=' .env
```

Do not paste API keys or passwords into chat. Ensure these are real values, not `PASTE_...` or `CHANGE_THIS...` placeholders:

- `GROQ_API_KEY`
- `PLANE_API_KEY`
- `PLANE_WORKSPACE_SLUG`
- `PLANE_PROJECT_ID`
- `PLANE_ASSIGNEE_EMAIL`
- `POSTGRES_PASSWORD`
- `APPROVAL_API_KEY`
- `DASHBOARD_ACCESS_KEY`
- `N8N_WEBHOOK_KEY`
- `N8N_ENCRYPTION_KEY`

The `PLANE_ASSIGNEE_EMAIL` must exactly match the active, assignable Plane project member's email. The AI member must belong to the target project.

## 5. Install Plane Community Edition

If Plane has not already been installed:

```bash
./plane/bootstrap.sh
```

Follow the official installer prompts. Configure Plane's published HTTP port as `8081` for this lab, and use the VM address/hostname that you will open in your browser.

Then open Plane and:

1. Create your administrator account.
2. Create a workspace.
3. Create a project, e.g. `AI DevOps Incidents`.
4. Invite/create an active member named `AI DevOps Engineer`.
5. Ensure the member is part of the project and assignable.
6. Generate a Plane Personal Access Token.
7. Update the `.env` values for API URL, token, workspace slug, project UUID and member email.

Do not assume the example workspace slug, project UUID or email are valid for your installation.

## 6. Start the platform

```bash
./start.sh
```

Check:

```bash
docker compose ps
curl http://localhost:8000/health
curl http://localhost:8001/health
```

Open:

- Command Center: `http://YOUR_VM_IP:8000`
- n8n: `http://YOUR_VM_IP:5678`
- Demo app: `http://YOUR_VM_IP:8088`
- Prometheus: `http://YOUR_VM_IP:9090`
- Alertmanager: `http://YOUR_VM_IP:9093`
- Plane: `http://YOUR_VM_IP:8081` (or the URL configured by Plane)

The dashboard asks for `DASHBOARD_ACCESS_KEY`. The key is kept in the current browser tab session and is checked by the backend for both incident/evidence reads and approval/rejection actions.

## 7. Import and activate the n8n workflows

After `./start.sh`:

```bash
./import-n8n-workflow.sh
```

Open `http://YOUR_VM_IP:5678`, create the n8n owner account if prompted, and confirm both imported workflows are active:

1. **UADE - Human Approval to Guardrailed Remediation** — accepts the dashboard's approval/rejection request, validates `N8N_WEBHOOK_KEY`, then calls the protected agent API using `APPROVAL_API_KEY`.
2. **UADE - AI Investigation and Remediation Event Audit** — receives lifecycle events from the agent, validates the shared key and records the workflow execution in n8n history.

If an imported workflow is inactive, activate it in the n8n editor. Do not repeatedly import the same JSON files; repeated imports can create duplicates.

The n8n editor is an administrative interface. Do not expose it to untrusted users. It can read secrets from its container environment so that credentials are not hard-coded in exported workflow JSON.

## 8. Test the complete incident lifecycle

### A. Confirm baseline

```bash
curl -I http://localhost:8088
curl http://localhost:9090/api/v1/query?query=probe_success
```

Open the demo app in a browser and confirm it responds.

### B. Trigger an incident

```bash
./demo-stop-web.sh
```

Wait around 45–60 seconds. Open Prometheus alerts:

```text
http://YOUR_VM_IP:9090/alerts
```

`DemoWebDown` should become firing. The `probe_success{job="demo-web"}` metric should be `0`.

### C. Confirm Plane ticket creation and assignment

Open the Plane project. The expected ticket is created by the relay and assigned to the configured AI DevOps Engineer member.

If no ticket appears:

```bash
docker logs uade-plane-relay --tail 100
```

### D. Confirm Groq investigation

The separate agent polls Plane. After it finds a ticket assigned to the configured AI email, it collects Docker and Prometheus evidence, calls Groq, and posts findings as a comment on the same Plane work item.

```bash
docker logs uade-ai-agent --tail 150
```

The job should move to `awaiting_approval` in the Command Center.

### E. Review and approve/reject

Open `http://YOUR_VM_IP:8000`, unlock it with `DASHBOARD_ACCESS_KEY`, select the incident and review:

- Groq's investigation
- Collected Docker/Prometheus evidence
- Current incident state

Choose **Approve restart** or **Reject**. The dashboard sends the decision to n8n. n8n validates the shared secret and forwards the request to the agent's approval API. The agent checks the approval secret and allowlist before acting.

The only default permitted restart target is `demo-web`. To permit more containers, change `ALLOWED_RESTART_CONTAINERS` deliberately and restart the agent. Do not use a wildcard.

### F. Verify recovery, update Plane and close the ticket

After approval, n8n calls the protected remediation API. The agent restarts only the allowlisted `demo-web` container, then waits up to 60 seconds for Prometheus `probe_success{job="demo-web"}` to return `1`.

Only when BOTH checks pass does the agent:
1. Post a recovery/resolution comment on the original Plane ticket.
2. Move that same ticket to the configured completed state (`PLANE_DONE_STATE`, default `Done`).
3. Post a final comment confirming the ticket was moved to the completed state.
4. Mark the dashboard incident `verified` and `ticket_closed=true`.
5. Send a `ticket_closed` lifecycle event to n8n for execution history.

Check the result:

```bash
curl -I http://localhost:8088
docker logs uade-ai-agent --tail 100
```

The dashboard's **Resolved & closed** metric counts only incidents whose recovery was verified AND whose Plane state transition succeeded.

If Prometheus does not verify recovery, the Plane ticket remains open. If the Plane API rejects the state transition, the application is still marked recovered but the incident state becomes `verified_close_failed`; the dashboard shows the error and the Plane ticket remains open for manual attention.

`PLANE_DONE_STATE` must exactly match a state name in the target Plane project's **completed** workflow group. If your project calls the completed state `Completed` rather than `Done`, set `PLANE_DONE_STATE=Completed` in `.env` and recreate the agent:

```bash
docker compose up -d --force-recreate agent
```

Set `AUTO_CLOSE_VERIFIED=false` only if you intentionally want recovery verification without automatic Plane closure.

## 9. Troubleshooting commands

```bash
docker compose ps
docker logs uade-plane-relay --tail 100
docker logs uade-ai-agent --tail 150
docker logs uade-n8n --tail 100
docker logs uade-prometheus --tail 80
docker logs uade-alertmanager --tail 80
```

Health checks:

```bash
curl http://localhost:8000/health
curl http://localhost:8001/health
curl -s http://localhost:9090/api/v1/targets
```

If the dashboard loads but approvals fail, verify:

- Both n8n workflows are active.
- `N8N_WEBHOOK_KEY` in `.env` is the same value passed into the n8n container.
- `APPROVAL_API_KEY` in `.env` is the same value passed into the n8n container and agent.
- `N8N_APPROVAL_WEBHOOK_URL=http://n8n:5678/webhook/uade-approval`.
- n8n is healthy and can reach `http://agent:8000` on the Compose network.
- `DASHBOARD_ACCESS_KEY` is the value entered in the dashboard.

After changing `.env`:

```bash
docker compose up -d --force-recreate agent plane-relay n8n
```

## 10. Security notes — read before exposing this VM

- Do not expose Postgres, Docker socket access, agent/relay APIs, or the n8n editor to the public internet. Use a VPN, SSH tunnel, reverse proxy with authentication, or firewall rules.
- The agent has access to `/var/run/docker.sock` to restart the allowlisted container. Mounting the socket with `:ro` does **not** make Docker API operations read-only; possession of the Docker socket is effectively host-level privilege. Use only on a lab VM you control.
- The LLM is not given arbitrary command execution. The only remediation implemented in this lab is the explicitly allowlisted Docker container restart.
- Change all example passwords/secrets. Never commit `.env` to Git.
- Restrict n8n editor access to trusted administrators because workflow editors can execute privileged actions using the configured environment secrets.
- This is a demonstration/reference implementation, not a production-ready multi-tenant incident platform. Add TLS, identity-aware access, audit retention, backups, and hardened network boundaries before production use.

## 11. Stop the platform

```bash
./stop.sh
```

To stop only the demo app and trigger another incident later:

```bash
./demo-stop-web.sh
./demo-start-web.sh
```

## 12. Important scope

- This lab is Docker Compose only; it does not deploy Kubernetes.
- Plane CE is installed through Plane's official Docker Compose installer.
- Alertmanager creates/assigns the Plane ticket first. Groq is called only by the separate assigned-ticket worker.
- n8n orchestrates the human approval/rejection handoff and records lifecycle events. After successful recovery verification, the agent updates the original Plane ticket with resolution comments and moves it to the configured completed state. PostgreSQL remains the agent's job-state store.
- Automated remediation is intentionally limited to a human-approved restart of an allowlisted container.
