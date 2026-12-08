# Universal AI DevOps Engineer — Runbook (Ubuntu + Docker Compose)

This project is operated with the helper scripts in this directory. You do **not** need to manually run `docker compose up` for normal start/stop operations.

## A. Fresh installation

### 1. Extract and enter the project

```bash
unzip Universal_AI_DevOps_Engineer_Complete_Lifecycle_Auto_Close.zip
cd Universal_AI_DevOps_Engineer_Plane_First
```

If your downloaded ZIP has a different filename, substitute that filename in the `unzip` command.

### 2. Create `.env`

```bash
chmod +x *.sh plane/bootstrap.sh
./setup.sh
```

`setup.sh` creates `.env`, generates strong local passwords and signing keys, and asks for your Groq API key without echoing it to the terminal.

### 3. Install Plane Community Edition

```bash
./plane/bootstrap.sh
```

Follow Plane's official installer prompts. When asked for the public Plane URL, use:

```text
http://YOUR_VM_PUBLIC_IP:8081
```

Use your actual VM IP or DNS name. The bootstrap script configures Plane's HTTP port as `8081`.

### 4. Finish Plane configuration

Open Plane:

```text
http://YOUR_VM_PUBLIC_IP:8081
```

Create:
- Your Plane administrator account
- A workspace
- A project, for example `AI DevOps Incidents`
- An active project member named `AI DevOps Engineer`

Make sure that member is added to the project and can be assigned work items. Generate a Plane Personal Access Token.

Edit the environment file:

```bash
nano .env
```

Set these values to the real values from your Plane installation:

```dotenv
PLANE_API_URL=http://host.docker.internal:8081
PLANE_API_KEY=YOUR_REAL_PLANE_PERSONAL_ACCESS_TOKEN
PLANE_WORKSPACE_SLUG=YOUR_WORKSPACE_SLUG
PLANE_PROJECT_ID=YOUR_PROJECT_UUID
PLANE_ASSIGNEE_EMAIL=EMAIL_OF_AI_DEVOPS_ENGINEER_MEMBER
```

The Groq key was entered by `setup.sh`. Do not paste tokens or passwords into chat.

Check that the Plane project's completed workflow state is named `Done`. If it is named `Completed`, change:

```dotenv
PLANE_DONE_STATE=Completed
AUTO_CLOSE_VERIFIED=true
```

Automatic closure occurs only after Docker reports the app container running and Prometheus confirms its HTTP probe is healthy.

### 5. Validate configuration

```bash
./check.sh
```

Resolve any missing/placeholder settings before continuing.

### 6. Start the entire platform

```bash
./start.sh
```

`start.sh` starts Plane CE first, then builds and starts the monitoring stack, Plane relay, AI worker, n8n, PostgreSQL and demo application.

### 7. Import the n8n workflows

```bash
./import-n8n-workflow.sh
```

Open n8n:

```text
http://YOUR_VM_PUBLIC_IP:5678
```

Create the n8n owner account if prompted. Open both imported workflows and activate them if they are not already active:

1. `UADE - Human Approval to Guardrailed Remediation`
2. `UADE - AI Investigation and Remediation Event Audit`

Do not repeatedly import the workflows; that can create duplicates.

### 8. Open the services

| Service | URL |
|---|---|
| Command Center dashboard | `http://YOUR_VM_PUBLIC_IP:8000` |
| n8n | `http://YOUR_VM_PUBLIC_IP:5678` |
| Plane | `http://YOUR_VM_PUBLIC_IP:8081` |
| Demo application | `http://YOUR_VM_PUBLIC_IP:8088` |
| Prometheus | `http://YOUR_VM_PUBLIC_IP:9090` |
| Alertmanager | `http://YOUR_VM_PUBLIC_IP:9093` |

Get the dashboard password locally:

```bash
grep '^DASHBOARD_ACCESS_KEY=' .env
```

Enter that value in the dashboard unlock screen. Do not share the key.

## B. Existing Plane-first installation upgrade

If you already have the previous project and its `.env`:

1. Back up your project directory.
2. Extract this ZIP into the existing project folder and allow source files to be overwritten. Do not delete `.env`, `plane/plane-app/`, or Docker volumes.
3. Run:

```bash
cd Universal_AI_DevOps_Engineer_Plane_First
chmod +x *.sh plane/bootstrap.sh
./upgrade-env.sh
./check.sh
```

`upgrade-env.sh` preserves existing Groq, Plane and database values, backs up `.env`, adds the new dashboard/n8n values, and enables `AUTO_CLOSE_VERIFIED=true` if the previous package had its old default `false`.

4. Confirm `PLANE_DONE_STATE` matches the completed state in your Plane project.
5. Restart using the helper script:

```bash
./restart.sh
```

6. Import the workflows only if they have not already been imported:

```bash
./import-n8n-workflow.sh
```

## C. Test the full incident lifecycle

### 1. Confirm everything is up

```bash
./status.sh
```

### 2. Confirm baseline

Open `http://YOUR_VM_PUBLIC_IP:8088` and verify the Nginx demo page loads.

### 3. Trigger the incident

```bash
./demo-stop-web.sh
```

Wait around 45–60 seconds, then open:

```text
http://YOUR_VM_PUBLIC_IP:9090/alerts
```

`DemoWebDown` should be firing.

### 4. Verify Plane ticket and AI investigation

The expected sequence is:
1. Alertmanager sends the alert to Plane Relay.
2. Plane Relay creates a ticket and assigns it to the configured AI DevOps Engineer member.
3. The separate agent polls Plane and finds the assigned ticket.
4. The agent gathers Docker and Prometheus evidence.
5. Groq investigates and the agent posts its findings as a comment on the same Plane ticket.
6. The dashboard shows the diagnosis and proposed restart for human review.

Useful logs:

```bash
./logs.sh plane-relay
./logs.sh agent
./logs.sh n8n
```

### 5. Approve or reject in the dashboard

Open:

```text
http://YOUR_VM_PUBLIC_IP:8000
```

Select the incident and review the evidence and Groq findings.

- **Approve restart**: dashboard sends the decision to n8n. n8n calls the protected agent endpoint. The agent validates the approval key, incident state and container allowlist before restarting `demo-web`.
- **Reject**: no infrastructure action runs. The rejection is recorded on the Plane ticket.

### 6. Verify, update and close the same Plane ticket

After approval:
1. The agent restarts `demo-web`.
2. The agent waits for Docker to report the container running.
3. Prometheus must report `probe_success{job="demo-web"} == 1`.
4. Only after both checks pass, the agent posts a resolution comment to the original Plane ticket.
5. The agent moves that same ticket to `PLANE_DONE_STATE` (default `Done`).
6. The dashboard marks it resolved and closed, and n8n records the final lifecycle event.

If the health probe fails, the ticket stays open. If Plane refuses the state transition, the dashboard reports a closure error and the ticket stays open for manual attention.

### 7. Restore the demo app manually (if needed)

```bash
./demo-start-web.sh
```

## D. Daily helper commands

| Command | Purpose |
|---|---|
| `./start.sh` | Start Plane and the full application stack |
| `./stop.sh` | Stop both Compose stacks; keep named volumes |
| `./restart.sh` | Stop and start the complete stack |
| `./status.sh` | Show both Compose stacks |
| `./logs.sh agent` | Follow AI agent logs |
| `./logs.sh plane-relay` | Follow Plane relay logs |
| `./logs.sh n8n` | Follow n8n logs |
| `./demo-stop-web.sh` | Trigger the demo outage |
| `./demo-start-web.sh` | Restore the demo app |
| `./import-n8n-workflow.sh` | Import the two included n8n workflows |
| `./check.sh` | Run configuration and Compose preflight |

## E. Important security notes

- Do not expose the Docker socket, PostgreSQL, Plane Relay, or AI Agent APIs to the public internet.
- Restrict n8n to trusted administrators. Its workflow editor can invoke privileged operations using configured secrets.
- Docker socket access is effectively host-level privilege. The allowlist limits the implemented action but does not turn the Docker socket into a low-privilege interface.
- Change all secrets, protect `.env`, and never commit it to Git.
- This is a controlled lab/reference implementation. Add TLS, strong identity/access controls, backups and hardening before production use.
