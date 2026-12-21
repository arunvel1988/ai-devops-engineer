# GitHub automatic incident intake

UADE listens for GitHub `workflow_run` webhooks at:

`POST /api/ci/github-webhook`

## Configure

1. Put a GitHub fine-grained token in `.env` as `GITHUB_TOKEN`. Grant Actions: Read for each repository.
2. Run `./setup.sh` to generate `GITHUB_WEBHOOK_SECRET`.
3. Expose the UADE endpoint through a trusted HTTPS reverse proxy. Do not expose the secret or use plain HTTP over the public internet.
4. In GitHub repository Settings → Webhooks → Add webhook, set the HTTPS payload URL to `https://YOUR_HOST/api/ci/github-webhook`, content type `application/json`, and use the exact `GITHUB_WEBHOOK_SECRET` from `.env`.
5. Subscribe to the Workflow runs event.
6. Save and use GitHub's “Recent Deliveries” page to verify successful delivery.

## What happens

For a completed workflow run with a failure-like conclusion, UADE verifies the HMAC-SHA256 signature, creates a deduplicated shared incident ticket immediately, and starts a background investigation. The GitHub Engineer fetches run details, jobs, steps and log archives using `GITHUB_TOKEN`, then stores an evidence-grounded diagnosis in the ticket. Webhook retries for the same run do not create a second active ticket.

The current automation is diagnostic: it does not push commits, merge pull requests, cancel runs or rerun workflows automatically. Any remediation must be reviewed and explicitly approved.

## Verify

- Check GitHub webhook Recent Deliveries for HTTP 200.
- Check `docker compose logs --since=10m agent`.
- Open the UADE incident dashboard and find a ticket with source `github`.
- Open `/api/ci/investigations` to inspect recent AI investigations (protect the endpoint behind your normal network access controls).
