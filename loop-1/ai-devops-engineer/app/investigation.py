import docker
from . import config

def collect_evidence(work_item):
    evidence = [
        f"Plane work item: {work_item.get('identifier', work_item.get('id', 'unknown'))}",
        f"Title: {work_item.get('name', '')}",
        "This investigation started after the alert had already been created in Plane and assigned to the AI DevOps Engineer."
    ]
    try:
        client = docker.from_env()
        evidence.append("\nDocker container inventory:")
        for container in client.containers.list(all=True)[:100]:
            try:
                container.reload()
                evidence.append(
                    f"- name={container.name}; status={container.status}; "
                    f"image={','.join(container.image.tags) or 'untagged'}"
                )
                if container.status != "running":
                    logs = container.logs(tail=80, timestamps=True).decode("utf-8", "replace")
                    evidence.append(f"Recent logs for {container.name}:\n{logs[:5000]}")
            except Exception as exc:
                evidence.append(f"- container inspection error: {exc}")
    except Exception as exc:
        evidence.append(f"Docker inspection unavailable: {exc}")

    try:
        import requests
        response = requests.get("http://prometheus:9090/api/v1/query",
                                params={"query": "probe_success{job='demo-web'}"}, timeout=8)
        response.raise_for_status()
        evidence.append("Prometheus demo-web probe query: " + response.text[:4000])
    except Exception as exc:
        evidence.append(f"Prometheus query unavailable: {exc}")

    try:
        import requests
        response = requests.get("http://prometheus:9090/api/v1/query",
                                params={"query": "up"}, timeout=8)
        response.raise_for_status()
        evidence.append("Prometheus target status: " + response.text[:4000])
    except Exception as exc:
        evidence.append(f"Prometheus target query unavailable: {exc}")

    return "\n".join(evidence)
