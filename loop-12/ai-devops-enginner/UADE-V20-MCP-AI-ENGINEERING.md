# UADE v20 – MCP-driven AI Kubernetes investigation

## What changed

- Added a dedicated `kubernetes-mcp` Docker Compose service.
- The service exposes an MCP JSON-RPC endpoint at `http://kubernetes-mcp:8765/mcp` and implements `initialize`, `tools/list`, and `tools/call`.
- Read-only tools: `list_pods`, `get_pod_details`, `get_pod_events`, `get_deployment`, `get_pod_logs`, and `list_nodes`.
- Automatic Kubernetes incident investigation now uses an AI tool-calling loop: the model chooses MCP tools, receives their live results, and reasons again before returning a diagnosis and proposed solution.
- The manual Kubernetes diagnose endpoint also uses the same MCP tool loop.
- The tool-call loop is bounded (maximum six model turns; up to four tool calls per turn). No cluster changes are executed during investigation.
- Pre-start failures such as `ErrImagePull` and `ImagePullBackOff` no longer trigger futile application-log requests. The AI is directed to inspect pod events and the deployment's image reference instead.
- Warning-event evidence is scoped to namespaces/resources associated with unhealthy pods to reduce unrelated cluster noise.

## Security model

- MCP investigation tools are read-only.
- Existing approval-gated Kubernetes action endpoints remain the only route for remediation.
- No arbitrary shell tool is exposed to the model.
- MCP server uses the project's existing kubeconfig mount.

## Important current scope

This release wires the Kubernetes MCP server to the project's current `./kubeconfig` context (the default Kind lab). The multi-provider connection registry exists in the prior release, but dynamic per-connection credential/context routing into MCP tools is not completed in this release. Do not treat EKS/GKE/AKS/OpenShift connections as operational through the AI MCP tool layer until that adapter routing is implemented and tested.

CI/CD providers beyond the existing GitHub workflow similarly require their own MCP tool adapters and incident ingestion before they can be considered fully autonomous.

## Rebuild and start

```bash
./check.sh
./start.sh
```

The compose stack builds the MCP service from the same project image. Verify it with:

```bash
docker compose ps kubernetes-mcp
docker compose logs --tail=100 kubernetes-mcp
```

The MCP health endpoint is internal to the Compose network at `http://kubernetes-mcp:8765/health`.
