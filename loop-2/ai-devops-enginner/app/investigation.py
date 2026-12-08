import json
import docker
import httpx
from . import config

async def collect_evidence(alert):
    labels = alert.get('labels') or {}
    annotations = alert.get('annotations') or {}
    parts = [
        'Alert payload:', json.dumps(alert, indent=2)[:7000],
        '\nDocker container inventory:'
    ]
    try:
        client = docker.from_env()
        for c in client.containers.list(all=True)[:100]:
            try:
                c.reload()
                parts.append(f'- name={c.name}; status={c.status}; image={','.join(c.image.tags) or 'untagged'}')
                if c.status != 'running' and (c.name == labels.get('service') or c.name == 'demo-web'):
                    logs = c.logs(tail=100, timestamps=True).decode('utf-8','replace')
                    parts.append(f'Recent logs for {c.name}:\n{logs[:6000]}')
            except Exception as exc:
                parts.append(f'- inspect error: {exc}')
    except Exception as exc:
        parts.append(f'Docker inspection unavailable: {exc}')
    async with httpx.AsyncClient(timeout=8) as client:
        for title, query in [
            ('Prometheus targets','up'),
            ('Demo web HTTP probe', 'probe_success{job="demo-web"}'),
            ('Host CPU percent','100 - (avg by(instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)'),
            ('Host memory percent','(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100')
        ]:
            try:
                r=await client.get(f'{config.PROMETHEUS_URL}/api/v1/query',params={'query':query})
                r.raise_for_status(); parts.append(f'\n{title}: {json.dumps(r.json().get("data",{}).get("result",[]))[:5000]}')
            except Exception as exc: parts.append(f'\n{title} unavailable: {exc}')
    return '\n'.join(parts)
