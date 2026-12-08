import asyncio, json, logging
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException, Header
from fastapi.responses import FileResponse
from psycopg.types.json import Jsonb
import httpx
from . import config
from .db import init_db, connect, add_event
from .investigation import collect_evidence
from .llm import analyse

logging.basicConfig(level=logging.INFO)
log=logging.getLogger('uade-incident-manager')
app=FastAPI(title='Universal AI DevOps Engineer Incident Manager')
DASHBOARD=Path(__file__).resolve().parent.parent/'dashboard'/'index.html'

def auth_dashboard(key):
    if not config.DASHBOARD_ACCESS_KEY or key != config.DASHBOARD_ACCESS_KEY:
        raise HTTPException(401,'Dashboard access key is missing or invalid')
def auth_approval(key):
    if not config.APPROVAL_API_KEY or key != config.APPROVAL_API_KEY:
        raise HTTPException(401,'Invalid or missing approval key')

async def notify_event(identifier,event,state,summary=''):
    if not config.N8N_EVENT_WEBHOOK_URL or not config.N8N_WEBHOOK_KEY: return
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            await c.post(config.N8N_EVENT_WEBHOOK_URL,headers={'X-UADE-Key':config.N8N_WEBHOOK_KEY},json={'identifier':identifier,'event':event,'state':state,'summary':summary[:1200]})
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

async def investigate(identifier):
    with connect() as c:
        row=c.execute('SELECT alert_name,service,summary,description,labels,annotations FROM incidents WHERE identifier=%s',(identifier,)).fetchone()
        if not row: return
        c.execute("UPDATE incidents SET status='investigating',updated_at=now(),error=NULL WHERE identifier=%s",(identifier,))
        add_event(c,identifier,'investigation_started','AI agent started collecting Docker and Prometheus evidence.')
    alert={'alertname':row[0],'service':row[1],'summary':row[2],'description':row[3],'labels':row[4],'annotations':row[5]}
    try:
        evidence=await collect_evidence(alert)
        proposal=await analyse(alert,evidence)
        with connect() as c:
            c.execute("UPDATE incidents SET status='awaiting_approval',evidence=%s,proposal=%s,updated_at=now() WHERE identifier=%s",(evidence,proposal,identifier))
            add_event(c,identifier,'investigation_completed','Groq investigation completed. Waiting for human approval.')
        await notify_event(identifier,'investigation_completed','awaiting_approval','AI investigation completed; waiting for approval.')
        log.info('Investigation completed for %s',identifier)
    except Exception as exc:
        log.exception('Investigation failed for %s',identifier)
        with connect() as c:
            c.execute("UPDATE incidents SET status='failed',error=%s,updated_at=now() WHERE identifier=%s",(str(exc)[:4000],identifier))
            add_event(c,identifier,'investigation_failed',str(exc))
        await notify_event(identifier,'investigation_failed','failed',str(exc))

async def worker_loop():
    while True:
        try:
            with connect() as c:
                rows=c.execute("SELECT identifier FROM incidents WHERE status='queued' ORDER BY created_at LIMIT 5").fetchall()
                for (identifier,) in rows:
                    c.execute("UPDATE incidents SET status='investigating',updated_at=now() WHERE identifier=%s AND status='queued'",(identifier,))
            for (identifier,) in rows:
                # investigate() sets status and performs the actual work
                await investigate(identifier)
        except Exception: log.exception('Incident worker loop failed')
        await asyncio.sleep(config.POLL_SECONDS)

@app.on_event('startup')
async def startup():
    for attempt in range(30):
        try: init_db(); break
        except Exception:
            if attempt==29: raise
            await asyncio.sleep(2)
    app.state.worker=asyncio.create_task(worker_loop())
@app.on_event('shutdown')
async def shutdown():
    task=getattr(app.state,'worker',None)
    if task: task.cancel()

@app.get('/')
async def home(): return FileResponse(DASHBOARD)
@app.get('/health')
async def health():
    return {'status':'ok','database':'connected','groq_configured':bool(config.GROQ_API_KEY),'n8n_configured':bool(config.N8N_APPROVAL_WEBHOOK_URL),'role':'alert-to-postgres-ticket-to-ai-investigation'}

@app.post('/alertmanager')
async def alertmanager(request:Request):
    payload=await request.json(); results=[]
    for alert in payload.get('alerts',[]):
        status=alert.get('status','firing'); labels=alert.get('labels') or {}; ann=alert.get('annotations') or {}
        fingerprint=alert.get('fingerprint') or json.dumps([labels,ann],sort_keys=True)
        name=labels.get('alertname','UnknownAlert'); service=labels.get('service',labels.get('instance','unknown'))
        if status=='resolved':
            with connect() as c:
                row=c.execute("UPDATE incidents SET status='resolved',resolved_at=now(),updated_at=now(),resolution='Alertmanager reported recovery.' WHERE fingerprint=%s AND status <> 'resolved' RETURNING identifier",(fingerprint,)).fetchone()
                if row: add_event(c,row[0],'alert_resolved','Alertmanager sent a resolved notification.')
            results.append({'status':'resolved','identifier':row[0] if row else None}); continue
        with connect() as c:
            row=c.execute("""INSERT INTO incidents(fingerprint,status,severity,alert_name,service,summary,description,labels,annotations)
                VALUES (%s,'queued',%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (fingerprint) WHERE status <> 'resolved'
                DO UPDATE SET updated_at=now(),severity=EXCLUDED.severity,summary=EXCLUDED.summary
                RETURNING id,identifier,(xmax=0) AS inserted""",
                (fingerprint,labels.get('severity','warning'),name,service,ann.get('summary',name),ann.get('description',''),Jsonb(labels),Jsonb(ann))).fetchone()
            dbid,identifier,inserted=row
            if not identifier:
                identifier=f'INC-{dbid:06d}'; c.execute('UPDATE incidents SET identifier=%s WHERE id=%s',(identifier,dbid))
            if inserted: add_event(c,identifier,'incident_created',f'{name}: {ann.get("summary","")}')
        if inserted:
            log.info('Created incident ticket %s from Alertmanager alert %s',identifier,name)
            results.append({'ticket_created':True,'identifier':identifier,'status':'queued'})
        else:
            results.append({'ticket_created':False,'duplicate':True,'identifier':identifier,'status':'already_active'})
    return {'received':len(payload.get('alerts',[])),'results':results}

@app.get('/api/dashboard/overview')
async def overview(x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key)
    with connect() as c:
        rows=c.execute("""SELECT identifier,status,severity,alert_name,service,summary,description,proposal,evidence,remediation,resolution,created_at,updated_at,resolved_at,error
        FROM incidents ORDER BY created_at DESC LIMIT 100""").fetchall()
        events=c.execute("SELECT incident_identifier,event,detail,created_at FROM incident_events ORDER BY created_at DESC LIMIT 300").fetchall()
    jobs=[]
    for r in rows:
        jobs.append({'identifier':r[0],'state':r[1],'severity':r[2],'alert_name':r[3],'service':r[4],'summary':r[5],'description':r[6],'proposal':r[7],'detail':r[8],'remediation':r[9],'resolution':r[10],'created_at':r[11].isoformat() if r[11] else None,'updated_at':r[12].isoformat() if r[12] else None,'resolved_at':r[13].isoformat() if r[13] else None,'error':r[14] or ''})
    metrics={k:None for k in ['probe_success','host_cpu','host_memory']}
    qs={'probe_success':'probe_success{job="demo-web"}','host_cpu':'100 - (avg by(instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)','host_memory':'(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100'}
    async with httpx.AsyncClient(timeout=3) as c:
        for key,q in qs.items():
            try:
                r=await c.get(f'{config.PROMETHEUS_URL}/api/v1/query',params={'query':q}); r.raise_for_status(); result=r.json().get('data',{}).get('result',[])
                if result: metrics[key]=float(result[0]['value'][1])
            except Exception: pass
    counts={'total':len(jobs),'awaiting_approval':0,'investigating':0,'resolved':0,'failed':0,'open':0}
    for j in jobs:
        if j['state']=='awaiting_approval': counts['awaiting_approval']+=1
        if j['state'] in ('queued','investigating'): counts['investigating']+=1
        if j['state']=='resolved': counts['resolved']+=1
        if j['state']=='failed': counts['failed']+=1
        if j['state'] != 'resolved': counts['open']+=1
    return {'jobs':jobs,'counts':counts,'metrics':metrics,'events':[{'identifier':e[0],'event':e[1],'detail':e[2],'created_at':e[3].isoformat()} for e in events], 'services':{'database':True,'groq':bool(config.GROQ_API_KEY),'n8n':bool(config.N8N_APPROVAL_WEBHOOK_URL)}}

@app.post('/api/dashboard/approval')
async def dashboard_approval(request:Request,x_dashboard_key:str=Header(default='')):
    auth_dashboard(x_dashboard_key); body=await request.json(); action=body.get('action'); identifier=str(body.get('identifier','')).strip()
    if not identifier or action not in ('approve','reject'): raise HTTPException(400,'Provide incident identifier and approve/reject action')
    if action=='approve' and body.get('container_name','demo-web') not in config.ALLOWED_RESTART_CONTAINERS: raise HTTPException(403,'Container is not allowlisted')
    try:
        async with httpx.AsyncClient(timeout=100) as c:
            r=await c.post(config.N8N_APPROVAL_WEBHOOK_URL,headers={'X-UADE-Key':config.N8N_WEBHOOK_KEY,'Content-Type':'application/json'},json=body)
            r.raise_for_status(); return r.json()
    except Exception as exc: raise HTTPException(502,f'n8n approval workflow failed: {str(exc)[:500]}')

@app.post('/approvals/{identifier}/approve')
async def approve(identifier:str,request:Request,x_approval_key:str=Header(default='')):
    auth_approval(x_approval_key); body=await request.json()
    if body.get('action')!='restart_container': raise HTTPException(400,'Only restart_container is supported')
    container_name=body.get('container_name','')
    if container_name not in config.ALLOWED_RESTART_CONTAINERS: raise HTTPException(403,'Container is not allowlisted')
    with connect() as c:
        row=c.execute("SELECT status FROM incidents WHERE identifier=%s",(identifier,)).fetchone()
        if not row or row[0]!='awaiting_approval': raise HTTPException(404,'Incident is not awaiting approval')
        c.execute("UPDATE incidents SET status='remediating',approved_by='human',updated_at=now() WHERE identifier=%s",(identifier,)); add_event(c,identifier,'remediation_approved',f'Human approved restart of {container_name}.')
    try:
        import docker
        client=docker.from_env(); container=client.containers.get(container_name); container.restart(timeout=10); container.reload()
        docker_running=container.status=='running'
        probe_verified=await wait_for_probe(60) if container_name=='demo-web' and docker_running else docker_running
        verified=docker_running and probe_verified
        message=f'Restart of {container_name}. Docker running={docker_running}; Prometheus probe verified={probe_verified}; verified={verified}.'
        final_state='resolved' if verified and config.AUTO_RESOLVE_VERIFIED else ('verified' if verified else 'verification_failed')
        with connect() as c:
            c.execute("UPDATE incidents SET status=%s,remediation=%s,resolution=%s,resolved_at=CASE WHEN %s='resolved' THEN now() ELSE NULL END,updated_at=now() WHERE identifier=%s",(final_state,message,message if verified else '',final_state,identifier))
            add_event(c,identifier,'remediation_verified' if verified else 'verification_failed',message)
        if final_state=='resolved': await notify_event(identifier,'incident_resolved','resolved',message)
        else: await notify_event(identifier,final_state,final_state,message)
        return {'identifier':identifier,'container':container_name,'docker_running':docker_running,'prometheus_probe_verified':probe_verified,'verified':verified,'final_state':final_state,'message':message}
    except HTTPException: raise
    except Exception as exc:
        log.exception('Remediation failed for %s',identifier)
        with connect() as c:
            c.execute("UPDATE incidents SET status='failed',error=%s,updated_at=now() WHERE identifier=%s",(str(exc)[:4000],identifier)); add_event(c,identifier,'remediation_failed',str(exc))
        raise HTTPException(500,str(exc))

@app.post('/approvals/{identifier}/reject')
async def reject(identifier:str,request:Request,x_approval_key:str=Header(default='')):
    auth_approval(x_approval_key)
    with connect() as c:
        row=c.execute("SELECT status FROM incidents WHERE identifier=%s",(identifier,)).fetchone()
        if not row or row[0]!='awaiting_approval': raise HTTPException(404,'Incident is not awaiting approval')
        c.execute("UPDATE incidents SET status='rejected',updated_at=now() WHERE identifier=%s",(identifier,)); add_event(c,identifier,'remediation_rejected','Human rejected the proposed remediation. No infrastructure change was made.')
    await notify_event(identifier,'remediation_rejected','rejected','Human rejected the proposed remediation.')
    return {'identifier':identifier,'rejected':True,'message':'No infrastructure change was made.'}

@app.post('/n8n-event')
async def n8n_event(request:Request,x_uade_key:str=Header(default='')):
    if not config.N8N_WEBHOOK_KEY or x_uade_key!=config.N8N_WEBHOOK_KEY: raise HTTPException(401,'Invalid event key')
    body=await request.json(); identifier=str(body.get('identifier',''))
    if identifier:
        with connect() as c: add_event(c,identifier,str(body.get('event','n8n_event')),str(body.get('summary','')))
    return {'ok':True}
