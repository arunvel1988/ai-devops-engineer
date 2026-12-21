# UADE Kubernetes Engineer Agent

The Kubernetes specialist is integrated into the UADE coordinator application at `/kubernetes`.

## What it does in this release

### Live, read-only cluster investigation

- Connects using the mounted kubeconfig (`./kubeconfig`) or an in-cluster service account.
- Inventories nodes and Ready conditions; pods, container readiness/restarts and node placement; deployments, ReplicaSets, StatefulSets and DaemonSets; Services, Ingresses; Jobs and CronJobs; PVC status; and recent Kubernetes events.
- Fetches recent logs for unhealthy/restarting pods to help diagnose `CrashLoopBackOff`, `ImagePullBackOff`, failed probes and application startup failures.
- Filters the view by namespace.
- Uses the configured UADE LLM provider to explain evidence, separate facts from hypotheses, propose read-only diagnostic commands, recommend a repair plan and explain risks/rollback.

### Approval-gated operations

The `/api/k8s/actions/execute` endpoint requires both the dashboard key and the separate UADE approval key. The UI asks for confirmation before invoking it. Supported operations in this release:

- Restart a Deployment (patches the pod template restart annotation).
- Scale a Deployment (0–50 replicas).
- Roll back a Deployment to the previous ReplicaSet template when history exists.
- Delete a named Pod (a controller may recreate it).

These are real cluster mutations. Review namespace, resource name, expected impact and rollback before approving. A successful API response means the request was accepted, not that the workload is healthy; verify rollout and application health afterwards.

## Setup

A Kubernetes cluster is not bundled inside the UADE application. For a first-time local lab, `./setup.sh` installs `kubectl` and Kind on Ubuntu and creates a two-node Kind cluster named `uade-lab` by default. It creates a dedicated project-local `./kubeconfig` for the agent and publishes the Kind API on the configured host port (`K8S_LAB_API_PORT`, default `6445`). Docker Compose adds `host.docker.internal:host-gateway` to the agent so the container can reach the host-published API. The generated kubeconfig includes the matching TLS server name.

The Kubernetes lab configuration is visible in `.env`:

```dotenv
K8S_LAB_ENABLED=true
K8S_LAB_CLUSTER_NAME=uade-lab
K8S_LAB_API_PORT=6445
KUBECONFIG_PATH=./kubeconfig
```

To use a different cluster, place its kubeconfig at `./kubeconfig` before running setup, or set `K8S_LAB_ENABLED=false` and provide a valid kubeconfig. The API endpoint and any referenced certificate/key files must be reachable from inside the agent container. Keep the file private; it is mounted read-only at `/root/.kube/config`.

After starting, `./start.sh` runs `kubectl get nodes` inside the agent container and reports connectivity. You can independently verify it with:

```bash
docker compose exec agent kubectl config current-context
docker compose exec agent kubectl get nodes -o wide
docker compose exec agent kubectl get pods -A
```

Open `http://YOUR_UADE_HOST:8000/kubernetes`. Use the same dashboard access key as the Command Center. The Kubernetes Python client, `kubectl` and Helm are installed in the agent image.

## API

- `GET /api/k8s/namespaces` — namespaces visible to the configured identity.
- `GET /api/k8s/overview?namespace=default` — live resource inventory and evidence.
- `POST /api/k8s/diagnose` — collect evidence and ask the configured AI model to investigate a question.
- `POST /api/k8s/actions/execute` — execute one of the four supported actions; requires `X-Dashboard-Key` and `X-Approval-Key`.

## RBAC and security

Kubernetes permissions are controlled by the identity in `./kubeconfig`. Start with read-only permissions for `get`, `list`, and `watch` on pods, nodes, events, deployments, ReplicaSets, StatefulSets, DaemonSets, Services, Ingresses, PVCs, Jobs and CronJobs, plus `get` on pods/log. Do not grant `cluster-admin` just to make the dashboard work.

Only grant the mutation permissions required for the actions you intend to use: `patch` on deployments and deployments/scale, and `delete` on pods. Scope write permissions to specific namespaces with Role/RoleBinding wherever possible. The current UI has a separate UADE approval-key gate, but Kubernetes RBAC remains the final authority. Keep `./kubeconfig` private, never commit it, and protect the UADE dashboard/API with network controls and HTTPS.

## Important scope boundary

This is the first Kubernetes specialist release, not a claim that every Kubernetes engineering task is automated. It diagnoses common workload, scheduling, rollout, networking/service, ingress, event and storage symptoms from available evidence, and performs the four explicit approved operations above. It does not yet apply arbitrary YAML/Helm charts, edit ConfigMaps or Secrets, create namespaces, manage RBAC, install operators, perform cluster upgrades, run `kubectl exec`, change CNI/CSI configuration, or autonomously modify network policies. Those should be added as separately validated tools with least-privilege permissions, dry-run/plan previews, approval and post-change verification.


## Expanded Kubernetes Engineer capabilities (v10)

### Read-only investigation and inventory
- Cluster, namespace, node, workload, pod, event and container-log inventory.
- CNI-oriented diagnosis from node conditions, system-network pods, networking DaemonSet readiness and warning events.
- CSI/storage diagnosis from CSIDriver objects, StorageClasses, PVs, PVCs and warning events.
- NetworkPolicy, Service/Ingress, RBAC role and binding inventory.
- Cluster upgrade assessment using observed Kubernetes version and node versions. This is a preflight/planning feature, not an automatic control-plane upgrade: upgrade procedures are provider- and distribution-specific.

### Approved operations
- Deployment restart, scale, rollback and pod deletion.
- Helm list/history (read-only); install/upgrade, rollback and uninstall (approval required).
- Server-side dry-run validation and apply for standard Kubernetes resources and installed CRDs/custom resources. Apply uses the connected identity’s Kubernetes RBAC permissions and requires explicit UADE approval.
- AI manifest repair suggestions are candidate-only. Review and server-side validate the result before applying.
- ConfigMap and Secret create/update/delete (approval required; secret values are not echoed in responses).
- Node cordon/uncordon/drain (approval required; drain requires an explicit second confirmation).

### Runtime requirements
- `kubectl` and Helm 3.16.4 are installed in the agent image; `setup.sh` also installs host `kubectl` and Kind when missing.
- With the default first-run configuration, `setup.sh` provisions a two-node Kind cluster and creates the agent kubeconfig. The file is mounted read-only into the agent.
- The connected Kubernetes identity must have the exact RBAC permissions needed for the requested action. Use a dedicated least-privilege service account/kubeconfig; do not use cluster-admin for routine operation.
- `./setup.sh` generates `GITHUB_WEBHOOK_SECRET` if missing, alongside the other generated credentials.

### Operational safety and limits
- Every mutation endpoint requires both the UADE dashboard key and the UADE approval key. UI confirmation is an additional guard, not a substitute for access control.
- Helm charts can execute chart-defined hooks and create cluster resources. Review chart provenance and values before approving.
- Manifest apply accepts arbitrary Kubernetes API resources and installed custom resources (CRDs), up to 1 MiB per request. It does not install a CRD automatically unless that CRD is part of the submitted manifest and the identity is authorized. Server-side dry-run and explicit approval are required.
- Kubernetes control-plane upgrades, managed control-plane changes, CNI/CSI driver replacement and cloud-provider operations are not run automatically. UADE collects evidence and prepares a version/provider-aware plan; the operator must perform provider-specific maintenance with a tested backup and rollback procedure.
- CNI/CSI diagnosis is evidence-based but cannot prove packet flow or storage backend health from Kubernetes API objects alone. Use provider/plugin-specific diagnostics for deeper checks.
- Do not expose the dashboard publicly without TLS, authentication controls, network restrictions and an audited access path. Keep `.env` and `kubeconfig` private.


## Automatic monitoring and ticket pipeline (UADE v13)

- `kube-state-metrics` runs as a Docker Compose service using the agent kubeconfig.
- Prometheus scrapes `kube-state-metrics:8080` and evaluates `prometheus/kubernetes-alerts.yml`.
- Alertmanager posts pod alerts to `/alertmanager` on the UADE agent.
- Pod alerts are routed to `app.k8s_auto_incidents.scan_and_investigate`, which gathers live Kubernetes evidence, creates a deduplicated incident, and asks the Kubernetes Engineer model for a diagnosis.
- The worker also scans the Kubernetes API every `K8S_AUTO_SCAN_SECONDS` seconds as a fallback. Both paths use `kubernetes:<namespace>:<pod>` as the active incident fingerprint.
- The Kubernetes scanner closes a ticket only after a later live API scan verifies that the workload is healthy.

Prometheus alert rules include CrashLoopBackOff, ImagePullBackOff/ErrImagePull, Pending, OOMKilled, deployment replica mismatch and NotReady node conditions.
