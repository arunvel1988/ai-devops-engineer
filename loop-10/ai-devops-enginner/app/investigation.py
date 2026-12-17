import json
import io
import zipfile
import docker
import httpx
from . import config

async def collect_evidence(alert):
    """Collect timestamped Docker and Prometheus evidence for the affected service."""
    from datetime import datetime, timezone
    labels = alert.get('labels') or {}; annotations = alert.get('annotations') or {}
    target = str(alert.get('service') or labels.get('container') or labels.get('service') or '')
    parts = [f"Evidence captured at: {datetime.now(timezone.utc).isoformat()}", 'Alert payload:', json.dumps(alert, indent=2)[:7000], '\nDocker inventory and targeted diagnostics:']
    try:
        from .diagnostics import diagnose_container, summarize
        import asyncio
        if target and target.startswith('uade-direct'):
            live = summarize(await asyncio.to_thread(diagnose_container, target))
            if live: parts.insert(0, live + '\n')
    except Exception as exc: parts.insert(0, f'Live diagnostics unavailable: {str(exc)[:160]}\n')
    try:
        client=docker.from_env()
        for c in client.containers.list(all=True)[:100]:
            try:
                c.reload(); attrs=c.attrs; state=attrs.get('State',{}); cfg=attrs.get('Config',{})
                ports=attrs.get('NetworkSettings',{}).get('Ports') or {}
                parts.append(f"- name={c.name}; id={c.short_id}; image={cfg.get('Image')}; status={c.status}; exit_code={state.get('ExitCode')}; oom_killed={state.get('OOMKilled')}; health={(state.get('Health') or {}).get('Status','not-configured')}; restart_count={attrs.get('RestartCount',0)}; started={state.get('StartedAt')}; ports={json.dumps(ports)}")
                # Collect logs from the affected service whether it is running or stopped.
                if (target and (c.name == target or target in c.name)) or c.name in ('uade-direct-demo-web','uade-direct-cpu-demo','uade-direct-mem-demo'):
                    logs=c.logs(tail=100,timestamps=True).decode('utf-8','replace')
                    parts.append(f"\nRecent logs for {c.name} (last 100 lines):\n{logs[-9000:]}")
                    try:
                        stats=c.stats(stream=False); mem=stats.get('memory_stats',{}); usage=mem.get('usage'); limit=mem.get('limit')
                        cpu=stats.get('cpu_stats',{}); pre=stats.get('precpu_stats',{})
                        parts.append(f"Stats for {c.name}: memory_usage={usage}; memory_limit={limit}; cpu_stats={json.dumps(cpu)[:1600]}; previous_cpu_stats={json.dumps(pre)[:1200]}")
                    except Exception as exc: parts.append(f"Stats for {c.name} unavailable: {exc}")
            except Exception as exc: parts.append(f'- inspect error: {exc}')
    except Exception as exc: parts.append(f'Docker inspection unavailable: {exc}')
    queries=[
      ('Prometheus targets','up'),('Demo web HTTP probe','probe_success{job="demo-web"}'),
      ('Host CPU percent','100 - (avg by(instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)'),
      ('Host memory percent','(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100'),
      ('Root filesystem usage percent','(1 - (node_filesystem_avail_bytes{fstype!~"tmpfs|overlay|squashfs",mountpoint="/"} / node_filesystem_size_bytes{fstype!~"tmpfs|overlay|squashfs",mountpoint="/"})) * 100'),
      ('Linux load average (1m)','node_load1'),
      ('Container CPU rates','topk(10, rate(container_cpu_usage_seconds_total{image!=""}[5m]))'),
      ('Container memory usage','topk(10, container_memory_working_set_bytes{image!=""})')]
    async with httpx.AsyncClient(timeout=8) as client:
        for title,query in queries:
            try:
                r=await client.get(f'{config.PROMETHEUS_URL}/api/v1/query',params={'query':query}); r.raise_for_status()
                parts.append(f'\n{title}: {json.dumps(r.json().get("data",{}).get("result",[]))[:6000]}')
            except Exception as exc: parts.append(f'\n{title} unavailable: {exc}')
    repo=(labels.get('custom',labels) if isinstance(labels,dict) else {}).get('github_repo') or labels.get('github_repo')
    run_id=(labels.get('custom',labels) if isinstance(labels,dict) else {}).get('github_run_id') or labels.get('github_run_id')
    if repo and run_id:
        if config.GITHUB_TOKEN:
            gh_headers={'Authorization':f'Bearer {config.GITHUB_TOKEN}','Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'}
            async with httpx.AsyncClient(timeout=25,follow_redirects=True) as gh:
                try:
                    run=await gh.get(f'https://api.github.com/repos/{repo}/actions/runs/{run_id}',headers=gh_headers); run.raise_for_status()
                    parts.append('\nGitHub Actions run metadata: '+json.dumps(run.json())[:7000])
                    logs=await gh.get(f'https://api.github.com/repos/{repo}/actions/runs/{run_id}/logs',headers=gh_headers); logs.raise_for_status()
                    with zipfile.ZipFile(io.BytesIO(logs.content)) as archive:
                        for name in archive.namelist()[:12]:
                            if not name.endswith('/'):
                                text=archive.read(name).decode('utf-8','replace'); parts.append(f'\nGitHub Actions log {name}:\n{text[-9000:]}')
                except Exception as exc: parts.append(f'\nGitHub Actions evidence could not be fetched: {exc}')
        else: parts.append(f'\nGitHub Actions evidence requested for {repo} run {run_id}, but GITHUB_TOKEN is not configured.')
    return '\n'.join(parts)
