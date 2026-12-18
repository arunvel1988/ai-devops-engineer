# UADE v12 release notes

## Included changes
- Corrected Kind v1alpha4 cluster configuration: API server certificate SAN is configured through `kubeadmConfigPatches`.
- `setup.sh` installs host `kubectl` and Kind when missing, creates/reuses the `uade-lab` cluster, exports kubeconfig, and preserves existing `.env` and kubeconfig files.
- Kubernetes diagnosis uses a longer configurable analysis timeout and a smaller evidence payload to reduce Ollama read timeouts.
- Worker now mounts the generated kubeconfig and periodically scans Kubernetes for unhealthy pods. New failures create deduplicated shared incident tickets and trigger AI diagnosis automatically.
- Kubernetes tickets are closed only after a subsequent live scan confirms the pod is no longer unhealthy.
- GitHub `workflow_run` failure webhooks create a shared ticket immediately, then collect workflow jobs/logs and enrich the ticket with AI diagnosis. Webhook retries use a stable fingerprint to avoid duplicate active tickets.
- Docker incident workflow and existing dashboards remain in place.

## Important configuration
- `K8S_AUTO_INCIDENTS_ENABLED=true` enables the periodic Kubernetes scan.
- `K8S_AUTO_SCAN_SECONDS=60` controls scan cadence (minimum effective cadence is 30 seconds).
- `LLM_ANALYSIS_TIMEOUT=300` is the default analysis timeout; setup migrates the old shipped default of 75 seconds to 300 while preserving other explicit values.
- GitHub automation requires `GITHUB_TOKEN` with Actions read access and a configured `GITHUB_WEBHOOK_SECRET`. Configure a repository webhook for `workflow_run` events pointing to `/api/ci/github-webhook`.

## Safety
AI investigation is automatic and read-only. Kubernetes mutations and GitHub repository changes remain approval-gated; this release does not automatically apply AI-generated fixes, push commits, merge pull requests, or rerun workflows.


## UADE v13 changes

- Added kube-state-metrics to Docker Compose and Prometheus scraping.
- Added Kubernetes alert rules for pod CrashLoopBackOff, image pull failures, Pending pods, OOMKilled, deployment replica mismatch and NotReady nodes.
- Routed firing pod alerts from Alertmanager to the Kubernetes Engineer for live evidence collection and AI investigation.
- Kept the periodic Kubernetes API scanner as a fallback, sharing the same active incident fingerprint to avoid duplicate tickets.
- Updated setup.sh to regenerate the Kind agent kubeconfig in local-lab mode and correct the API endpoint to host.docker.internal, preventing 0.0.0.0 client connections.
- Documented the GitHub workflow_run webhook intake and end-to-end test procedure.
