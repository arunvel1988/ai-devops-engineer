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

## 3. Generate secrets and check the project

```bash
chmod +x *.sh
./setup.sh
./check.sh
```

`setup.sh` creates `.env` only if it does not already exist. It preserves an existing `.env`, fills missing provider defaults, generates application secrets, and writes the generated n8n keys as literal values into the workflow JSON files.

## 4. Select your model provider

The default is Ollama. To use Claude, Groq, OpenRouter or another supported API, edit only the `LLM_*` values in `.env` before starting. See `PROVIDER_SWITCHING.md`.

## 5. Start the platform

```bash
./start.sh
```

The launcher starts PostgreSQL first, synchronizes its role password with `.env` (including an already-initialized volume), verifies password authentication, and only then starts the agent and worker. For Ollama, it also starts the optional local model service and pulls the selected model only if it is missing. For a remote provider, it does not start Ollama or download a model. Always use `./start.sh` rather than `docker compose up` so this initialization/repair step runs.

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
