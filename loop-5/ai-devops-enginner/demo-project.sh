#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
[[ -f .env ]] || { echo "Run ./setup.sh first"; exit 1; }
key="$(grep -E '^DASHBOARD_ACCESS_KEY=' .env | tail -n1 | cut -d= -f2-)"
[[ -n "$key" ]] || { echo "DASHBOARD_ACCESS_KEY is missing"; exit 1; }
cat <<'JSON' > /tmp/uade-demo-project.json
{
  "name": "Sample Flask Service with DevOps Pipeline",
  "description": "Create a small Python Flask REST API with a health endpoint, Dockerfile, docker-compose.yml for local execution, pytest tests, a GitHub Actions CI workflow, Prometheus monitoring guidance, and a security validation runbook. Include clear acceptance criteria and validation commands. Use docker-compose with a hyphen in all operator commands. Generate the deliverables as separate tasks assigned to Developer, DevOps, QA, SRE and Security agents. Do not require credentials or deploy to production."
}
JSON
printf 'Submitting sample project to AI Manager...\n'
curl --fail-with-body --silent --show-error -X POST http://localhost:8000/api/projects \
  -H "X-Dashboard-Key: ${key}" -H 'Content-Type: application/json' \
  --data-binary @/tmp/uade-demo-project.json
printf '\n\nOpen http://YOUR_VM_IP:8000/projects to watch the agents.\n'
