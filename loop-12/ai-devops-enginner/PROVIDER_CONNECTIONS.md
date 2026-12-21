# Provider Connections

Open **Provider Connections** from the UADE Command Center or visit `/connections`.

## Kubernetes

Choose Kind, EKS, GKE, AKS, OpenShift or Other Kubernetes, paste the kubeconfig YAML, save, then use **Test connection**. UADE validates access by listing cluster nodes and namespaces. The kubeconfig is encrypted in PostgreSQL and never returned by the API.

## CI/CD

- GitHub: access token; validates `/user`.
- GitLab: token and optional base URL (defaults to gitlab.com); validates `/api/v4/user`.
- Azure DevOps: organization URL and PAT; validates visible projects.
- Jenkins: base URL, username and API token; validates `/api/json`.

## Scope in this release

This is a provider connection registry and authentication test UI. It does not yet attach newly registered providers to the existing v16 incident pipelines. Current operational paths remain the local Kubernetes kubeconfig and GitHub Actions integration. Provider-specific event/webhook intake, resource normalization, logs and action adapters are subsequent implementation work.

## Credential encryption

Fernet encryption uses a key derived from `DASHBOARD_ACCESS_KEY`. Keep that key stable and backed up. If it is changed, existing encrypted credentials cannot be decrypted; re-enter those credentials after rotating the dashboard key.
