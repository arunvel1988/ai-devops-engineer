# UADE v13 release notes

## Kubernetes alerting and automatic AI investigation

- Added kube-state-metrics as a Docker Compose service using the Kind-generated agent kubeconfig.
- Added Prometheus scrape target for kube-state-metrics.
- Added Kubernetes alert rules for CrashLoopBackOff, ImagePullBackOff/ErrImagePull, Pending pods, OOMKilled containers, deployment replica mismatch, and NotReady nodes.
- Routed firing pod alerts from Alertmanager to the UADE Kubernetes Engineer for live evidence collection and AI diagnosis.
- Kept periodic Kubernetes API scanning as a fallback; both paths use the same active incident fingerprint to suppress duplicate tickets.
- Added last-terminated container evidence so OOMKilled diagnosis can include the previous termination details and logs.

## Kind setup and kubeconfig repair

- `setup.sh` installs `kubectl` and Kind when missing.
- In local-lab mode, setup reuses or creates the configured Kind cluster and exports a fresh agent kubeconfig.
- The agent kubeconfig endpoint is normalized to `https://host.docker.internal:<K8S_LAB_API_PORT>`; it must never use `https://0.0.0.0:<port>` as a client address.
- Existing `.env` is preserved. External clusters can be selected with `K8S_LAB_ENABLED=false` and a supplied `./kubeconfig`.

## GitHub incident intake

- Retained the signed `workflow_run` webhook at `/api/ci/github-webhook`.
- Failed workflow runs create shared incident tickets immediately and trigger background collection of job, step and log evidence followed by AI diagnosis.
- Added `GITHUB_AUTOMATIC_INCIDENTS.md` with webhook configuration and validation steps.

## Validation performed in the build environment

- Bash syntax checks passed for setup/start/check scripts.
- Python compilation passed.
- YAML parsing passed for Compose, Prometheus, alert rules and Alertmanager configuration.
- n8n workflow JSON parsing passed.
- Structural checks confirmed the Kubernetes alert-to-AI route and GitHub webhook path.
- Docker Compose runtime validation and live Kind/GitHub/Ollama integration tests were not possible in the build environment because Docker is unavailable. Run `./check.sh` and `./start.sh` on the Ubuntu VM.
