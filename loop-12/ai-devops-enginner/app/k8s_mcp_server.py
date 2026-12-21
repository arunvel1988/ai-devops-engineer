"""Small Kubernetes MCP-compatible JSON-RPC server for UADE.
Implements initialize, tools/list and tools/call over HTTP POST /mcp.
Read-only investigation tools only; remediation remains in the approval-gated UADE API.
"""
import os, json, logging
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

log = logging.getLogger('uade-kubernetes-mcp')
app = FastAPI(title='UADE Kubernetes MCP Server')

TOOLS = [
 {"name":"list_pods","description":"List pods in a namespace or across all namespaces. Returns phase, container states, image names and restart counts.","inputSchema":{"type":"object","properties":{"context":{"type":"string","description":"Optional kubeconfig context name; selects the target cluster."},"namespace":{"type":"string"}},"required":[]}},
 {"name":"get_pod_details","description":"Get detailed pod specification, image references, container states, conditions and node placement.","inputSchema":{"type":"object","properties":{"context":{"type":"string","description":"Optional kubeconfig context name; selects the target cluster."},"namespace":{"type":"string"},"name":{"type":"string"}},"required":["namespace","name"]}},
 {"name":"get_pod_events","description":"Get recent Kubernetes events for a specific pod. Useful for image pull, scheduling, probe and mount errors.","inputSchema":{"type":"object","properties":{"context":{"type":"string","description":"Optional kubeconfig context name; selects the target cluster."},"namespace":{"type":"string"},"name":{"type":"string"}},"required":["namespace","name"]}},
 {"name":"get_deployment","description":"Inspect a deployment including desired/ready replicas, pod template, container image, imagePullPolicy, resources and rollout conditions.","inputSchema":{"type":"object","properties":{"context":{"type":"string","description":"Optional kubeconfig context name; selects the target cluster."},"namespace":{"type":"string"},"name":{"type":"string"}},"required":["namespace","name"]}},
 {"name":"get_pod_logs","description":"Fetch bounded current or previous logs. This may fail when a container never started; use pod events and status in that case.","inputSchema":{"type":"object","properties":{"context":{"type":"string","description":"Optional kubeconfig context name; selects the target cluster."},"namespace":{"type":"string"},"name":{"type":"string"},"container":{"type":"string"},"previous":{"type":"boolean"}},"required":["namespace","name"]}},
 {"name":"list_nodes","description":"List node readiness, taints, conditions and Kubernetes version to check whether scheduling problems are cluster-wide.","inputSchema":{"type":"object","properties":{"context":{"type":"string","description":"Optional kubeconfig context name; selects the target cluster."}},"required":[]}},
]

def _apis(context=None):
    from kubernetes import config, client
    path=os.getenv('KUBECONFIG','/root/.kube/config')
    # Explicit context enables one MCP server to target multiple contexts in a
    # merged kubeconfig. The caller must pass the intended context on each call.
    config.load_kube_config(config_file=path, context=context or None)
    return client.CoreV1Api(), client.AppsV1Api()

def _safe(v):
    return str(v or '')[:253] and not any(c in str(v or '') for c in '\n;|`$')

def call_tool(name, args):
    context=args.get('context')
    core, apps = _apis(context=context)
    ns=str(args.get('namespace','default')); resource=str(args.get('name',''))
    if name in ('get_pod_details','get_pod_events','get_deployment','get_pod_logs') and (not _safe(ns) or not _safe(resource)):
        raise ValueError('Invalid namespace or resource name')
    if name=='list_pods':
        rows=core.list_namespaced_pod(ns,limit=200).items if ns else core.list_pod_for_all_namespaces(limit=300).items
        return [{'name':p.metadata.name,'namespace':p.metadata.namespace,'phase':p.status.phase,'node':p.spec.node_name,'containers':[{'name':c.name,'image':c.image} for c in (p.spec.containers or [])], 'statuses':[{'name':s.name,'ready':s.ready,'restarts':s.restart_count,'state':s.state.to_dict() if s.state else {}} for s in (p.status.container_statuses or [])]} for p in rows]
    if name=='get_pod_details':
        p=core.read_namespaced_pod(resource,ns)
        owners=[{'kind':o.kind,'name':o.name,'uid':o.uid} for o in (p.metadata.owner_references or [])]
        deployment_name=None
        rs_owner=next((o for o in owners if o['kind']=='ReplicaSet'),None)
        if rs_owner:
            try:
                rs=apps.read_namespaced_replica_set(rs_owner['name'],ns)
                dep_owner=next((o for o in (rs.metadata.owner_references or []) if o.kind=='Deployment'),None)
                deployment_name=dep_owner.name if dep_owner else None
            except Exception:
                deployment_name=None
        return {'name':p.metadata.name,'namespace':ns,'phase':p.status.phase,'node':p.spec.node_name,'pod_ip':p.status.pod_ip,'owner_references':owners,'deployment_name':deployment_name,'containers':[{'name':c.name,'image':c.image,'image_pull_policy':c.image_pull_policy,'resources':c.resources.to_dict() if c.resources else {}} for c in (p.spec.containers or [])], 'container_statuses':[{'name':s.name,'ready':s.ready,'restarts':s.restart_count,'state':s.state.to_dict() if s.state else {},'last_state':s.last_state.to_dict() if s.last_state else {}} for s in (p.status.container_statuses or [])], 'conditions':[c.to_dict() for c in (p.status.conditions or [])]}
    if name=='get_pod_events':
        ev=core.list_namespaced_event(ns,field_selector=f'involvedObject.name={resource}',limit=100)
        return [{'type':e.type,'reason':e.reason,'message':e.message,'count':e.count,'last_timestamp':str(e.last_timestamp or e.event_time or e.metadata.creation_timestamp)} for e in sorted(ev.items,key=lambda x:x.last_timestamp or x.event_time or x.metadata.creation_timestamp,reverse=True)[:50]]
    if name=='get_deployment':
        d=apps.read_namespaced_deployment(resource,ns)
        return {'name':d.metadata.name,'namespace':ns,'desired_replicas':d.spec.replicas,'ready_replicas':d.status.ready_replicas or 0,'available_replicas':d.status.available_replicas or 0,'selector':d.spec.selector.match_labels if d.spec.selector else {},'containers':[{'name':c.name,'image':c.image,'image_pull_policy':c.image_pull_policy,'resources':c.resources.to_dict() if c.resources else {}} for c in (d.spec.template.spec.containers or [])],'conditions':[c.to_dict() for c in (d.status.conditions or [])]}
    if name=='get_pod_logs':
        return core.read_namespaced_pod_log(resource,ns,container=str(args.get('container') or '') or None,previous=bool(args.get('previous',False)),tail_lines=100)[:12000]
    if name=='list_nodes':
        return [{'name':n.metadata.name,'conditions':[{'type':c.type,'status':c.status,'reason':c.reason,'message':c.message} for c in (n.status.conditions or [])],'taints':[t.to_dict() for t in (n.spec.taints or [])],'kubelet_version':n.status.node_info.kubelet_version if n.status.node_info else None} for n in core.list_node().items]
    raise ValueError(f'Unknown tool: {name}')

@app.post('/mcp')
async def mcp(request: Request):
    body=await request.json(); method=body.get('method'); params=body.get('params') or {}; rid=body.get('id')
    if method=='initialize':
        result={'protocolVersion':params.get('protocolVersion','2024-11-05'),'capabilities':{'tools':{}},'serverInfo':{'name':'uade-kubernetes-mcp','version':'1.0.0'}}
    elif method=='notifications/initialized':
        return JSONResponse(status_code=202,content={})
    elif method=='tools/list':
        result={'tools':TOOLS}
    elif method=='tools/call':
        try:
            output=call_tool(str(params.get('name','')),params.get('arguments') or {})
            result={'content':[{'type':'text','text':json.dumps(output,default=str)}],'isError':False}
        except Exception as exc:
            result={'content':[{'type':'text','text':f'{type(exc).__name__}: {str(exc)[:1800]}'}],'isError':True}
    else:
        return JSONResponse({'jsonrpc':'2.0','id':rid,'error':{'code':-32601,'message':f'Method not found: {method}'}})
    return {'jsonrpc':'2.0','id':rid,'result':result}

@app.get('/health')
async def health(): return {'status':'ok','server':'uade-kubernetes-mcp','tools':len(TOOLS)}
