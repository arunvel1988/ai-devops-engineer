# UADE v18 — Universal Provider Onboarding

## Included

- Retains the v16 Docker, Kind/Kubernetes and GitHub incident workflows, dashboards, focused log views, Ollama model configuration and approval-gated execution.
- Retains v17 encrypted provider connection registry for Kubernetes and CI/CD.
- Kubernetes connection endpoint is now always visible and required. The entered API server endpoint is applied to the Kubernetes client for connection testing and resource discovery.
- CI/CD endpoint field remains visible for all providers. GitHub defaults to the public API endpoint when the field is blank; GitLab, Azure DevOps and Jenkins use their configured base/organization URL.
- Adds resource discovery for Kubernetes (cluster version, nodes, namespaces, deployments, pods, services and events), GitHub (visible repositories and Actions workflows), GitLab (membership projects and recent pipelines), Azure DevOps (projects, repositories and pipelines), and Jenkins (jobs).
- Adds selection persistence so operators can choose resource IDs to monitor later.
- Credentials remain encrypted at rest and are not returned by connection APIs.
- Stop script asks for two confirmations, runs `docker compose down` without `-v`, then deletes the configured Kind cluster. `.env` and named volumes are preserved.

## Important capability boundary

A connection test and resource discovery do not automatically enable provider monitoring, webhook ingestion, AI incident investigation or remediation for every provider. The existing GitHub and Kind incident pipelines remain the operational integrations carried forward from v16. The new GitLab, Azure DevOps and Jenkins paths provide credential testing and resource discovery/selection; their provider-specific event subscriptions, normalized incident ingestion, focused log retrieval and action adapters still need implementation before they can be described as end-to-end integrated. Selected resources are stored but are not yet automatically activated for monitoring.

## Validation

This package is statically validated (Python compilation, JavaScript syntax, shell syntax, YAML parsing and ZIP integrity). It has not been runtime-tested against external GitLab, Azure DevOps, Jenkins or Kubernetes accounts, nor against the user's live Docker host.
