"""Read-only live container diagnostics: resource use, limits and the processes inside a container.
No function here changes anything. Only fixed, allowlisted read-only commands are ever run."""
import docker

def _cpu_cores_used(stats):
    cpu = stats.get('cpu_stats', {}) or {}; pre = stats.get('precpu_stats', {}) or {}
    d_cpu = (cpu.get('cpu_usage', {}).get('total_usage', 0) or 0) - (pre.get('cpu_usage', {}).get('total_usage', 0) or 0)
    d_sys = (cpu.get('system_cpu_usage', 0) or 0) - (pre.get('system_cpu_usage', 0) or 0)
    ncpu = cpu.get('online_cpus') or len(cpu.get('cpu_usage', {}).get('percpu_usage') or []) or 1
    return (d_cpu / d_sys) * ncpu if d_sys > 0 and d_cpu >= 0 else 0.0

def diagnose_container(name):
    """Return a structured diagnosis of one running container (CPU, memory, limits, top processes)."""
    client = docker.from_env()
    c = client.containers.get(name); c.reload()
    st = c.attrs.get('State', {}); host = c.attrs.get('HostConfig', {})
    out = {'container': c.name, 'status': c.status, 'oom_killed': st.get('OOMKilled'),
           'restart_count': c.attrs.get('RestartCount', 0), 'image': c.attrs.get('Config', {}).get('Image')}
    if c.status != 'running':
        out['note'] = 'Container is not running; no live process data.'
        return out
    stats = c.stats(stream=False)
    cores_limit = (host.get('NanoCpus') or 0) / 1e9 or None
    cores_used = _cpu_cores_used(stats)
    mem = stats.get('memory_stats', {}) or {}
    cache = (mem.get('stats') or {}).get('inactive_file', 0) or (mem.get('stats') or {}).get('cache', 0) or 0
    mem_used = max((mem.get('usage') or 0) - cache, 0); mem_limit = mem.get('limit') or 0
    out.update({
        'cpu_cores_used': round(cores_used, 3), 'cpu_cores_limit': cores_limit,
        'cpu_percent_of_limit': round(cores_used / cores_limit * 100, 1) if cores_limit else None,
        'memory_used_mb': round(mem_used / 1048576, 1), 'memory_limit_mb': round(mem_limit / 1048576, 1) if mem_limit else None,
        'memory_percent_of_limit': round(mem_used / mem_limit * 100, 1) if mem_limit else None,
        'pids': (stats.get('pids_stats') or {}).get('current')})
    procs = []
    try:  # docker top: host-side ps filtered to this container's cgroup; works on minimal images
        top = c.top(ps_args='-eo pid,user,pcpu,pmem,rss,etime,args')
        titles = [t.upper() for t in top.get('Titles', [])]
        for row in top.get('Processes', []) or []:
            r = dict(zip(titles, row))
            try:
                procs.append({'pid': r.get('PID'), 'user': r.get('USER'), 'cpu': float(r.get('%CPU', 0) or 0),
                              'mem_percent': float(r.get('%MEM', 0) or 0), 'rss_mb': round(int(r.get('RSS', 0) or 0) / 1024, 1),
                              'uptime': r.get('ELAPSED'), 'command': str(r.get('COMMAND', ''))[:140]})
            except Exception:
                continue
    except Exception as exc:
        out['process_error'] = str(exc)[:200]
    procs.sort(key=lambda p: (p['cpu'], p['rss_mb']), reverse=True)
    out['top_processes'] = procs[:8]
    out['process_count'] = len(procs)
    try:  # fixed read-only command inside the container: cgroup CPU throttling counters
        res = c.exec_run(['sh', '-c', 'cat /sys/fs/cgroup/cpu.stat 2>/dev/null | grep -E "nr_throttled|throttled_usec"'], demux=False)
        if res.exit_code == 0 and res.output:
            out['cgroup_throttling'] = res.output.decode('utf-8', 'replace').strip()[:200]
    except Exception:
        pass
    return out

def summarize(d):
    """One compact human-readable block for LLM evidence and chat."""
    if not d: return ''
    if d.get('note'): return f"{d['container']}: {d['note']}"
    lines = [f"LIVE DIAGNOSTICS for {d['container']} (status={d['status']}, restarts={d.get('restart_count')}, oom_killed={d.get('oom_killed')})"]
    if d.get('cpu_cores_used') is not None:
        lim = d.get('cpu_cores_limit'); pct = d.get('cpu_percent_of_limit')
        lines.append(f"CPU now: {d['cpu_cores_used']} cores" + (f" of {lim} core limit ({pct}%)" if lim else " (no CPU limit)"))
    if d.get('memory_used_mb') is not None:
        lines.append(f"Memory now: {d['memory_used_mb']} MB" + (f" of {d['memory_limit_mb']} MB limit ({d['memory_percent_of_limit']}%)" if d.get('memory_limit_mb') else ''))
    for p in (d.get('top_processes') or [])[:5]:
        lines.append(f"  PID {p['pid']} user={p['user']} cpu={p['cpu']}% mem={p['mem_percent']}% rss={p['rss_mb']}MB up={p['uptime']} cmd={p['command']}")
    if d.get('cgroup_throttling'): lines.append('Throttling: ' + d['cgroup_throttling'].replace('\n', '; '))
    return '\n'.join(lines)

def enrich_proposal(alert, data, diag, stop_allowed):
    """Deterministically attach diagnostics and, for CPU/memory alerts, replace a vague MONITOR verdict
    with a concrete finding naming the process. Remediation still requires human approval."""
    if not diag or diag.get('note') or diag.get('cpu_cores_used') is None: return data
    data['diagnostics'] = diag
    name = alert.get('alertname'); top = (diag.get('top_processes') or [None])[0]
    over_cpu = name == 'ContainerHighCPU' and (diag.get('cpu_percent_of_limit') or 0) >= 70
    over_mem = name == 'ContainerHighMemory' and (diag.get('memory_percent_of_limit') or 0) >= 70
    if over_cpu or over_mem:
        what = (f"CPU at {diag['cpu_cores_used']} cores ({diag.get('cpu_percent_of_limit')}% of limit)" if over_cpu
                else f"memory at {diag['memory_used_mb']} MB ({diag.get('memory_percent_of_limit')}% of limit)")
        who = f"Top process: PID {top['pid']} `{top['command']}` using {top['cpu']}% CPU / {top['rss_mb']} MB." if top else 'Process list unavailable.'
        data['status'] = 'ACTION_REQUIRED'
        data['summary'] = f"{diag['container']} is over its limit: {what}."[:300]
        data['likely_cause'] = who
        data['confidence'] = 'HIGH' if top else 'MEDIUM'
        data['recommended_action'] = f"Stop or restart {diag['container']} after approval; investigate PID {top['pid']} first." if top else f"Review {diag['container']} resource use."
        facts = [f"Measured live: {what}."] + ([who] if top else [])
        data['facts'] = facts + [f for f in (data.get('facts') or []) if f not in facts][:2]
        data['commands'] = [f"docker top {diag['container']}", f"docker stats --no-stream {diag['container']}"]
        if diag['container'] in stop_allowed and not data.get('action_proposal'):
            data['action_proposal'] = {'action_type': 'docker_stop_container', 'target': diag['container'],
                                       'rationale': (who + ' ' + what)[:380]}
            data['approval_required'] = True
    return data
