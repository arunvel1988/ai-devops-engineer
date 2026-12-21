# UADE v16 – Kubernetes In-Page Logs & Focused AI Evidence

## What's new

- Kubernetes Engineer now has an in-page pod log viewer; operators do not need to open a terminal or switch to kubectl just to inspect container output.
- Each pod row has a **View logs** action. The viewer supports container selection, current logs, previous-container logs (useful after restarts), refresh, and text filtering.
- Log retrieval is on demand through an authenticated Kubernetes API endpoint. The endpoint validates the namespace, pod and selected container and bounds the requested tail to 20–1,000 lines.
- Common bearer credentials, token/password/secret assignments, GitHub tokens and private-key blocks are redacted before logs are returned to the browser or included in AI evidence.
- Kubernetes inventory no longer downloads pod logs for every unhealthy pod. This keeps dashboard refreshes light.
- AI investigation now receives a deterministic, failure-focused evidence bundle: unhealthy pod/container states, warning events, unavailable deployment replicas, failed jobs, unbound PVCs, and bounded current/previous log excerpts for a small number of unhealthy pods.
- Automatic Kubernetes incident tickets use the same focused evidence collector and include bounded log excerpts for the affected pod.
- Full raw log archives are not sent wholesale to the LLM. Operators can inspect additional log lines in the in-page viewer when needed.
- GitHub v15 in-page workflow logs and focused AI evidence are retained. Docker, approval gates, Kind setup and existing model configuration are retained.

## Kubernetes log and diagnosis flow

1. Refresh cluster inventory without downloading container logs.
2. Select **View logs** on a pod to fetch its selected container's recent output.
3. Select another container or toggle **Previous container** to inspect the last terminated instance after a restart.
4. Search/filter displayed lines in the same Kubernetes Engineer page.
5. When AI investigation is requested, collect live inventory and warning events, identify unhealthy resources, and fetch only bounded current/previous log tails for a limited number of unhealthy pods.
6. Redact common secret patterns and send the structured evidence bundle to the configured model.
7. Display the diagnosis and supporting evidence. No Kubernetes mutation is performed by diagnosis.

## Install / update

Extract the complete ZIP over a separate working copy or follow your normal release update process. Keep your existing `.env`, kubeconfig and Docker volumes. Rebuild the agent and worker images using the project's normal `./start.sh` workflow if required. Do not run `docker compose down -v`.

## Notes and limitations

- The viewer reads regular containers. Ephemeral-container log support is not included in this release.
- Kubernetes API RBAC must permit `get` on pods and `get` on pods/log in the relevant namespaces. The configured service account/kubeconfig should follow least privilege.
- The AI evidence collector uses bounded excerpts and deterministic health heuristics. Unusual failure patterns may require opening the full in-page logs and asking a more targeted question.
- Secret redaction is pattern-based and cannot guarantee detection of every secret format. Review output before sharing externally.
- Static checks do not replace runtime validation against the user's Kind cluster, Kubernetes RBAC, Ollama models and Docker Compose stack.
