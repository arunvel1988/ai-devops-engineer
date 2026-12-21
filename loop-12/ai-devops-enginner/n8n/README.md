# UADE n8n automation workflows

Seven workflows are shipped. Run `./setup.sh` before building n8n: it injects the generated `N8N_WEBHOOK_KEY` and `APPROVAL_API_KEY` as literal values into the workflow JSON. No workflow uses `{{$env.N8N_WEBHOOK_KEY}}` or `{{$env.APPROVAL_API_KEY}}`.

Import all workflows with `./n8n-workflow.sh`; the script backs up the n8n SQLite database before importing. Review and activate workflows in the n8n UI.

See `N8N_AUTOMATIONS.md` for triggers and webhook paths. Keep `.env` and workflow JSON files private because they contain shared keys after setup.
