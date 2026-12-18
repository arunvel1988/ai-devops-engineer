# UADE CI/CD Intelligence Agent

The CI/CD Intelligence Agent is a specialist inside the UADE coordinator platform. It investigates GitHub Actions failures using workflow metadata, commit context, job/step results, and downloadable job logs.

## Capabilities

- List recent GitHub Actions runs for `owner/repository`.
- Manually investigate a run from the `/ci` page.
- Receive GitHub `workflow_run` webhooks and automatically investigate completed failed runs.
- Identify the failed job and step, distinguish the first meaningful failure from cascading errors, cite log evidence, provide a root-cause hypothesis with confidence, and recommend a fix.
- Persist investigation evidence and reports in PostgreSQL; view recent investigations in the CI page.
- Works through the configured UADE model provider (Groq, Ollama, OpenRouter, or another supported OpenAI-compatible provider).

## Safety boundary

This agent is read-only. It does not push commits, modify workflows, cancel runs, rerun pipelines, or deploy changes. Suggested patches are advisory text only. Any future write-capable GitHub tool must be separately allowlisted and require explicit human approval through UADE's coordinator/approval path.

## Configure GitHub access

1. Create a GitHub fine-grained personal access token limited to the required repository/repositories.
2. Grant **Actions: Read-only** and **Contents: Read-only**. Do not grant write permissions for this agent.
3. Add these values to `.env`:

```dotenv
GITHUB_TOKEN=github_pat_your_read_only_token
GITHUB_WEBHOOK_SECRET=use_a_long_random_secret_here
```

4. Restart the app:

```bash
docker-compose up -d --build agent
```

5. Open `http://YOUR_UADE_HOST:8000/ci`, enter `owner/repository`, and load workflow runs. Select **Investigate** on a failed run.

## Enable automatic failure intake

In the GitHub repository, open **Settings → Webhooks → Add webhook**:

- Payload URL: `https://YOUR_PUBLIC_UADE_HOST/api/ci/github-webhook`
- Content type: `application/json`
- Secret: the exact value of `GITHUB_WEBHOOK_SECRET`
- Events: choose **Let me select individual events**, then select **Workflow runs** only.

GitHub sends completed workflow-run events. UADE validates the `X-Hub-Signature-256` HMAC signature and queues an investigation only for completed failures/timeouts. The webhook endpoint must be reachable from GitHub over HTTPS; do not expose an unprotected development server directly to the public internet.

## API endpoints

- `GET /api/ci/runs/{owner}/{repo}` — list recent workflow runs.
- `POST /api/ci/analyze/{owner}/{repo}/{run_id}` — fetch metadata/logs and analyse a specific run.
- `GET /api/ci/investigations` — recent persisted reports.
- `POST /api/ci/github-webhook` — signed GitHub workflow-run event intake.
- `GET /ci` — CI/CD Intelligence UI.

## Example test

```bash
curl http://localhost:8000/api/ci/runs/OWNER/REPOSITORY
```

Use the UI to trigger an investigation; the API intentionally uses the server-side token and does not accept tokens from browser requests.
