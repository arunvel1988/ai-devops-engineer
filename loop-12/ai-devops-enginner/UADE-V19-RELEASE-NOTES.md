# UADE v19 — Default Connections + Multi-Connection UI

## What changed
- Kubernetes connection management is scoped to `/kubernetes/connections` and shows only Kubernetes providers.
- CI/CD connection management is scoped to `/ci/connections` and shows only CI/CD providers.
- Kubernetes API Server Endpoint is always visible and required for Kubernetes connections, including Kind.
- On application startup, UADE seeds a default `Kind Lab` connection from the kubeconfig mounted at `/root/.kube/config`, when that file contains a usable current context and API endpoint.
- On application startup, UADE seeds a default `GitHub` connection using `GITHUB_TOKEN` when present. If no token is configured, it creates a visible `needs_credentials` connection that can be completed in the UI.
- Multiple connections can coexist. Existing connections are not replaced when another provider is added.
- Existing connection records can be edited (endpoint and credential) from the UI; credentials remain encrypted at rest.
- The existing Docker, Kind/Kubernetes and GitHub incident workflows are retained.

## Supported connection tests and discovery
- Kubernetes: kubeconfig-based API test; node, namespace, deployment, pod, service and event discovery.
- GitHub: authenticated user test; visible repositories and Actions workflows discovery.
- GitLab: user test; projects and recent pipelines discovery.
- Azure DevOps: project test/discovery, repositories and pipelines where API permissions allow.
- Jenkins: authenticated API test and job discovery.

## Important capability boundary
A saved/tested connection and discovered resources do not automatically mean that provider has full automated incident ingestion, AI log investigation, or remediation. The existing automated incident paths remain the existing Docker, Kind/Kubernetes and GitHub paths. GitLab, Azure DevOps and Jenkins connection testing/discovery are available, but their complete event/webhook, log-investigation and action adapters are not claimed as complete in this release.

## Security and data
- Provider credentials are encrypted with a Fernet key derived from `DASHBOARD_ACCESS_KEY`.
- The API never returns credential contents.
- `setup.sh` preserves an existing `.env`; Compose named volumes are not deleted by `stop.sh` (no `-v`).
- Do not use broad administrator tokens in production. Prefer least-privilege credentials.

## Validation
Static validation performed for this package: Python compilation, JavaScript syntax, shell syntax, YAML parsing and ZIP integrity. No live provider API tests or runtime test against the user's VM were performed.
