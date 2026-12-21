# UADE v17 — Provider Connections Foundation

## Built on v16

Retains the v16 Docker, Kubernetes and GitHub incident workflows, Kubernetes and GitHub in-page log viewers, focused AI evidence collection, approval gates, Prometheus/Alertmanager, n8n workflows, and Ollama configuration.

## New in v17

- Provider Connections page at `/connections`, linked from the Command Center.
- Connection registry for Kubernetes providers: Kind, Amazon EKS, Google GKE, Azure AKS, OpenShift and self-managed Kubernetes.
- Connection registry for CI/CD providers: GitHub Actions, GitLab CI/CD, Azure DevOps and Jenkins.
- Kubernetes connection test validates a supplied kubeconfig by querying nodes and namespaces.
- GitHub, GitLab, Azure DevOps and Jenkins connection tests validate credentials against provider APIs.
- Credentials are encrypted in PostgreSQL using Fernet. The encryption key is derived from `DASHBOARD_ACCESS_KEY`; protect and back up that key because changing it makes existing stored credentials undecryptable.
- Connection API never returns stored credentials.
- `setup.sh` now restarts stopped existing Kind nodes before kubeconfig export.
- `setup.sh` detects a project-local `kubeconfig` directory and moves it to a timestamped backup rather than trying to use a directory as a file. The expected `./kubeconfig` file remains aligned with the Docker Compose bind mount.
- `stop.sh` asks for two confirmations, runs `docker compose down`, and deletes the configured Kind cluster. It does not use `-v`; `.env` and named Docker volumes are preserved.

## Important capability boundary

The new connection manager is a connection registry and connectivity-validation foundation. Saving/testing an EKS/GKE/AKS or GitLab/Azure/Jenkins connection does **not yet** redirect the existing v16 specialist agents, automatically subscribe to provider webhooks, or enable remediation for that provider. The existing v16 Kubernetes agent still uses the local `./kubeconfig` mounted into the UADE container, and the existing CI incident automation remains GitHub-specific. Provider-specific event ingestion, normalized resource adapters, and execution adapters must be added before describing those integrations as operationally managed by UADE.

## Security notes

- Use least-privilege service accounts/tokens.
- Restrict dashboard access and protect `.env` / `DASHBOARD_ACCESS_KEY`.
- Changing `DASHBOARD_ACCESS_KEY` invalidates access to credentials encrypted under the previous key.
- Kubeconfig parsing and basic API checks do not prove that the identity has permissions for every monitoring or remediation operation.
- Never enable automatic production remediation without explicit policies, approvals, audit logging and rollback plans.

## Validation

Static validation only: Python compilation, JavaScript syntax, shell syntax, YAML parsing and ZIP integrity. No runtime test was performed against the user's Ubuntu VM, Docker daemon, Kind cluster, external cloud account, or CI/CD services.
