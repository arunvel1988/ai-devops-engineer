# UADE autonomy model

## What runs autonomously in this release

- AI Manager plans a submitted project through configured AI provider.
- Project plan is normalized into specialist tasks and dependencies.
- PostgreSQL queues tasks durably; the worker claims one task at a time.
- Specialist agent personas generate task deliverables through configured AI provider.
- Dependencies are honored; downstream tasks wait for prerequisite tasks to finish.
- Task failures are retried once, recorded, and surfaced in the project dashboard.
- Artifacts, agent runs and project events are persisted and downloadable.
- Incident detection/investigation and existing n8n approval/audit workflows continue to operate.

## What is not yet an automated executor

- Generated project files are stored as artifacts; they are not run on the host.
- This release does not commit or push to GitHub, create pull requests, run arbitrary repository code, or deploy to production.
- Incident Docker actions continue to use the existing explicit allowlists and n8n approval path.

## Why the boundary exists

The API and worker have access to the Docker Engine socket in the existing incident stack. A model-generated command must never be treated as trusted code. A future runner should be a separate, disposable container with no Docker socket, no host mounts, no secrets, network disabled by default, non-root UID, resource limits and an allowlisted command interface. GitHub access should use narrowly scoped tokens and protected branches. Production deployment should use a dedicated deploy identity and environment approvals.

## Operations

```bash
./check.sh
./start.sh
./demo-project.sh
docker compose logs -f worker
```

The dashboard key is stored in `.env` as `DASHBOARD_ACCESS_KEY`. Keep it private.
