# n8n workflows

Two workflows are included:

1. `uade-human-approval.json` — receives dashboard approve/reject requests, validates the shared `N8N_WEBHOOK_KEY`, and calls the protected AI agent endpoint with `APPROVAL_API_KEY`.
2. `uade-investigation-event-audit.json` — receives internal lifecycle events and records them in n8n execution history.

Import both with `./import-n8n-workflow.sh`, then activate both in the n8n UI. The approval workflow must be active for dashboard actions to work.
