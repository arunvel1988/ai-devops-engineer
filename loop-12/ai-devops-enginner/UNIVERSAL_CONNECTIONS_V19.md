# Universal connection model

Kind and GitHub are the initial/default connections, not hardcoded provider restrictions.

- Add multiple Kubernetes clusters at `/kubernetes/connections`.
- Add multiple CI/CD connections at `/ci/connections`.
- Kubernetes providers: Kind, EKS, GKE, AKS, OpenShift and generic Kubernetes.
- CI/CD providers: GitHub Actions, GitLab CI/CD, Azure DevOps and Jenkins.
- Every Kubernetes connection has a visible API Server Endpoint field.
- Each connection has its own identity, endpoint, encrypted credentials, environment, test status and selected resource IDs.
- Adding another connection does not replace existing connections.

Provider-specific full incident ingestion and remediation are incremental capabilities. Consult `UADE-V19-RELEASE-NOTES.md` for the exact current boundary.
