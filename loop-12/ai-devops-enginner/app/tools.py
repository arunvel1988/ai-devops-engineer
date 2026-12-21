"""Read-only DevOps tool registry exposed through the provider-neutral tool-calling adapter.
No tool in this module performs an infrastructure change.
"""
import json
import httpx
import docker
from . import config

TOOL_DEFINITIONS = [
 {"type":"function","function":{"name":"docker_list_containers","description":"List Docker containers with state, health, restart count and published ports.","parameters":{"type":"object","properties":{"include_stopped":{"type":"boolean","description":"Include stopped containers"}},"required":[]}}},
 {"type":"function","function":{"name":"docker_inspect_container","description":"Inspect one Docker container, including state, health, exit code and restart count.","parameters":{"type":"object","properties":{"name":{"type":"string"}},"required":["name"]}}},
 {"type":"function","function":{"name":"docker_container_logs","description":"Read recent logs from a Docker container. Read-only.","parameters":{"type":"object","properties":{"name":{"type":"string"},"tail":{"type":"integer","minimum":1,"maximum":200}},"required":["name"]}}},
 {"type":"function","function":{"name":"prometheus_instant_query","description":"Run a read-only Prometheus instant query. Use known metrics and short expressions.","parameters":{"type":"object","properties":{"query":{"type":"string","maxLength":500}},"required":["query"]}}},
 {"type":"function","function":{"name":"docker_container_diagnostics","description":"Live read-only diagnosis of one running container: CPU and memory now vs limits and the top processes inside it.","parameters":{"type":"object","properties":{"name":{"type":"string"}},"required":["name"]}}},
 {"type":"function","function":{"name":"host_health_snapshot","description":"Get current host CPU, memory, filesystem usage and load from Prometheus.","parameters":{"type":"object","properties":{},"required":[]}}}
]

async def execute_tool(name, args):
    if name == "docker_list_containers":
        client=docker.from_env(); rows=[]
        for c in client.containers.list(all=bool(args.get('include_stopped',True)))[:80]:
            c.reload(); st=c.attrs.get('State',{})
            rows.append({"name":c.name,"id":c.short_id,"image":c.attrs.get('Config',{}).get('Image'),"status":c.status,"health":(st.get('Health') or {}).get('Status'),"exit_code":st.get('ExitCode'),"restart_count":c.attrs.get('RestartCount',0),"ports":c.attrs.get('NetworkSettings',{}).get('Ports')})
        return {"containers":rows,"count":len(rows)}
    if name == "docker_inspect_container":
        c=docker.from_env().containers.get(str(args['name'])); c.reload(); st=c.attrs.get('State',{})
        return {"name":c.name,"id":c.short_id,"image":c.attrs.get('Config',{}).get('Image'),"status":c.status,"state":st,"restart_count":c.attrs.get('RestartCount',0),"ports":c.attrs.get('NetworkSettings',{}).get('Ports'),"labels":c.labels}
    if name == "docker_container_logs":
        tail=max(1,min(int(args.get('tail',80)),200)); c=docker.from_env().containers.get(str(args['name']))
        return {"name":c.name,"tail":tail,"logs":c.logs(tail=tail,timestamps=True).decode('utf-8','replace')[-14000:]}
    if name == "docker_container_diagnostics":
        import asyncio
        from .diagnostics import diagnose_container
        return await asyncio.to_thread(diagnose_container, str(args['name']))
    if name == "prometheus_instant_query":
        query=str(args['query']).strip()
        if not query or len(query)>500: raise ValueError('Invalid Prometheus query length')
        async with httpx.AsyncClient(timeout=8) as client:
            r=await client.get(f'{config.PROMETHEUS_URL}/api/v1/query',params={'query':query}); r.raise_for_status()
            return {"query":query,"result":r.json().get('data',{}).get('result',[])[:40]}
    if name == "host_health_snapshot":
        queries={"cpu_percent":"100 - (avg(rate(node_cpu_seconds_total{mode=\"idle\"}[5m])) * 100)","memory_percent":"(1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes) * 100","filesystem_percent":"(1 - node_filesystem_avail_bytes{fstype!~\"tmpfs|overlay|squashfs\",mountpoint=\"/\"} / node_filesystem_size_bytes{fstype!~\"tmpfs|overlay|squashfs\",mountpoint=\"/\"}) * 100","load_1m":"node_load1"}
        result={}
        async with httpx.AsyncClient(timeout=8) as client:
            for key,q in queries.items():
                try:
                    r=await client.get(f'{config.PROMETHEUS_URL}/api/v1/query',params={'query':q}); r.raise_for_status(); rows=r.json().get('data',{}).get('result',[])
                    result[key]=float(rows[0]['value'][1]) if rows else None
                except Exception as exc: result[key]={"error":str(exc)[:180]}
        return result
    raise ValueError(f'Tool not allowed: {name}')
