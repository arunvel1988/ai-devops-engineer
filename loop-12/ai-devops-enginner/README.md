
## v21.2 remediation and Docker monitoring fixes

See [UADE-V21.2-REMEDIATION-DOCKER-FIX.md](UADE-V21.2-REMEDIATION-DOCKER-FIX.md) for the image-pull diagnosis workflow, tightly scoped automatic correction for the intentionally broken lab image, Docker socket checks, and rebuild instructions. Run `./validate-v21.2.sh` before deployment.

# Universal AI DevOps Engineer (UADE) — Provider-Neutral Edition

UADE keeps its incident, project, specialist-agent, worker, database, monitoring and approval logic separate from the model vendor. **To change the model provider, edit only the `LLM_*` values in `.env`.** The Python agent/business logic does not need to be edited.

## Automatic incident response

UADE supports three incident sources through one ticket lifecycle:

- **Docker:** existing Prometheus/Alertmanager container and host alerts.
- **Kubernetes:** Kind cluster + kube-state-metrics + Prometheus Kubernetes alert rules + Alertmanager webhook + live Kubernetes AI investigation. A periodic API scan provides a fallback.
- **GitHub:** signed `workflow_run` webhook creates a ticket immediately, then the GitHub Engineer retrieves Actions jobs/logs and performs AI diagnosis.

All sources create deduplicated tickets. AI investigation is automatic; remediation remains approval-gated. See `INSTALL.md`, `KUBERNETES_ENGINEER.md` and `GITHUB_AUTOMATIC_INCIDENTS.md`.

## Model providers

The adapter supports:
- Ollama through its OpenAI-compatible `/v1/chat/completions` endpoint.
- Groq, OpenAI, OpenRouter, vLLM, LM Studio and other OpenAI-compatible APIs.
- Anthropic Claude through the native Messages API.

OpenCode is an agent/CLI runtime rather than a single model API. If you expose an OpenAI-compatible endpoint from an OpenCode-backed gateway, configure that endpoint with `LLM_API_STYLE=openai`. The adapter does not directly invoke the OpenCode CLI.

### Ollama (default)
```dotenv
LLM_PROVIDER_NAME=Ollama
LLM_API_STYLE=openai
LLM_BASE_URL=http://ollama:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=qwen3:8b
LLM_TIMEOUT=300
LLM_MAX_TOKENS=800
```

### Groq
```dotenv
LLM_PROVIDER_NAME=Groq
LLM_API_STYLE=openai
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=YOUR_GROQ_API_KEY
LLM_MODEL=YOUR_GROQ_MODEL_ID
```

### Claude
```dotenv
LLM_PROVIDER_NAME=Claude
LLM_API_STYLE=anthropic
LLM_BASE_URL=https://api.anthropic.com/v1
LLM_API_KEY=YOUR_ANTHROPIC_API_KEY
LLM_MODEL=YOUR_CLAUDE_MODEL_ID
```

### OpenRouter
```dotenv
LLM_PROVIDER_NAME=OpenRouter
LLM_API_STYLE=openai
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_API_KEY=YOUR_OPENROUTER_API_KEY
LLM_MODEL=YOUR_OPENROUTER_MODEL_ID
```

After changing provider settings, run `./start.sh` again. Use this launcher rather than starting the agent directly: it first starts PostgreSQL, reconciles the database role password with `.env` (including when an existing named volume is present), verifies password authentication, and then starts the platform. For Ollama, it also starts the optional `local-llm` profile and pulls the selected model if missing. For remote providers, Ollama is not started and no model is downloaded.

## Included architecture
- AI Manager and six specialist roles: Manager, Developer, DevOps, SRE, Security and QA.
- Incident intake, Docker/Prometheus evidence collection, bounded read-only investigation and retry handling.
- Automatic Kubernetes unhealthy-pod detection, deduplicated ticket creation, AI root-cause investigation, and live-state recovery verification.
- GitHub Actions `workflow_run` webhook intake: create the shared incident ticket immediately, collect failed job/step/log evidence, and enrich the ticket with AI diagnosis.
- Kubernetes and GitHub investigations use configurable analysis timeouts; the default is 300 seconds for slower local Ollama models.
- If the LLM times out, returns empty content, or returns invalid JSON, the platform saves a deterministic evidence-only report, marks the incident `analysis_ready`, records `investigation_degraded`, and does not schedule another LLM retry or propose remediation.
- Project planning, dependency-aware task queue, specialist deliverables and shared artifact context.
- PostgreSQL history and incident knowledge base.
- Prometheus, Alertmanager, Blackbox Exporter, Node Exporter and cAdvisor.
- n8n approval, audit and automation workflows.
- Human approval and allowlisted remediation; generated project artifacts are not automatically executed. Investigation is automatic and read-only; Kubernetes mutations and GitHub repository changes remain approval-gated.

## n8n workflows included
1. Human Approval to Guardrailed Remediation.
2. Investigation Event Audit.
3. Platform Health Watchdog (every 5 minutes).
4. Prometheus Target Watchdog (every 5 minutes).
5. Deployment Smoke Test (authenticated webhook; tests bundled demo web).
6. Daily Operations Pulse (09:00).
7. Authenticated Alertmanager Intake webhook.

`./setup.sh` generates secrets and writes the `N8N_WEBHOOK_KEY` and `APPROVAL_API_KEY` values as literal strings into the workflow JSON. This removes reliance on n8n `{{$env...}}` expressions. **Keep `.env` and `n8n/workflows/*.json` private** because workflow JSON contains these shared keys.

## Install
Ubuntu 22.04/24.04, Docker Engine and Docker Compose V2:
```bash
chmod +x *.sh
./setup.sh
# Edit .env if selecting a provider other than Ollama.
./check.sh
./start.sh
./n8n-workflow.sh
```

URLs:
- Dashboard: `http://YOUR_VM_IP:8000`
- Projects: `http://YOUR_VM_IP:8000/projects`
- n8n: `http://YOUR_VM_IP:5678`
- Prometheus: `http://YOUR_VM_IP:9090`
- Alertmanager: `http://YOUR_VM_IP:9093`
- Demo web: `http://YOUR_VM_IP:8088`

Dashboard key: `grep '^DASHBOARD_ACCESS_KEY=' .env`

## Safety and limitations
- Investigation tools are read-only. Remediation is allowlisted and requires approval.
- Generated code and infrastructure artifacts are saved for review; this project does not claim to run/deploy arbitrary AI-generated code.
- Provider feature parity varies. Tool calling and JSON-mode support depend on the selected provider/model. Claude is translated through the native tool-use format.
- Keep `.env` and workflow JSON private. Restrict dashboard, n8n and monitoring ports.
- Always launch/relaunch with `./start.sh`; it synchronizes PostgreSQL's actual role password with the `.env` value before starting the agent and worker. A plain `docker compose up` bypasses this repair step.
- Never use `docker compose down -v` or `docker volume prune` as routine troubleshooting.


### Fast local incident analysis
Incident diagnosis uses a short, single-pass JSON prompt. Qwen3 8B is attempted first (75-second timeout, 180 output-token cap); if it times out or returns invalid output, UADE automatically retries once with `LLM_SMALL_MODEL` (default `qwen3:1.7b`). `./start.sh` pulls both models when Ollama is selected. n8n workflows are backed up and re-imported during startup so their shared webhook key is synchronized with `.env`.

## Container CPU alert (separate rule file)

The existing `prometheus/alerts.yml` retains `DemoWebDown`, `HostHighCPU`, and `HostHighMemory`. Container CPU monitoring is kept separately in `prometheus/cpu-alerts.yml`, which Prometheus loads through `prometheus/prometheus.yml`. The rule uses one simple threshold: `sum by (name) (rate(container_cpu_usage_seconds_total{name=~".*uade-direct-cpu-demo.*"}[1m])) > 0.24`. The bundled CPU demo is limited to `0.30` cores, so `0.24` cores is 80% of its quota.

To start the CPU test, run `./demo-high-cpu-start.sh`. Allow at least the 1-minute pending period plus one Prometheus evaluation interval. Prometheus rules are baked into the Prometheus image, so rebuild/recreate that service after changing these files: `docker compose build prometheus && docker compose up -d prometheus`. This does not remove or recreate named data volumes.

## Live container diagnostics, AI Chat and new look (v6)
- **Live diagnostics:** for container alerts the agent now reads CPU and memory against the container limits and lists the processes inside it (`docker top`, plus a fixed read-only cgroup check). The incident shows meters and a process table, and the top offender (PID and command) is named in the recommendation. Everything is read-only; stopping a container still needs approval.
- **AI Chat (`/chat`):** ask "what were yesterday's major alerts?", "which process is using CPU in uade-direct-cpu-demo?" etc. Answers come from the incident database, the knowledge base and live container data, written by your configured LLM (`LLM_CHAT_MODEL`, optional). If the LLM is offline the chat still returns the matching records.
- **Theme:** "Aurora Glass" by default, with a round ◐ button (bottom-right) to switch to "Daylight".

## CI/CD Intelligence Agent

UADE includes a GitHub Actions CI/CD Intelligence specialist. Configure a GitHub fine-grained token with **Actions: read** and **Contents: read**, plus `GITHUB_WEBHOOK_SECRET`, in `.env`. Rebuild with `docker-compose up -d --build agent`, then open `/ci` to inspect runs and investigate failures. For automatic intake, configure a GitHub `workflow_run` webhook to `/api/ci/github-webhook` using the same webhook secret. See [CI_CD_INTELLIGENCE.md](CI_CD_INTELLIGENCE.md) for the full setup and safety boundary. The initial implementation is deliberately read-only: it diagnoses and recommends; it does not push code or rerun pipelines.


## Kubernetes in-page logs and focused AI evidence (v16)

The Kubernetes Engineer page (`/kubernetes`) includes a pod log viewer. Use **View logs** on a pod to inspect a selected container, switch to the previous container instance after a restart, refresh, and filter lines without leaving UADE. Inventory refreshes no longer download every unhealthy pod log. AI diagnosis and automatic Kubernetes incident tickets use a bounded failure-focused evidence bundle with warning events, unhealthy workload state, and redacted current/previous log excerpts for affected pods rather than sending all cluster logs to the model. The Kubernetes API identity needs `get` permission on pods and `get` on `pods/log` in the namespaces being inspected. See [UADE-V16-RELEASE-NOTES.md](UADE-V16-RELEASE-NOTES.md).

## Kubernetes Engineer Agent

A Kubernetes specialist is available at `/kubernetes`. See [KUBERNETES_ENGINEER.md](KUBERNETES_ENGINEER.md) for kubeconfig setup, supported troubleshooting, approval-gated actions and RBAC requirements. `./setup.sh` installs `kubectl` and Kind if needed, creates a local two-node `uade-lab` cluster by default when no kubeconfig exists, and prepares a Docker-reachable `./kubeconfig` for the agent. Set `K8S_LAB_ENABLED=false` in `.env` to skip local lab creation and provide your own reachable kubeconfig.


## Kubernetes Engineer v11 setup improvements

The first-run setup now provisions the Kubernetes prerequisites: host `kubectl`, Kind, a two-node local cluster, and an agent-container-reachable kubeconfig. The Compose agent gets `host.docker.internal:host-gateway` so it can reach the Kind API published on the host. `./start.sh` verifies `kubectl get nodes` from inside the agent container. GitHub remains a separate integration: configure `GITHUB_TOKEN` in `.env` and a repository webhook if automatic workflow intake is required.

## Kubernetes Engineer v10 capabilities

See `KUBERNETES_ENGINEER.md` for expanded Helm, manifest validation/apply, AI manifest repair suggestions, ConfigMap/Secret operations, RBAC/network/storage inventory, CNI/CSI diagnosis, node maintenance and cluster-upgrade assessment. All cluster mutations require the UADE approval key; provider-specific control-plane upgrades remain guided/manual.

## Automatic incident handling

Kubernetes auto-monitoring is enabled by default (`K8S_AUTO_INCIDENTS_ENABLED=true`, scan interval `K8S_AUTO_SCAN_SECONDS=60`). The worker requires the same `./kubeconfig` generated by `setup.sh`; Compose mounts it into both the API and worker containers. See `INSTALL.md` for a safe broken-image test and GitHub webhook setup.
