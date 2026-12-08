# n8n approval workflow

The included workflows are `workflows/uade-human-approval.json` and `workflows/uade-investigation-event-audit.json`.

## Import

From the project root, after `./start.sh`:

```bash
./import-n8n-workflow.sh
```

Then open `http://YOUR_VM_IP:5678`, sign in/create the n8n owner account, open **UADE - Human Approval to Guardrailed Remediation** and **UADE - AI Investigation and Remediation Event Audit**, and confirm both are **Active**. If either is inactive, activate it. The production webhook URL is:

```text
http://n8n:5678/webhook/uade-approval
```

The dashboard backend calls this internal webhook. It sends `N8N_WEBHOOK_KEY` as `X-UADE-Key`. The workflow validates that shared key, then calls the agent's protected approve/reject API using `APPROVAL_API_KEY`. Those two secrets are passed into the n8n container as environment variables. `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` is enabled so the workflow can read them; do not allow untrusted users to edit workflows or access the n8n editor.

## Approval path

```text
Operator browser
  -> Dashboard API (checks DASHBOARD_ACCESS_KEY)
  -> n8n webhook (checks N8N_WEBHOOK_KEY)
  -> Agent API (checks APPROVAL_API_KEY + allowlist)
  -> Docker Engine restart of allowlisted container only
```

The LLM cannot call the Docker API. The workflow accepts only `approve` or `reject`; the agent enforces `ALLOWED_RESTART_CONTAINERS`. The sample approval action is limited to `demo-web`.

If the workflow is re-imported, n8n may create a duplicate. Do not repeatedly import it. Use the existing workflow and activate it once.

## Investigation event audit

The agent sends best-effort events to `/webhook/uade-event` after investigation success/failure, approval, rejection, and remediation. n8n validates the shared key and returns an acknowledgement. The resulting n8n executions form a lightweight workflow event history; the authoritative incident state remains in the UADE PostgreSQL database and the Plane ticket.
