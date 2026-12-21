import asyncio, json, logging, uuid, re
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException, Header
from fastapi.responses import FileResponse
from psycopg.types.json import Jsonb
import httpx
from . import config
from .db import init_db, connect, add_event
from .investigation import collect_evidence
from .llm import analyse, generate_deliverable
from .ci_intelligence import router as ci_router
from .kubernetes_agent import router as kubernetes_router
from .k8s_auto_incidents import scan_and_investigate
from .provider_connections import router as connections_router, init_provider_db, seed_default_connections

logging.basicConfig(level=logging.INFO)
log=logging.getLogger('uade-incident-manager')
app=FastAPI(title='Universal AI DevOps Engineer Incident Manager')
app.include_router(ci_router)
app.include_router(kubernetes_router)
app.include_router(connections_router)
DASHBOARD=Path(__file__).resolve().parent.parent/'dashboard'/'index.html'
COMMAND_CENTER=Path(__file__).resolve().parent.parent/'dashboard'/'command-center.html'
PROJECTS_DASHBOARD=Path(__file__).resolve().parent.parent/'dashboard'/'projects.html'

def auth_dashboard(key):
    if not config.DASHBOARD_ACCESS_KEY or key != config.DASHBOARD_ACCESS_KEY:
        raise HTTPException(401,'Dashboard access key is missing or invalid')
def auth_approval(key):
    if not config.APPROVAL_API_KEY or key != config.APPROVAL_API_KEY:
        raise HTTPException(401,'Invalid or missing approval key')


def save_incident_knowledge(conn, identifier):
    row=conn.execute("SELECT title,service,alert_name,proposal,remediation,resolution,evidence FROM incidents WHERE identifier=%s",(identifier,)).fetchone()
    if not row: return False
    try: proposal=json.loads(row[3] or '{}')
    except Exception: proposal={}
    root_cause=str(proposal.get('likely_cause','')) if isinstance(proposal,dict) else ''
    resolution=str(row[4] or row[5] or '')
    conn.execute("""INSERT INTO incident_knowledge(incident_identifier,title,service,alert_name,root_cause,resolution,evidence)
      VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(incident_identifier) DO UPDATE SET title=EXCLUDED.title,service=EXCLUDED.service,alert_name=EXCLUDED.alert_name,root_cause=EXCLUDED.root_cause,resolution=EXCLUDED.resolution,evidence=EXCLUDED.evidence""",
      (identifier,row[0] or '',row[1] or '',row[2] or '',root_cause,resolution,str(row[6] or '')[:12000]))
    conn.execute("UPDATE incidents SET knowledge_saved_at=now() WHERE identifier=%s",(identifier,))
    return True


def validate_action_target(action_type, target):
    allowed={
      'docker_restart_container':config.ALLOWED_RESTART_CONTAINERS,
      'docker_stop_container':config.ALLOWED_STOP_CONTAINERS,
      'docker_start_container':config.ALLOWED_START_CONTAINERS,
    }
    if action_type not in allowed: raise HTTPException(400,'Unsupported action type')
    if target not in allowed[action_type]: raise HTTPException(403,f'{target} is not allowlisted for {action_type}')


async def notify_event(identifier,event,state,summary=''):
    if not config.N8N_EVENT_WEBHOOK_URL or not config.N8N_WEBHOOK_KEY: return
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            response = await c.post(config.N8N_EVENT_WEBHOOK_URL,headers={'X-UADE-Key':config.N8N_WEBHOOK_KEY},json={'identifier':identifier,'event':event,'state':state,'summary':summary[:1200]})
            if response.status_code == 401:
                log.error('n8n event webhook rejected X-UADE-Key (401). Re-import workflows with ./n8n-workflow.sh after ./setup.sh.')
            else:
                response.raise_for_status()
    except Exception as exc: log.warning('n8n event notification failed: %s',exc)

async def wait_for_probe(timeout=60):
    deadline=asyncio.get_running_loop().time()+timeout
    async with httpx.AsyncClient(timeout=4) as c:
        while asyncio.get_running_loop().time()<deadline:
            try:
                r=await c.get(f'{config.PROMETHEUS_URL}/api/v1/query',params={'query':'probe_success{job="demo-web"}'})
                r.raise_for_status(); rows=r.json().get('data',{}).get('result',[])
                if rows and float(rows[0]['value'][1])==1.0: return True
            except Exception as exc: log.info('Waiting for HTTP probe recovery: %s',exc)
            await asyncio.sleep(5)
    return False

async def wait_for_container_alert_clear(container_name, timeout=90):
    deadline=asyncio.get_running_loop().time()+timeout
    query=f'ALERTS{{alertname=~"ContainerHighCPU|ContainerHighMemory",container="{container_name}",alertstate="firing"}}'
    async with httpx.AsyncClient(timeout=4) as c:
        while asyncio.get_running_loop().time()<deadline:
            try:
                r=await c.get(f'{config.PROMETHEUS_URL}/api/v1/query',params={'query':query})
                r.raise_for_status(); rows=r.json().get('data',{}).get('result',[])
                if not rows: return True
            except Exception as exc: log.info('Waiting for container CPU alert to clear: %s',exc)
            await asyncio.sleep(5)
    return False

async def investigate(identifier):
    with connect() as c:
        row=c.execute('SELECT alert_name,service,summary,description,labels,annotations,ticket_type,title,project,assignee,priority,created_by,source FROM incidents WHERE identifier=%s',(identifier,)).fetchone()
        if not row: return
        c.execute("UPDATE incidents SET status='investigating',processing_started_at=COALESCE(processing_started_at,now()),updated_at=now(),error=NULL WHERE identifier=%s",(identifier,))
        add_event(c,identifier,'investigation_started','AI agent started collecting Docker and Prometheus evidence.')
    alert={'alertname':row[0],'service':row[1],'summary':row[2],'description':row[3],'labels':row[4],'annotations':row[5],'ticket_type':row[6],'title':row[7],'project':row[8],'assignee':row[9],'priority':row[10],'created_by':row[11],'source':row[12]}
    try:
        evidence=await collect_evidence(alert)
        search_text=' '.join(str(alert.get(k,'')) for k in ('title','summary','service','description','alertname'))
        with connect() as c:
            related=c.execute("SELECT incident_identifier,title,root_cause,resolution,ts_rank(search_vector,plainto_tsquery('english',%s)) AS rank FROM incident_knowledge WHERE search_vector @@ plainto_tsquery('english',%s) ORDER BY rank DESC LIMIT 3",(search_text,search_text)).fetchall() if search_text.strip() else []
        if related:
            evidence += '\n\nSIMILAR VERIFIED HISTORICAL INCIDENTS (reference only; verify against current evidence):\n' + '\n'.join(f'- {r[0]} | {r[1]} | cause={r[2]} | resolution={r[3]}' for r in related)
        proposal=await analyse(alert,evidence)
        try:
            proposal_data=json.loads(proposal)
        except Exception:
            proposal_data={}
        try:
            from .diagnostics import diagnose_container, enrich_proposal
            tgt=str(alert.get('service') or (alert.get('labels') or {}).get('container') or '')
            if tgt.startswith('uade-direct') and alert.get('alertname') in {'ContainerHighCPU','ContainerHighMemory'}:
                diag=await asyncio.to_thread(diagnose_container,tgt)
                proposal_data=enrich_proposal(alert,proposal_data,diag,config.ALLOWED_STOP_CONTAINERS)
                proposal=json.dumps(proposal_data,ensure_ascii=False,default=str)
        except Exception as exc: log.warning('Live diagnostics enrichment failed: %s',exc)
        has_action=bool(proposal_data.get('action_proposal'))
        is_alert=alert.get('source')=='alert' and alert.get('alertname') in {'DemoWebDown','ContainerHighCPU','ContainerHighMemory'}
        final_ai_state='awaiting_approval' if is_alert and has_action else 'analysis_ready'
        degraded=proposal_data.get('status')=='INFORMATION_NEEDED' and not has_action
        with connect() as c:
            c.execute("UPDATE incidents SET status=%s,evidence=%s,proposal=%s,processing_started_at=NULL,next_attempt_at=NULL,updated_at=now() WHERE identifier=%s",(final_ai_state,evidence,proposal,identifier))
            detail='Evidence saved; AI analysis was unavailable. No remediation was proposed.' if degraded else ('AI investigation completed. Waiting for human approval.' if final_ai_state=='awaiting_approval' else 'AI provider investigation completed.')
            add_event(c,identifier,'investigation_completed' if not degraded else 'investigation_degraded',detail)
        await notify_event(identifier,'investigation_completed' if not degraded else 'investigation_degraded',final_ai_state,'Evidence saved; no automatic remediation was proposed.' if degraded else 'AI investigation completed.')
        log.info('Investigation %s for %s (degraded=%s)', 'saved' if degraded else 'completed', identifier, degraded)
    except Exception as exc:
        log.exception('Investigation failed for %s',identifier)
        with connect() as c:
            row=c.execute("SELECT attempt_count FROM incidents WHERE identifier=%s",(identifier,)).fetchone()
            attempts=int(row[0] or 1) if row else 3
            retry=attempts < 3
            c.execute("UPDATE incidents SET status=%s,error=%s,processing_started_at=NULL,next_attempt_at=CASE WHEN %s THEN now() + make_interval(secs => %s) ELSE NULL END,updated_at=now() WHERE identifier=%s",('queued' if retry else 'failed',str(exc)[:4000],retry,15*attempts,identifier))
            add_event(c,identifier,'investigation_retry_scheduled' if retry else 'investigation_failed',f'Attempt {attempts}: {str(exc)}')
        await notify_event(identifier,'investigation_retry' if retry else 'investigation_failed','queued' if retry else 'failed',str(exc))

@app.on_event('startup')
async def startup():
    for attempt in range(30):
        try:
            init_db()
            init_provider_db()
            seed_default_connections()
            with connect() as db:
                db.execute('''CREATE TABLE IF NOT EXISTS ci_investigations (id BIGSERIAL PRIMARY KEY, owner TEXT NOT NULL, repo TEXT NOT NULL, run_id BIGINT NOT NULL, status TEXT, conclusion TEXT, run_url TEXT, evidence JSONB NOT NULL DEFAULT '{}'::jsonb, diagnosis JSONB NOT NULL DEFAULT '{}'::jsonb, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(), UNIQUE(owner,repo,run_id))''')
            break
        except Exception:
            if attempt==29: raise
            await asyncio.sleep(2)
@app.get('/')
async def command_center_home(): return FileResponse(COMMAND_CENTER)

@app.get('/tickets')
@app.get('/monitoring')
@app.get('/knowledge')
async def home(): return FileResponse(DASHBOARD)

@app.get('/connections')
async def connections_home(): return FileResponse(Path(__file__).resolve().parent.parent/'dashboard'/'connections.html')

@app.get('/kubernetes/connections')
async def kubernetes_connections_home():
    return FileResponse(Path(__file__).resolve().parent.parent/'dashboard'/'connections.html')

@app.get('/kubernetes/labs')
async def kubernetes_labs_home():
    return FileResponse(Path(__file__).resolve().parent.parent/'dashboard'/'kubernetes-labs.html')

@app.get('/ci/connections')
async def ci_connections_home():
    return FileResponse(Path(__file__).resolve().parent.parent/'dashboard'/'connections.html')

@app.get('/projects')
async def projects_home(): return FileResponse(PROJECTS_DASHBOARD)

CHAT_PAGE=Path(__file__).resolve().parent.parent/'dashboard'/'chat.html'
@app.get('/chat')
async def chat_home(): return FileResponse(CHAT_PAGE)

@app.post('/api/chat')
async def api_chat(request:Request,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    body=await request.json()
    msg=str(body.get('message','')).strip()
    if not msg: raise HTTPException(400,'Message is required')
    from .chat import ask
    try: tz=int(body.get('tz_offset_minutes',0))
    except Exception: tz=0
    return await ask(msg,body.get('history') or [],max(-840,min(840,tz)))

@app.get('/api/monitoring/containers')
async def monitoring_containers(x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    try:
        import docker
        client=docker.from_env()
        rows=[]
        warnings=[]
        for c in client.containers.list(all=True):
            try:
                c.reload()
                ports=[]
                for container_port, bindings in (c.attrs.get('NetworkSettings',{}).get('Ports') or {}).items():
                    for binding in bindings or []:
                        ports.append(f"{binding.get('HostIp','0.0.0.0')}:{binding.get('HostPort')} → {container_port}")
                state=c.attrs.get('State',{})
                # Use Config.Image from container inspect. Accessing c.image.tags
                # performs a separate /images/<id>/json call and fails when the
                # container's original image has since been pruned.
                configured_image=(c.attrs.get('Config',{}).get('Image') or 'unknown')
                rows.append({'id':c.short_id,'name':c.name,'image':configured_image,
                    'status':c.status,'health':(state.get('Health') or {}).get('Status',''),'started_at':state.get('StartedAt',''),
                    'created':c.attrs.get('Created',''),'ports':ports,'restart_count':c.attrs.get('RestartCount',0),'labels':c.labels})
            except docker.errors.NotFound:
                warnings.append(f"Container {getattr(c,'name','unknown')} disappeared during inspection and was skipped.")
        rows.sort(key=lambda x:(x['status']!='running',x['name'].lower()))
        return {'containers':rows,'total':len(rows),'running':sum(x['status']=='running' for x in rows),
                'stopped':sum(x['status']!='running' for x in rows),'source':'Docker Engine','warnings':warnings}
    except Exception as exc:
        raise HTTPException(503,f'Docker monitoring unavailable: {str(exc)[:500]}')
@app.get('/health')
async def health():
    return {'status':'ok','database':'connected','llm_configured':bool(config.LLM_BASE_URL), 'llm_provider':config.LLM_PROVIDER_NAME,'n8n_configured':bool(config.N8N_APPROVAL_WEBHOOK_URL),'role':'universal-devops-work-management-and-ai-investigation','worker':'separate-container','tool_calling':True,'knowledge_base':'postgres-full-text','project_orchestration':True,'ai_employees':True,'autonomy_mode':config.AUTONOMY_MODE}

@app.post('/alertmanager')
async def alertmanager(request:Request):
    payload=await request.json(); results=[]
    for alert in payload.get('alerts',[]):
        status=alert.get('status','firing'); labels=alert.get('labels') or {}; ann=alert.get('annotations') or {}
        # Pod-level Kubernetes alerts go straight to the Kubernetes Engineer.
        # It gathers live pod logs/events/specs and creates the canonical
        # kubernetes:<namespace>:<pod> ticket. The periodic worker scan uses the
        # same fingerprint, preventing duplicate tickets.
        if status == 'firing' and labels.get('source') == 'kubernetes' and labels.get('pod'):
            await scan_and_investigate(namespace=labels.get('namespace'), pod_name=labels.get('pod'), alert_name=labels.get('alertname'))
            results.append({'status':'routed_to_kubernetes_engineer','pod':f"{labels.get('namespace','default')}/{labels.get('pod')}",'ai_investigation':'started'})
            continue
        fingerprint=alert.get('fingerprint') or json.dumps([labels,ann],sort_keys=True)
        name=labels.get('alertname','UnknownAlert'); service=labels.get('container',labels.get('service',labels.get('instance','unknown')))
        alert_priority={'critical':'critical','warning':'medium','info':'low'}.get(labels.get('severity','warning'),'medium')
        if status=='resolved':
            with connect() as c:
                row=c.execute("UPDATE incidents SET status='resolved',ticket_status='done',resolved_at=now(),updated_at=now(),resolution='Alertmanager reported recovery.' WHERE fingerprint=%s AND status <> 'resolved' RETURNING identifier",(fingerprint,)).fetchone()
                if row: add_event(c,row[0],'alert_resolved','Alertmanager sent a resolved notification.')
            results.append({'status':'resolved','identifier':row[0] if row else None}); continue
        with connect() as c:
            row=c.execute("""INSERT INTO incidents(fingerprint,status,severity,alert_name,service,summary,description,labels,annotations,ticket_type,title,project,assignee,ticket_status,priority,created_by,source)
                VALUES (%s,'queued',%s,%s,%s,%s,%s,%s,%s,'incident',%s,'Observability','AI DevOps Engineer','todo',%s,'Alertmanager','alert')
                ON CONFLICT (fingerprint) WHERE status <> 'resolved'
                DO UPDATE SET updated_at=now(),severity=EXCLUDED.severity,summary=EXCLUDED.summary
                RETURNING id,identifier,(xmax=0) AS inserted""",
                (fingerprint,labels.get('severity','warning'),name,service,ann.get('summary',name),ann.get('description',''),Jsonb(labels),Jsonb(ann),ann.get('summary',name),alert_priority)).fetchone()
            dbid,identifier,inserted=row
            if not identifier:
                identifier=f'INC-{dbid:06d}'; c.execute('UPDATE incidents SET identifier=%s WHERE id=%s',(identifier,dbid))
            if inserted: add_event(c,identifier,'incident_created',f'{name}: {ann.get("summary","")}')
        if inserted:
            await notify_event(identifier,'ticket_created','queued',f'{name}: {ann.get("summary","")}')
            log.info('Created incident ticket %s from Alertmanager alert %s',identifier,name)
            results.append({'ticket_created':True,'identifier':identifier,'status':'queued'})
        else:
            results.append({'ticket_created':False,'duplicate':True,'identifier':identifier,'status':'already_active'})
    return {'received':len(payload.get('alerts',[])),'results':results}

@app.get('/api/dashboard/overview')
async def overview(x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    with connect() as c:
        rows=c.execute("""SELECT identifier,status,severity,alert_name,service,summary,description,proposal,evidence,remediation,resolution,created_at,updated_at,resolved_at,error,ticket_type,title,project,assignee,ticket_status,priority,created_by,due_date,tags,source
        FROM incidents ORDER BY created_at DESC LIMIT 250""").fetchall()
        events=c.execute("SELECT incident_identifier,event,detail,created_at FROM incident_events ORDER BY created_at DESC LIMIT 300").fetchall()
    jobs=[]
    for r in rows:
        jobs.append({'identifier':r[0],'state':r[1],'severity':r[2],'alert_name':r[3],'service':r[4],'summary':r[5],'description':r[6],'proposal':r[7],'detail':r[8],'remediation':r[9],'resolution':r[10],'created_at':r[11].isoformat() if r[11] else None,'updated_at':r[12].isoformat() if r[12] else None,'resolved_at':r[13].isoformat() if r[13] else None,'error':r[14] or '', 'type':r[15], 'title':r[16] or r[5], 'project':r[17], 'assignee':r[18], 'ticket_status':r[19], 'priority':r[20], 'created_by':r[21], 'due_date':r[22].isoformat() if r[22] else None, 'tags':r[23] or [], 'source':r[24]})
    metrics={k:None for k in ['probe_success','host_cpu','host_memory','cpu_demo']}
    qs={'probe_success':'probe_success{job="demo-web"}','host_cpu':'100 - (avg by(instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)','host_memory':'(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100','cpu_demo':'100 * sum by(name) (rate(container_cpu_usage_seconds_total{name=~".*uade-direct-cpu-demo.*", image!=""}[1m])) / on(name) max by(name) (container_spec_cpu_quota{name=~".*uade-direct-cpu-demo.*", image!=""} / container_spec_cpu_period{name=~".*uade-direct-cpu-demo.*", image!=""})'}
    async with httpx.AsyncClient(timeout=3) as c:
        for key,q in qs.items():
            try:
                r=await c.get(f'{config.PROMETHEUS_URL}/api/v1/query',params={'query':q}); r.raise_for_status(); result=r.json().get('data',{}).get('result',[])
                if result: metrics[key]=float(result[0]['value'][1])
            except Exception: pass
    counts={'total':len(jobs),'awaiting_approval':0,'investigating':0,'resolved':0,'failed':0,'open':0,'todo':0,'in_progress':0,'blocked':0,'done':0}
    for j in jobs:
        if j['state']=='awaiting_approval': counts['awaiting_approval']+=1
        if j['state'] in ('queued','investigating'): counts['investigating']+=1
        if j['state']=='resolved': counts['resolved']+=1
        if j['state']=='failed': counts['failed']+=1
        if j['state'] != 'resolved' and j['ticket_status'] != 'done': counts['open']+=1
        if j['ticket_status'] in counts: counts[j['ticket_status']]+=1
    return {'jobs':jobs,'counts':counts,'metrics':metrics,'events':[{'identifier':e[0],'event':e[1],'detail':e[2],'created_at':e[3].isoformat()} for e in events], 'services':{'database':True,'ollama':bool(config.LLM_BASE_URL) and config.LLM_PROVIDER_NAME.strip().lower()=='ollama','ai_provider':bool(config.LLM_BASE_URL),'n8n':bool(config.N8N_APPROVAL_WEBHOOK_URL)}}

@app.get('/api/knowledge/search')
async def knowledge_search(q:str='',x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    if not q.strip():
        with connect() as c:
            rows=c.execute("SELECT incident_identifier,title,service,alert_name,root_cause,resolution,created_at FROM incident_knowledge ORDER BY created_at DESC LIMIT 30").fetchall()
    else:
        with connect() as c:
            rows=c.execute("SELECT incident_identifier,title,service,alert_name,root_cause,resolution,created_at FROM incident_knowledge WHERE search_vector @@ plainto_tsquery('english',%s) ORDER BY ts_rank(search_vector,plainto_tsquery('english',%s)) DESC LIMIT 30",(q,q)).fetchall()
    return {'items':[{'identifier':r[0],'title':r[1],'service':r[2],'alert_name':r[3],'root_cause':r[4],'resolution':r[5],'created_at':r[6].isoformat()} for r in rows],'count':len(rows)}

@app.post('/api/tickets/{identifier}/knowledge')
async def save_ticket_to_knowledge(identifier:str,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    with connect() as c:
        if not c.execute("SELECT 1 FROM incidents WHERE identifier=%s",(identifier,)).fetchone(): raise HTTPException(404,'Ticket not found')
        saved=save_incident_knowledge(c,identifier)
        add_event(c,identifier,'knowledge_saved','Ticket added to the incident knowledge base.')
    return {'identifier':identifier,'saved':saved}

@app.get('/api/tickets/{identifier}/proposals')
async def list_action_proposals(identifier:str,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    with connect() as c:
        rows=c.execute("SELECT id,action_type,target,parameters,rationale,risk,rollback,status,requested_by,created_at,expires_at,result FROM action_proposals WHERE ticket_identifier=%s ORDER BY created_at DESC",(identifier,)).fetchall()
    return {'proposals':[{'id':r[0],'action_type':r[1],'target':r[2],'parameters':r[3],'rationale':r[4],'risk':r[5],'rollback':r[6],'status':r[7],'requested_by':r[8],'created_at':r[9].isoformat(),'expires_at':r[10].isoformat(),'result':r[11]} for r in rows]}

@app.post('/api/tickets/{identifier}/proposals')
async def create_action_proposal(identifier:str,request:Request,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key); body=await request.json()
    action_type=str(body.get('action_type','')); target=str(body.get('target','')).strip()
    validate_action_target(action_type,target)
    risk=str(body.get('risk','MEDIUM')).upper()
    if risk not in {'LOW','MEDIUM','HIGH'}: raise HTTPException(400,'Invalid risk level')
    params=body.get('parameters') or {}
    if not isinstance(params,dict): raise HTTPException(400,'parameters must be an object')
    with connect() as c:
        if not c.execute('SELECT 1 FROM incidents WHERE identifier=%s',(identifier,)).fetchone(): raise HTTPException(404,'Ticket not found')
        row=c.execute("""INSERT INTO action_proposals(ticket_identifier,action_type,target,parameters,rationale,risk,rollback,requested_by)
          VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id,expires_at""",(identifier,action_type,target,Jsonb(params),str(body.get('rationale',''))[:1200],risk,str(body.get('rollback',''))[:1200],str(body.get('requested_by','AI DevOps Engineer'))[:120])).fetchone()
        add_event(c,identifier,'action_proposed',f'Proposed {action_type} for {target}; risk={risk}; awaiting approval.')
    return {'proposal_id':row[0],'status':'pending','expires_at':row[1].isoformat()}

@app.post('/api/tickets')
async def create_ticket(request:Request,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key); body=await request.json()
    title=str(body.get('title','')).strip(); description=str(body.get('description','')).strip()
    if not title: raise HTTPException(400,'Ticket title is required')
    ticket_type=str(body.get('type','task')).lower()
    allowed_types={'task','incident','bug','change','request','maintenance','security','documentation','deployment','pipeline','access','other'}
    if ticket_type not in allowed_types: raise HTTPException(400,'Unsupported ticket type')
    priority=str(body.get('priority','medium')).lower()
    if priority not in {'lowest','low','medium','high','highest','critical'}: raise HTTPException(400,'Invalid priority')
    ticket_status=str(body.get('ticket_status','todo')).lower()
    if ticket_status not in {'backlog','todo','in_progress','blocked','in_review','done'}: raise HTTPException(400,'Invalid ticket status')
    run_ai=bool(body.get('run_ai',False)); fingerprint='manual:'+str(uuid.uuid4())
    github_repo=str(body.get('github_repo','')).strip(); github_run_id=str(body.get('github_run_id','')).strip()
    if github_repo and not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',github_repo): raise HTTPException(400,'GitHub repository must use owner/repository format')
    if github_run_id and not re.fullmatch(r'[0-9]+',github_run_id): raise HTTPException(400,'GitHub Actions run ID must contain digits only')
    with connect() as c:
        row=c.execute("""INSERT INTO incidents(fingerprint,status,severity,alert_name,service,summary,description,labels,annotations,ticket_type,title,project,assignee,ticket_status,priority,created_by,due_date,tags,source)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'manual') RETURNING id""",
        (fingerprint,'queued' if run_ai else 'manual',priority,'ManualTask',str(body.get('service',body.get('area','general')))[:180],title,description,Jsonb({'area':body.get('area','General'),'github_repo':github_repo,'github_run_id':github_run_id}),Jsonb({'summary':title,'description':description}),ticket_type,title,str(body.get('project','Platform Engineering'))[:120],str(body.get('assignee') or 'AI DevOps Engineer')[:120],ticket_status,priority,str(body.get('created_by','Operator'))[:120],body.get('due_date') or None,body.get('tags') or [])).fetchone()
        dbid=row[0]; identifier=f"OPS-{dbid:06d}"
        c.execute('UPDATE incidents SET identifier=%s WHERE id=%s',(identifier,dbid))
        add_event(c,identifier,'ticket_created',f"{ticket_type.title()} created in {body.get('project','Platform Engineering')}")
        if description: c.execute('INSERT INTO ticket_comments(ticket_identifier,author,body) VALUES (%s,%s,%s)',(identifier,str(body.get('created_by','Operator'))[:120],description))
    await notify_event(identifier,'ticket_created','queued' if run_ai else 'manual',title)
    if run_ai: log.info('Queued manual ticket %s for AI investigation',identifier)
    return {'identifier':identifier,'created':True,'ai_queued':run_ai}

@app.patch('/api/tickets/{identifier}')
async def update_ticket(identifier:str,request:Request,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key); body=await request.json()
    allowed={'ticket_status','priority','assignee','project','due_date','title','description','type'}
    data={k:v for k,v in body.items() if k in allowed}
    if not data: raise HTTPException(400,'No supported ticket fields supplied')
    if 'ticket_status' in data and data['ticket_status'] not in {'backlog','todo','in_progress','blocked','in_review','done'}: raise HTTPException(400,'Invalid ticket status')
    if 'priority' in data and data['priority'] not in {'lowest','low','medium','high','highest','critical'}: raise HTTPException(400,'Invalid priority')
    if 'description' in data: data['description']=str(data['description'])
    if 'title' in data:
        data['title']=str(data['title']); data['summary']=data['title']
    if 'type' in data:
        if str(data['type']).lower() not in {'task','incident','bug','change','request','maintenance','security','documentation','deployment','pipeline','access','other'}: raise HTTPException(400,'Unsupported ticket type')
        data['ticket_type']=str(data.pop('type')).lower()
    if 'due_date' in data and data['due_date']=='': data['due_date']=None
    columns={'ticket_status','priority','assignee','project','due_date','summary','title','description','ticket_type'}
    sets=[]; vals=[]
    for k,v in data.items():
        if k in columns: sets.append(f'{k}=%s'); vals.append(v)
    vals.append(identifier)
    with connect() as c:
        row=c.execute(f"UPDATE incidents SET {', '.join(sets)},updated_at=now() WHERE identifier=%s RETURNING identifier",vals).fetchone()
        if not row: raise HTTPException(404,'Ticket not found')
        add_event(c,identifier,'ticket_updated','Updated '+', '.join(data.keys()))
        if data.get('ticket_status')=='done': save_incident_knowledge(c,identifier)
    return {'identifier':identifier,'updated':True}

@app.post('/api/tickets/{identifier}/comments')
async def add_ticket_comment(identifier:str,request:Request,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key); body=await request.json(); comment=str(body.get('body','')).strip(); author=str(body.get('author','Operator'))[:120]
    if not comment: raise HTTPException(400,'Comment cannot be empty')
    with connect() as c:
        if not c.execute('SELECT 1 FROM incidents WHERE identifier=%s',(identifier,)).fetchone(): raise HTTPException(404,'Ticket not found')
        row=c.execute('INSERT INTO ticket_comments(ticket_identifier,author,body) VALUES (%s,%s,%s) RETURNING id,created_at',(identifier,author,comment)).fetchone()
        add_event(c,identifier,'comment_added',f'{author}: {comment[:300]}')
    return {'id':row[0],'created_at':row[1].isoformat()}

@app.get('/api/tickets/{identifier}/comments')
async def ticket_comments(identifier:str,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    with connect() as c:
        rows=c.execute('SELECT author,body,created_at FROM ticket_comments WHERE ticket_identifier=%s ORDER BY created_at',(identifier,)).fetchall()
    return {'comments':[{'author':r[0],'body':r[1],'created_at':r[2].isoformat()} for r in rows]}

@app.get('/api/tickets/{identifier}/activity')
async def ticket_activity(identifier:str,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    with connect() as c:
        rows=c.execute('SELECT event,detail,created_at FROM incident_events WHERE incident_identifier=%s ORDER BY created_at DESC LIMIT 100',(identifier,)).fetchall()
    return {'activity':[{'event':r[0],'detail':r[1],'created_at':r[2].isoformat()} for r in rows]}


@app.get('/api/tickets/{identifier}/artifacts')
async def ticket_artifacts(identifier:str,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    with connect() as c:
        if not c.execute('SELECT 1 FROM incidents WHERE identifier=%s',(identifier,)).fetchone():
            raise HTTPException(404,'Ticket not found')
        rows=c.execute("""SELECT id,artifact_type,title,content,created_by,created_at
                          FROM ticket_artifacts WHERE ticket_identifier=%s
                          ORDER BY created_at DESC""",(identifier,)).fetchall()
    return {'artifacts':[{'id':r[0],'artifact_type':r[1],'title':r[2],'content':r[3],
                          'created_by':r[4],'created_at':r[5].isoformat()} for r in rows]}

@app.post('/api/tickets/{identifier}/generate')
async def generate_ticket_deliverable(identifier:str,request:Request,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    body=await request.json()
    artifact_type=str(body.get('artifact_type','recommend')).lower()
    allowed={'shell_script','python','ansible','terraform','docker_compose','github_actions',
             'sql','nginx','systemd','runbook','config','recommend'}
    if artifact_type not in allowed:
        raise HTTPException(400,'Unsupported deliverable type')
    instructions=str(body.get('instructions','')).strip()[:12000]
    with connect() as c:
        row=c.execute("""SELECT identifier,title,description,ticket_type,project,assignee,priority,
                                ticket_status,created_by,service,labels,annotations,evidence,proposal
                         FROM incidents WHERE identifier=%s""",(identifier,)).fetchone()
        if not row: raise HTTPException(404,'Ticket not found')
        ticket={'identifier':row[0],'title':row[1],'description':row[2],'type':row[3],
                'project':row[4],'assignee':row[5],'priority':row[6],'status':row[7],
                'created_by':row[8],'area_or_service':row[9],'labels':row[10],
                'annotations':row[11]}
        evidence=(row[12] or '') + ('\n\nExisting AI analysis:\n'+(row[13] or '') if row[13] else '')
    try:
        generated=await generate_deliverable(ticket,artifact_type,instructions,evidence)
    except Exception as exc:
        log.exception('Deliverable generation failed for %s',identifier)
        raise HTTPException(502,'Deliverable generation failed: '+str(exc)[:500])
    title_match=re.search(r'(?im)^\s*(?:1\.\s*)?DELIVERABLE_TITLE\s*:\s*(.+)$',generated)
    artifact_title=title_match.group(1).strip()[:240] if title_match else f'{artifact_type.replace("_"," ").title()} for {identifier}'
    with connect() as c:
        row=c.execute("""INSERT INTO ticket_artifacts(ticket_identifier,artifact_type,title,content)
                         VALUES (%s,%s,%s,%s) RETURNING id,created_at""",
                      (identifier,artifact_type,artifact_title,generated)).fetchone()
        add_event(c,identifier,'deliverable_generated',f'{artifact_title} ({artifact_type}) generated by the configured AI provider for human review.')
    return {'id':row[0],'identifier':identifier,'artifact_type':artifact_type,
            'title':artifact_title,'content':generated,'created_at':row[1].isoformat(),
            'execution':'not_executed'}

@app.post('/api/tickets/{identifier}/investigate')
async def ticket_investigate(identifier:str,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    with connect() as c:
        row=c.execute("SELECT ticket_status,status FROM incidents WHERE identifier=%s",(identifier,)).fetchone()
        if not row: raise HTTPException(404,'Ticket not found')
        if row[1] in ('queued','investigating'): return {'identifier':identifier,'queued':True,'message':'Already queued or investigating'}
        c.execute("UPDATE incidents SET status='queued',attempt_count=0,next_attempt_at=NULL,processing_started_at=NULL,ticket_status=CASE WHEN ticket_status IN ('backlog','todo') THEN 'in_progress' ELSE ticket_status END,error=NULL,updated_at=now() WHERE identifier=%s",(identifier,))
        add_event(c,identifier,'ai_investigation_requested','AI investigation requested by an operator.')
    return {'identifier':identifier,'queued':True}

@app.post('/api/dashboard/approval')
async def dashboard_approval(request:Request,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key); body=await request.json(); action=body.get('action'); identifier=str(body.get('identifier','')).strip()
    if not identifier or action not in ('approve','reject'): raise HTTPException(400,'Provide incident identifier and approve/reject action')
    if action=='approve':
        if body.get('proposal_id'):
            with connect() as c:
                proposal=c.execute("SELECT action_type,target,status,expires_at FROM action_proposals WHERE id=%s AND ticket_identifier=%s",(body['proposal_id'],identifier)).fetchone()
            if not proposal or proposal[2]!='pending': raise HTTPException(400,'Action proposal is missing or no longer pending')
            if proposal[3] <= __import__('datetime').datetime.now(__import__('datetime').timezone.utc): raise HTTPException(400,'Action proposal has expired')
        else:
            target=body.get('container_name','uade-direct-demo-web'); remediation_action=body.get('remediation_action','restart_container')
            mapped={'restart_container':'docker_restart_container','stop_container':'docker_stop_container'}
            validate_action_target(mapped.get(remediation_action,''),target)
    try:
        async with httpx.AsyncClient(timeout=100) as c:
            r=await c.post(config.N8N_APPROVAL_WEBHOOK_URL,headers={'X-UADE-Key':config.N8N_WEBHOOK_KEY,'Content-Type':'application/json'},json=body)
            r.raise_for_status(); return r.json()
    except Exception as exc: raise HTTPException(502,f'n8n approval workflow failed: {str(exc)[:500]}')

@app.post('/approvals/{identifier}/approve')
async def approve(identifier:str,request:Request,x_approval_key:str=Header(default='')):
    auth_approval(x_approval_key); body=await request.json()
    if body.get('proposal_id'):
        proposal_id=int(body['proposal_id'])
        with connect() as c:
            row=c.execute("SELECT action_type,target,parameters,status,expires_at FROM action_proposals WHERE id=%s AND ticket_identifier=%s FOR UPDATE",(proposal_id,identifier)).fetchone()
            if not row or row[3]!='pending': raise HTTPException(409,'Proposal is not pending')
            if row[4] <= __import__('datetime').datetime.now(__import__('datetime').timezone.utc): raise HTTPException(410,'Proposal expired')
            action_type,target,params=row[0],row[1],row[2] or {}
            mapping={'docker_restart_container':'restart_container','docker_stop_container':'stop_container','docker_start_container':'start_container'}
            validate_action_target(action_type,target)
            c.execute("UPDATE action_proposals SET status='approved',approved_by='human' WHERE id=%s",(proposal_id,))
            c.execute("UPDATE incidents SET status='remediating',approved_by='human',updated_at=now() WHERE identifier=%s",(identifier,))
            add_event(c,identifier,'action_approved',f'Human approved proposal #{proposal_id}: {action_type} on {target}.')
        try:
            import docker
            client=docker.from_env(); container=client.containers.get(target)
            if action_type=='docker_restart_container': container.restart(timeout=10)
            elif action_type=='docker_stop_container': container.stop(timeout=10)
            elif action_type=='docker_start_container': container.start()
            container.reload()
            expected='running' if action_type in ('docker_restart_container','docker_start_container') else 'exited'
            verified=(container.status=='running') if expected=='running' else (container.status!='running')
            health_url=str(params.get('health_url','')).strip()
            health_verified=None
            if verified and expected=='running' and health_url:
                async with httpx.AsyncClient(timeout=8) as hc:
                    try: hr=await hc.get(health_url); health_verified=hr.is_success
                    except Exception: health_verified=False
                verified=verified and health_verified
            result=f'{action_type} on {target}; docker_state={container.status}; health_check={health_verified}; verified={verified}'
            final_state='verified' if verified else 'verification_failed'
            with connect() as c:
                c.execute("UPDATE action_proposals SET status=%s,executed_at=now(),result=%s WHERE id=%s",('executed' if verified else 'failed',result,proposal_id))
                c.execute("UPDATE incidents SET status=%s,ticket_status=CASE WHEN %s='verified' THEN 'in_review' ELSE ticket_status END,remediation=%s,resolution=%s,updated_at=now() WHERE identifier=%s",(final_state,final_state,result,result if verified else '',identifier))
                add_event(c,identifier,'action_verified' if verified else 'action_verification_failed',result)
                if verified: save_incident_knowledge(c,identifier)
            await notify_event(identifier,'action_'+final_state,final_state,result)
            return {'identifier':identifier,'proposal_id':proposal_id,'action':action_type,'target':target,'verified':verified,'final_state':final_state,'message':result}
        except Exception as exc:
            with connect() as c:
                c.execute("UPDATE action_proposals SET status='failed',executed_at=now(),result=%s WHERE id=%s",(str(exc)[:3000],proposal_id))
                c.execute("UPDATE incidents SET status='failed',error=%s,updated_at=now() WHERE identifier=%s",(str(exc)[:3000],identifier))
                add_event(c,identifier,'action_execution_failed',str(exc))
            raise HTTPException(500,str(exc))
    remediation_action=body.get('action','')
    container_name=body.get('container_name','')
    if remediation_action=='restart_container':
        if container_name not in config.ALLOWED_RESTART_CONTAINERS: raise HTTPException(403,'Container is not allowlisted for restart')
    elif remediation_action=='stop_container':
        if container_name not in config.ALLOWED_STOP_CONTAINERS: raise HTTPException(403,'Container is not allowlisted for stop')
    else:
        raise HTTPException(400,'Only restart_container or stop_container is supported')
    with connect() as c:
        row=c.execute("SELECT status FROM incidents WHERE identifier=%s",(identifier,)).fetchone()
        if not row or row[0]!='awaiting_approval': raise HTTPException(404,'Incident is not awaiting approval')
        c.execute("UPDATE incidents SET status='remediating',approved_by='human',updated_at=now() WHERE identifier=%s",(identifier,)); add_event(c,identifier,'remediation_approved',f'Human approved {remediation_action} for {container_name}.')
    try:
        import docker
        client=docker.from_env(); container=client.containers.get(container_name)
        if remediation_action=='restart_container':
            container.restart(timeout=10); container.reload()
            docker_running=container.status=='running'
            probe_verified=await wait_for_probe(60) if container_name=='uade-direct-demo-web' and docker_running else docker_running
            verified=docker_running and probe_verified
            message=f'Restart of {container_name}. Docker running={docker_running}; Prometheus probe verified={probe_verified}; verified={verified}.'
        else:
            container.stop(timeout=10); container.reload()
            docker_stopped=container.status!='running'
            alert_cleared=await wait_for_container_alert_clear(container_name,90) if docker_stopped else False
            verified=docker_stopped and alert_cleared
            message=f'Stop of high-CPU container {container_name}. Docker stopped={docker_stopped}; Prometheus CPU alert cleared={alert_cleared}; verified={verified}.'
        final_state='resolved' if verified and config.AUTO_RESOLVE_VERIFIED else ('verified' if verified else 'verification_failed')
        with connect() as c:
            c.execute("UPDATE incidents SET status=%s,ticket_status=CASE WHEN %s='resolved' THEN 'done' ELSE ticket_status END,remediation=%s,resolution=%s,resolved_at=CASE WHEN %s='resolved' THEN now() ELSE NULL END,updated_at=now() WHERE identifier=%s",(final_state,final_state,message,message if verified else '',final_state,identifier))
            add_event(c,identifier,'remediation_verified' if verified else 'verification_failed',message)
            if verified: save_incident_knowledge(c,identifier)
        if final_state=='resolved': await notify_event(identifier,'incident_resolved','resolved',message)
        else: await notify_event(identifier,final_state,final_state,message)
        return {'identifier':identifier,'container':container_name,'action':remediation_action,'docker_running':container.status=='running','prometheus_verified':probe_verified if remediation_action=='restart_container' else alert_cleared,'verified':verified,'final_state':final_state,'message':message}
    except HTTPException: raise
    except Exception as exc:
        log.exception('Remediation failed for %s',identifier)
        with connect() as c:
            c.execute("UPDATE incidents SET status='failed',error=%s,updated_at=now() WHERE identifier=%s",(str(exc)[:4000],identifier)); add_event(c,identifier,'remediation_failed',str(exc))
        raise HTTPException(500,str(exc))

@app.post('/approvals/{identifier}/reject')
async def reject(identifier:str,request:Request,x_approval_key:str=Header(default='')):
    auth_approval(x_approval_key)
    try: body=await request.json()
    except Exception: body={}
    proposal_id=body.get('proposal_id')
    with connect() as c:
        row=c.execute("SELECT status FROM incidents WHERE identifier=%s",(identifier,)).fetchone()
        if not row: raise HTTPException(404,'Ticket not found')
        if proposal_id:
            changed=c.execute("UPDATE action_proposals SET status='rejected',approved_by='human',result='Rejected by operator; no action executed.' WHERE id=%s AND ticket_identifier=%s AND status='pending' RETURNING id",(proposal_id,identifier)).fetchone()
            if not changed: raise HTTPException(409,'Action proposal is not pending')
        elif row[0]!='awaiting_approval': raise HTTPException(404,'Incident is not awaiting approval')
        if not proposal_id: c.execute("UPDATE incidents SET status='rejected',updated_at=now() WHERE identifier=%s",(identifier,))
        add_event(c,identifier,'action_rejected' if proposal_id else 'remediation_rejected','Human rejected the proposed action. No infrastructure change was made.')
    await notify_event(identifier,'remediation_rejected','rejected','Human rejected the proposed remediation.')
    return {'identifier':identifier,'rejected':True,'message':'No infrastructure change was made.'}

@app.post('/n8n-event')
async def n8n_event(request:Request,x_uade_key:str=Header(default='')):
    if not config.N8N_WEBHOOK_KEY or x_uade_key!=config.N8N_WEBHOOK_KEY: raise HTTPException(401,'Invalid event key')
    body=await request.json(); identifier=str(body.get('identifier',''))
    if identifier:
        detail=f"n8n received event={body.get('event','unknown')}; state={body.get('state','unknown')}; summary={str(body.get('summary',''))[:1000]}"
        with connect() as c: add_event(c,identifier,'n8n_event_received',detail)
    return {'ok':True}


# ---------------------------------------------------------------------------
# Universal AI employee / project orchestration API
# ---------------------------------------------------------------------------
@app.get('/api/agents')
async def list_agents(x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    from .project_ai import AGENTS
    with connect() as c:
        rows=c.execute("""SELECT assigned_agent, count(*) FILTER (WHERE status='running'),
          count(*) FILTER (WHERE status='done'), count(*) FILTER (WHERE status='failed')
          FROM project_tasks GROUP BY assigned_agent""").fetchall()
    stats={r[0]:{'running':r[1],'completed':r[2],'failed':r[3]} for r in rows}
    return {'agents':[dict(a,stats=stats.get(a['id'],{'running':0,'completed':0,'failed':0}),state='active') for a in AGENTS]}

@app.get('/api/projects')
async def list_projects(x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    with connect() as c:
        rows=c.execute("""SELECT p.id,p.project_key,p.name,p.description,p.summary,p.status,p.priority,p.github_repo,p.created_at,p.updated_at,
          count(t.id),count(t.id) FILTER (WHERE t.status='done'),count(t.id) FILTER (WHERE t.status='failed'),count(t.id) FILTER (WHERE t.status IN ('queued','running'))
          FROM projects p LEFT JOIN project_tasks t ON t.project_id=p.id GROUP BY p.id ORDER BY p.created_at DESC LIMIT 100""").fetchall()
    return {'projects':[{'id':r[0],'key':r[1],'name':r[2],'description':r[3],'summary':r[4],'status':r[5],'priority':r[6],'github_repo':r[7],'created_at':r[8].isoformat(),'updated_at':r[9].isoformat(),'task_count':r[10],'completed_tasks':r[11],'failed_tasks':r[12],'active_tasks':r[13]} for r in rows]}

@app.post('/api/projects')
async def create_project(request:Request,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    body=await request.json(); name=str(body.get('name','')).strip(); description=str(body.get('description','')).strip()
    if not name or not description: raise HTTPException(400,'Project name and requirement are required')
    priority=str(body.get('priority','medium')).lower()
    if priority not in {'low','medium','high','critical'}: raise HTTPException(400,'Invalid priority')
    repo=str(body.get('github_repo','')).strip()
    if repo and not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo): raise HTTPException(400,'GitHub repository must use owner/repository format')
    try:
        from .project_ai import plan_project
        plan=await plan_project(name,description,repo)
    except httpx.HTTPStatusError as exc:
        status=exc.response.status_code
        raise HTTPException(429 if status==429 else 502,f'AI project planning failed (HTTP {status}). Check configured provider URL, model ID, credentials and provider logs.')
    except Exception as exc: raise HTTPException(502,f'Project planning failed: {str(exc)[:500]}')
    with connect() as c:
        project_key='PRJ-'+uuid.uuid4().hex[:8].upper()
        project=c.execute("""INSERT INTO projects(project_key,name,description,summary,status,priority,github_repo,created_by)
          VALUES (%s,%s,%s,%s,'running',%s,%s,%s) RETURNING id""",(project_key,name,description,plan['summary'],priority,repo,str(body.get('created_by','Operator'))[:120])).fetchone()
        project_id=project[0]; task_ids=[]
        for i,t in enumerate(plan['tasks']):
            task_key=f'{project_key}-T{i+1:03d}'
            row=c.execute("""INSERT INTO project_tasks(project_id,task_key,title,description,assigned_agent,task_type,priority,status)
              VALUES (%s,%s,%s,%s,%s,%s,%s,'queued') RETURNING id""",(project_id,task_key,t['title'],t['description'],t['agent'],t['task_type'],t['priority'])).fetchone()
            task_ids.append(row[0])
        for i,t in enumerate(plan['tasks']):
            deps=[task_ids[d] for d in t['depends_on'] if d < len(task_ids)]
            if deps: c.execute('UPDATE project_tasks SET dependencies=%s WHERE id=%s',(deps,task_ids[i]))
        c.execute("INSERT INTO project_events(project_id,event,detail) VALUES (%s,'project_created',%s)",(project_id,f"AI Manager created {len(task_ids)} tasks. {plan['summary']}"))
    await notify_event(project_key,'project_created','running',f'{len(task_ids)} tasks created and queued')
    return {'project_id':project_id,'project_key':project_key,'status':'running','summary':plan['summary'],'assumptions':plan['assumptions'],'task_count':len(task_ids),'message':'Project planned. AI employee tasks have been queued automatically.'}

@app.get('/api/projects/{project_id}')
async def get_project(project_id:int,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    with connect() as c:
        p=c.execute("SELECT id,project_key,name,description,summary,status,priority,github_repo,created_at,updated_at FROM projects WHERE id=%s",(project_id,)).fetchone()
        if not p: raise HTTPException(404,'Project not found')
        tasks=c.execute("SELECT id,task_key,title,description,assigned_agent,task_type,priority,status,dependencies,result_summary,error,attempt_count,created_at,updated_at FROM project_tasks WHERE project_id=%s ORDER BY id",(project_id,)).fetchall()
        artifacts=c.execute("SELECT id,task_id,agent_id,title,file_name,summary,created_at FROM project_artifacts WHERE project_id=%s ORDER BY id DESC",(project_id,)).fetchall()
        events=c.execute("SELECT event,detail,created_at FROM project_events WHERE project_id=%s ORDER BY id DESC LIMIT 100",(project_id,)).fetchall()
    return {'project':{'id':p[0],'key':p[1],'name':p[2],'description':p[3],'summary':p[4],'status':p[5],'priority':p[6],'github_repo':p[7],'created_at':p[8].isoformat(),'updated_at':p[9].isoformat()},
      'tasks':[{'id':r[0],'key':r[1],'title':r[2],'description':r[3],'agent':r[4],'task_type':r[5],'priority':r[6],'status':r[7],'dependencies':r[8],'summary':r[9],'error':r[10],'attempts':r[11],'created_at':r[12].isoformat(),'updated_at':r[13].isoformat()} for r in tasks],
      'artifacts':[{'id':r[0],'task_id':r[1],'agent':r[2],'title':r[3],'file_name':r[4],'summary':r[5],'created_at':r[6].isoformat()} for r in artifacts],
      'events':[{'event':r[0],'detail':r[1],'created_at':r[2].isoformat()} for r in events]}

@app.post('/api/projects/{project_id}/tasks/{task_id}/retry')
async def retry_project_task(project_id:int,task_id:int,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    with connect() as c:
        row=c.execute("UPDATE project_tasks SET status='queued',error='',next_attempt_at=NULL,updated_at=now() WHERE id=%s AND project_id=%s AND status='failed' RETURNING task_key",(task_id,project_id)).fetchone()
        if not row: raise HTTPException(409,'Task not found or not in failed state')
        c.execute("UPDATE projects SET status='running',updated_at=now() WHERE id=%s",(project_id,))
        c.execute("INSERT INTO project_events(project_id,task_id,event,detail) VALUES (%s,%s,'task_requeued',%s)",(project_id,task_id,f'{row[0]} manually requeued'))
    return {'queued':True,'task_key':row[0]}

@app.get('/api/projects/{project_id}/artifacts/{artifact_id}')
async def download_project_artifact(project_id:int,artifact_id:int,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    from fastapi.responses import PlainTextResponse
    with connect() as c:
        row=c.execute("SELECT file_name,content FROM project_artifacts WHERE id=%s AND project_id=%s",(artifact_id,project_id)).fetchone()
    if not row: raise HTTPException(404,'Artifact not found')
    return PlainTextResponse(row[1],headers={'Content-Disposition':f'attachment; filename="{Path(row[0]).name}"'})

@app.get('/api/projects/{project_id}/artifacts')
async def list_project_artifacts(project_id:int,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    with connect() as c:
        rows=c.execute("SELECT id,task_id,agent_id,title,file_name,summary,created_at FROM project_artifacts WHERE project_id=%s ORDER BY id DESC",(project_id,)).fetchall()
    return {'artifacts':[{'id':r[0],'task_id':r[1],'agent':r[2],'title':r[3],'file_name':r[4],'summary':r[5],'created_at':r[6].isoformat(),'download_url':f'/api/projects/{project_id}/artifacts/{r[0]}'} for r in rows]}
