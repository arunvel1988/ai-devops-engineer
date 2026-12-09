import json
import io
import zipfile
import docker
import httpx
from . import config

async def collect_evidence(alert):
    labels = alert.get('labels') or {}
    annotations = alert.get('annotations') or {}
    ticket_labels = labels.get('custom', labels) if isinstance(labels, dict) else {}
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
            ('Host memory percent','(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100'),
            ('Linux filesystem usage percent','(1 - (node_filesystem_avail_bytes{fstype!~"tmpfs|overlay|squashfs",mountpoint!="/var/lib/docker"} / node_filesystem_size_bytes{fstype!~"tmpfs|overlay|squashfs",mountpoint!="/var/lib/docker"})) * 100'),
            ('Linux load average (1m)','node_load1'),
            ('CPU test container usage percent of quota','100 * sum by(name) (rate(container_cpu_usage_seconds_total{name=~".*uade-cpu-demo.*", image!=""}[1m])) / on(name) max by(name) (container_spec_cpu_quota{name=~".*uade-cpu-demo.*", image!=""} / container_spec_cpu_period{name=~".*uade-cpu-demo.*", image!=""})')
        ]:
            try:
                r=await client.get(f'{config.PROMETHEUS_URL}/api/v1/query',params={'query':query})
                r.raise_for_status(); parts.append(f'\n{title}: {json.dumps(r.json().get("data",{}).get("result",[]))[:5000]}')
            except Exception as exc: parts.append(f'\n{title} unavailable: {exc}')
    repo = ticket_labels.get('github_repo') or labels.get('github_repo')
    run_id = ticket_labels.get('github_run_id') or labels.get('github_run_id')
    if repo and run_id:
        if config.GITHUB_TOKEN:
            gh_headers={'Authorization':f'Bearer {config.GITHUB_TOKEN}','Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'}
            async with httpx.AsyncClient(timeout=25,follow_redirects=True) as gh:
                try:
                    run=await gh.get(f'https://api.github.com/repos/{repo}/actions/runs/{run_id}',headers=gh_headers)
                    run.raise_for_status(); parts.append('\nGitHub Actions run metadata: '+json.dumps(run.json())[:7000])
                    logs=await gh.get(f'https://api.github.com/repos/{repo}/actions/runs/{run_id}/logs',headers=gh_headers)
                    logs.raise_for_status()
                    with zipfile.ZipFile(io.BytesIO(logs.content)) as archive:
                        for name in archive.namelist()[:12]:
                            if not name.endswith('/'):
                                text=archive.read(name).decode('utf-8','replace')
                                parts.append(f'\nGitHub Actions log {name}:\n{text[-9000:]}')
                except Exception as exc: parts.append(f'\nGitHub Actions evidence could not be fetched: {exc}')
        else:
            parts.append('\nGitHub Actions log fetch requested for '+str(repo)+' run '+str(run_id)+', but GITHUB_TOKEN is not configured. Paste the log output into the ticket description or configure a read-only token.')
    return '\n'.join(parts)
