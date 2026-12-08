# Universal AI DevOps Engineer — Plane-free Incident Command Center

A complete Docker Compose lab that automatically turns Prometheus/Alertmanager alerts into incident tickets stored in PostgreSQL, investigates them with Groq, requests human approval in a dark dashboard, orchestrates the decision through n8n, and performs a tightly allowlisted Docker restart followed by Prometheus verification.

**Plane is not part of this edition.** No workspace, project UUID, member, PAT, external ticketing system, or Plane container is required.

## Architecture

```text
Demo web / infrastructure
        |
 Prometheus + Blackbox
        |
    Alertmanager
        | POST /alertmanager
        v
AI DevOps Incident Manager (FastAPI)
        |-- creates incident ticket in PostgreSQL immediately
        |-- collects Docker + Prometheus evidence
        |-- calls Groq for diagnosis and remediation proposal
        v
Dark Command Center (http://HOST:8000)
        | human approves or rejects
        v
       n8n
        | authenticated webhook
        v
Protected remediation API
        | allowlisted container restart only
        | Docker status + Prometheus probe verification
        v
Incident ticket automatically marked RESOLVED only after both checks pass
```

## Quick start

```bash
unzip Universal_AI_DevOps_Engineer_COMPLETE_PLANE_FREE.zip
cd Universal_AI_DevOps_Engineer_Plane_First
chmod +x *.sh
./setup.sh
./check.sh
./start.sh
./import-n8n-workflow.sh
```

Open n8n at `http://HOST:5678`, activate both imported workflows, then open the dashboard at `http://HOST:8000`.

Read [RUN_STEPS.md](RUN_STEPS.md) for fresh install, migration from the earlier Plane version, testing, troubleshooting, and security notes.

## Main services

| Service | URL | Purpose |
|---|---|---|
| Command Center | `http://HOST:8000` | Incident tickets, AI analysis, approvals, lifecycle |
| n8n | `http://HOST:5678` | Human approval orchestration and event audit |
| Prometheus | `http://HOST:9090` | Metrics and alert rules |
| Alertmanager | `http://HOST:9093` | Alert routing |
| Demo web | `http://HOST:8088` | Controlled failure/recovery demo |

PostgreSQL is internal to the Compose network; it is not published on a host port.

## Ticket lifecycle

`queued → investigating → awaiting_approval → remediating → resolved`

Alternative states: `rejected`, `failed`, `verification_failed`.

The ticket is created as soon as a firing Alertmanager webhook is accepted. Groq investigation runs asynchronously. No infrastructure change occurs before a human approves. The agent can restart only containers named in `ALLOWED_RESTART_CONTAINERS`. A ticket becomes `resolved` only when Docker reports the container running and Prometheus reports the HTTP probe healthy. Otherwise it remains open or is marked for attention.

## Scripts

- `./setup.sh` — creates `.env`, generates strong secrets, asks for Groq key if missing
- `./check.sh` — validates required secrets and Compose configuration
- `./start.sh` / `./stop.sh` / `./restart.sh` — lifecycle
- `./status.sh` — service and API status
- `./logs.sh agent` — agent logs; use `n8n`, `alertmanager`, `prometheus`, or `postgres` for others
- `./import-n8n-workflow.sh` — imports the two included workflows
- `./demo-stop-web.sh` / `./demo-start-web.sh` — trigger and recover the demo alert
- `./demo-ticket-flow.sh` — stops demo-web and waits for alert generation

## Important security note

The agent mounts `/var/run/docker.sock` so it can restart the approved demo container. Access to the Docker socket is effectively host-level administrative access. Do not expose the agent API, n8n, PostgreSQL, or dashboard publicly without network restrictions, authentication, TLS, and firewall rules. Keep `.env` private. This is a lab/demo baseline, not a hardened multi-tenant production deployment.
