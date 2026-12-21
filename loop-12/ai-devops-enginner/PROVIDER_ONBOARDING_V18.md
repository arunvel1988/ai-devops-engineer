# Provider onboarding in UADE v18

## Kubernetes
1. Select Kind, EKS, GKE, AKS, OpenShift or Other Kubernetes.
2. Enter a connection name, environment and Kubernetes API server URL (required for every provider).
3. Paste kubeconfig YAML using a least-privilege identity.
4. Save, test, then discover resources.
5. Select resource IDs and save the selection.

The configured API server URL overrides the server URL in the kubeconfig for UADE's test/discovery client. The kubeconfig still supplies TLS and authentication material. Ensure the API endpoint is reachable from the UADE container and its certificate is valid for the endpoint hostname.

## CI/CD
- GitHub: optional API URL (defaults to `https://api.github.com`), token, visible repositories and Actions workflows.
- GitLab: GitLab base URL, token, membership projects and recent pipelines.
- Azure DevOps: organization URL, PAT, projects, repositories and pipelines.
- Jenkins: base URL, username and API token, jobs.

Save a connection, test it, discover resources, select the IDs and save the selection. Discovery is bounded to avoid unbounded API calls (for example, GitHub/GitLab workflow/pipeline expansion is limited to the first 50 repositories/projects).

## Current integration boundary
The existing GitHub and Kind incident workflows remain intact. The other CI/CD providers currently support authentication tests and resource discovery/selection; they do not yet have complete event ingestion, log investigation and remediation action adapters. Do not treat a saved connection as proof that incidents are being monitored.
