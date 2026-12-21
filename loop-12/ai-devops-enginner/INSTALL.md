# UADE installation — simple steps

Ubuntu 22.04/24.04, Docker Engine and Docker Compose V2 are recommended.

## 1. Install Docker Compose V2 if needed

```bash
chmod +x install-compose-v2.sh
./install-compose-v2.sh
docker compose version
```

## 2. Extract and enter the project

```bash
unzip UADE-AI-DevOps-Provider-Neutral.zip
cd ai-devops-enginner
```

## 3. Run the first-time setup (including Kubernetes)

```bash
chmod +x *.sh
./setup.sh
./check.sh
```

`setup.sh` creates `.env` (or preserves an existing one), generates application secrets, installs `kubectl` and Kind on Ubuntu if missing, and creates a local two-node Kind cluster named `uade-lab` by default. It writes a dedicated `./kubeconfig` for the agent and configures the API endpoint so the Docker agent can reach the host-published Kind API. The original host kubeconfig is not overwritten.

The worker mounts the generated kubeconfig and performs a periodic Kubernetes API health scan. In addition, `kube-state-metrics` exposes Kubernetes object metrics to Prometheus. Prometheus evaluates `prometheus/kubernetes-alerts.yml`; Alertmanager sends firing pod alerts to the UADE webhook, which immediately invokes the Kubernetes Engineer to collect live pod logs, events and workload configuration, create a deduplicated ticket and run AI diagnosis. The periodic scan is a fallback if a metric alert is missed. When a later live scan confirms recovery, the ticket is resolved.

The Kubernetes lab settings are in `.env`:

```dotenv
K8S_LAB_ENABLED=true
K8S_LAB_CLUSTER_NAME=uade-lab
K8S_LAB_API_PORT=6445
KUBECONFIG_PATH=./kubeconfig
```

To skip automatic local cluster creation, set `K8S_LAB_ENABLED=false` and supply a valid `./kubeconfig` for a cluster reachable from the agent container. When `K8S_LAB_ENABLED=true`, setup reuses or creates the configured Kind cluster and regenerates the agent kubeconfig from that cluster, correcting stale `0.0.0.0`/localhost API endpoints. The agent endpoint is `https://host.docker.internal:6445`. To use an external cluster instead, set `K8S_LAB_ENABLED=false` and provide a valid `./kubeconfig` reachable from the Compose network.

## 4. Select your model provider

The default is Ollama. To use Claude, Groq, OpenRouter or another supported API, edit only the `LLM_*` values in `.env` before starting. See `PROVIDER_SWITCHING.md`.

## 5. Start the platform

```bash
./start.sh
```

The launcher starts PostgreSQL first, synchronizes its role password with `.env` (including an already-initialized volume), verifies password authentication, and only then starts the agent and worker. For Ollama, it also starts the optional local model service and pulls the selected model only if it is missing. For a remote provider, it does not start Ollama or download a model. Always use `./start.sh` rather than `docker compose up` so this initialization/repair step runs. After startup, the script also runs `kubectl get nodes` from inside the UADE agent container and reports whether the agent can reach the configured cluster.

## 6. Import the n8n workflows

```bash
./n8n-workflow.sh
```

Open n8n at `http://YOUR_VM_IP:5678` and review/activate the imported workflows.

## 7. Open UADE

- Dashboard/tickets: `http://YOUR_VM_IP:8000`
- Projects: `http://YOUR_VM_IP:8000/projects`
- Monitoring: `http://YOUR_VM_IP:8000/monitoring`
- n8n: `http://YOUR_VM_IP:5678`
- Prometheus: `http://YOUR_VM_IP:9090`
- Alertmanager: `http://YOUR_VM_IP:9093`
- Demo web: `http://YOUR_VM_IP:8088`

Dashboard key:

```bash
grep '^DASHBOARD_ACCESS_KEY=' .env
```

Check containers:

```bash
docker compose ps -a
docker compose logs --tail=80 agent worker n8n
```

Do not run `docker compose down -v` or `docker volume prune` as troubleshooting steps.


## Ollama investigation behavior

For Ollama, the adapter calls the native `/api/chat` endpoint and sends `think: false` for Qwen3, then normalizes Ollama tool calls into the platform's provider-neutral format. Incident analysis is capped at 800 output tokens by the analysis path (even if a larger `LLM_MAX_TOKENS` is present in an older `.env`) to fit the default 4K model context. `LLM_TIMEOUT` is read from `.env`.

If the model times out, returns empty content, or produces invalid JSON, the worker saves the collected evidence with an evidence-only fallback proposal, marks the incident `analysis_ready`, emits `investigation_degraded`, and stops automatic retries for that model failure. No remediation is proposed by the fallback.

## 8. Kubernetes monitoring and alert delivery

The Compose stack starts `kube-state-metrics`; Prometheus scrapes it every 15 seconds and loads `prometheus/kubernetes-alerts.yml`. The initial rules cover CrashLoopBackOff, ImagePullBackOff/ErrImagePull, Pending pods, OOMKilled containers, deployment replica mismatch and NotReady nodes. Pod-specific firing alerts carry `source=kubernetes`, `namespace` and `pod` labels. Alertmanager posts them to `http://agent:8000/alertmanager`; the UADE API routes pod alerts to the Kubernetes Engineer, which reads live Kubernetes API evidence and starts AI diagnosis. The worker's 60-second API scan is a fallback and uses the same ticket fingerprint to avoid duplicate active tickets.

Check the pipeline:

```bash
docker compose ps kube-state-metrics prometheus alertmanager agent worker
# Prometheus targets should show kube-state-metrics as UP:
# Open http://YOUR_VM_IP:9090/targets
# Active Kubernetes rules:
# Open http://YOUR_VM_IP:9090/rules
```

Create a safe failing workload to test it:

```bash
kubectl create namespace uade-auto-test
kubectl create deployment broken-web --image=nginx:uade-invalid-test -n uade-auto-test
```

Wait for ImagePullBackOff and the alert's one-minute hold period. Check Prometheus Alerts, Alertmanager, the UADE ticket dashboard, and `docker compose logs --since=5m agent worker`. Repair and verify:

```bash
kubectl set image deployment/broken-web nginx=nginx:latest -n uade-auto-test
kubectl rollout status deployment/broken-web -n uade-auto-test --timeout=120s
kubectl delete namespace uade-auto-test
```

## 9. Enable automatic GitHub incident tickets

1. Add a GitHub fine-grained personal access token to `.env` as `GITHUB_TOKEN`. Grant the target repository **Actions: Read** (and **Contents: Read** if you want repository context in later enhancements).
2. Run `./setup.sh` once to generate `GITHUB_WEBHOOK_SECRET` if it is not already set.
3. In the GitHub repository, open **Settings → Webhooks → Add webhook**.
4. Set the payload URL to `https://YOUR_PUBLIC_HOST/api/ci/github-webhook` (or your secured reverse-proxy URL), content type to `application/json`, and the secret to the exact `GITHUB_WEBHOOK_SECRET` value from `.env`.
5. Select **Let me select individual events → Workflow runs** and save.

When a workflow run completes unsuccessfully, UADE creates a shared incident ticket immediately, then retrieves jobs and logs and enriches the ticket with AI diagnosis. Webhook delivery retries do not create duplicate active tickets. Keep the webhook endpoint behind HTTPS and do not publish the secret. See `GITHUB_AUTOMATIC_INCIDENTS.md` for the event flow and validation details.

## 10. Automatic Kubernetes incident test

```bash
kubectl create namespace uade-auto-test
kubectl create deployment broken-web --image=nginx:uade-invalid-test -n uade-auto-test
```

Within the configured scan interval, the worker should create a Kubernetes incident ticket and run AI diagnosis. Check the dashboard and logs:

```bash
docker compose logs --since=5m worker
```

After confirming the ticket exists, repair the deployment:

```bash
kubectl set image deployment/broken-web nginx=nginx:latest -n uade-auto-test
kubectl rollout status deployment/broken-web -n uade-auto-test --timeout=120s
```

A subsequent healthy scan should resolve the Kubernetes ticket. Clean up:

```bash
kubectl delete namespace uade-auto-test
```
