# UADE v21.2 – Kubernetes image-pull diagnosis and Docker monitoring fix

## Changes

- Docker monitoring now reads the configured image reference from the container's inspected `Config.Image` field. It no longer dereferences `container.image.tags`, which can trigger a separate image-inspect request and fail with 404 when a container references an image that has since been removed.
- Agent and worker explicitly use `unix:///var/run/docker.sock`; both retain the host Docker socket bind mount.
- Kubernetes failure evidence now retains each unhealthy pod's image references.
- Kubernetes auto-incidents generate a deterministic, UI-compatible diagnosis for image pull failures even if the LLM or MCP tool-calling provider is unavailable.
- Only the exact intentionally broken v21 lab fixture (`uade-lab-imagepull` + `nginx:uade-invalid-test`) is automatically corrected to `nginx:stable-alpine`. The Deployment is patched through the Kubernetes API and the rollout is polled; the incident is marked resolved only when desired replicas are Ready and the observed generation catches up.
- Production image-pull failures are diagnosed but are not changed automatically. The correct production image cannot safely be guessed; the proposal directs the engineer to validate the release reference or approve a rollback to a known-good ReplicaSet.
- Optional AI/MCP analysis failure no longer causes the evidence-backed incident to be marked `failed`; a deterministic fallback proposal is saved instead.

## Rebuild

```bash
docker-compose up -d --build --force-recreate agent worker
```

## Validate

```bash
curl -fsS http://localhost:8000/health
curl -fsS -H "X-Dashboard-Key: $DASHBOARD_ACCESS_KEY" http://localhost:8000/api/monitoring/containers
```

The second command must be run in a shell where `DASHBOARD_ACCESS_KEY` is set to the same value as the UADE `.env` setting. Check socket access with:

```bash
docker compose exec agent sh -lc 'test -S /var/run/docker.sock && echo "Docker socket mounted"'
docker compose exec worker sh -lc 'test -S /var/run/docker.sock && echo "Docker socket mounted"'
```

## Lab test

```bash
./labs/kubernetes/cleanup.sh
./labs/kubernetes/create-imagepullbackoff.sh
```

Wait for the UADE Kubernetes scanner (default interval: 60 seconds). For this dedicated lab namespace only, UADE changes the known intentionally invalid image to `nginx:stable-alpine`, waits for the Deployment rollout, and records the result in the incident ticket. Confirm with:

```bash
kubectl get deploy,pods -n uade-lab-imagepull -o wide
kubectl describe deploy -n uade-lab-imagepull
```

This lab auto-fix is deliberately narrow. It is not a blanket policy to replace production images with `latest` or another guessed tag.
