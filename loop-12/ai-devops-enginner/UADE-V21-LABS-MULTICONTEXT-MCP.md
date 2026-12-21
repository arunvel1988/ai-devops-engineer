# UADE v21 – Kubernetes Labs and Multi-context MCP

## Included
- Kubernetes Labs page at `/kubernetes/labs` with four isolated failure simulations: ImagePullBackOff, CrashLoopBackOff, OOMKilled and unavailable replicas.
- Executable scripts under `labs/kubernetes/` plus namespace cleanup.
- Kubernetes MCP tools accept an optional `context` argument to select a named context in the mounted kubeconfig. The AI investigation prompt instructs the model to keep using the incident's selected context.
- Existing Kind default remains the default kubeconfig context; existing Docker/GitHub and approval workflows are retained from v20.

## Run labs
Run from the project root, after verifying `kubectl config current-context` points to a disposable test cluster:

```bash
./labs/kubernetes/create-imagepullbackoff.sh
./labs/kubernetes/create-crashloop.sh
./labs/kubernetes/create-oomkilled.sh
./labs/kubernetes/create-replicas-mismatch.sh
./labs/kubernetes/cleanup.sh
```

Each scenario has its own namespace. OOM simulation is resource-intensive. Node-level failure simulation is intentionally omitted because it can disrupt a cluster.

## Multi-cluster scope / honest limitation
The MCP server can target multiple named contexts already present in the kubeconfig file mounted into the MCP container. It does **not yet** dynamically retrieve/decrypt arbitrary saved connection records from the provider-connection database or automatically synchronize credentials into MCP. That deeper connection-registry integration remains future work. Do not treat a connection as MCP-ready merely because its UI record exists.

## Validation
Static validation only; no live cluster or Ollama runtime test is claimed.
