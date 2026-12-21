# UADE v14 release notes

## GitHub investigation fixes
- Manual Investigate now queues background work and returns immediately.
- CI dashboard polls investigation status and renders the report when complete.
- Successful/non-failed workflow runs cannot be investigated as failure incidents.
- Primary configured model remains `LLM_MODEL` (default qwen3:8b). On a request timeout only, GitHub diagnosis retries with `LLM_SMALL_MODEL` (default qwen3:1.7b); this does not change the global model.
- GitHub evidence sent to the model remains bounded; response token budget is capped for CI diagnosis.
- Failed background investigations are persisted as `failed` with an actionable error summary.

## Existing behavior retained
- Existing Docker, Kubernetes and GitHub webhook/ticket pipelines are retained.
- `setup.sh` retains Kind/kubectl installation and host.docker.internal:6445 kubeconfig generation.
- Existing `.env` and Docker volumes are not deleted by setup.

## Install
Run `./setup.sh`, then `./check.sh` and `./start.sh`. Do not run `docker compose down -v`.

## Validation
Static syntax and archive checks were performed. Runtime validation against the user's Docker host, Kind cluster, Ollama instance and GitHub repository remains required.
