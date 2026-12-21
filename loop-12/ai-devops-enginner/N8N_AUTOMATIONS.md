# Included n8n automation workflows

All workflow secrets are injected as literal strings by `./setup.sh`; no workflow relies on `{{$env.N8N_WEBHOOK_KEY}}` or `{{$env.APPROVAL_API_KEY}}`.

| Workflow | Trigger | Purpose |
|---|---|---|
| Human Approval | Webhook `/uade-approval` | Authenticated approve/reject, then calls the protected UADE approval API. |
| Investigation Event Audit | Webhook `/uade-event` | Authenticated lifecycle event audit. |
| Platform Health Watchdog | Every 5 minutes | Calls UADE `/health` and records a platform health event. |
| Prometheus Target Watchdog | Every 5 minutes | Queries `up == 0` and records unhealthy scrape targets. |
| Deployment Smoke Test | Webhook `/uade-deploy-verify` | Authenticated smoke test against the bundled demo web container. |
| Daily Operations Pulse | Daily at 09:00 | Summarizes Prometheus scrape target health and records a daily pulse. |
| Alertmanager Intake | Webhook `/uade-alertmanager-intake` | Authenticated relay of Alertmanager payloads to UADE incident intake. |

Webhook URLs:
- `http://YOUR_VM_IP:5678/webhook/uade-deploy-verify`
- `http://YOUR_VM_IP:5678/webhook/uade-alertmanager-intake`

For both external webhook URLs, send header `X-UADE-Key` with the value from `.env` (`N8N_WEBHOOK_KEY`). Keep this key private.

The watchdogs write audit events into UADE via the internal `/n8n-event` API. They do not send email/Slack/Teams notifications because those require your organization's credentials and destination configuration. Add your preferred notification node after the audit step.
