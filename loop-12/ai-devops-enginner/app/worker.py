"""Durable incident and autonomous AI-project worker. Runs as a Compose service."""
import asyncio, logging, json, re
from .db import init_db, connect, add_event
from .main import investigate, notify_event
from .project_ai import execute_task
from . import config
from .k8s_auto_incidents import scan_and_investigate

logging.basicConfig(level=logging.INFO)
log=logging.getLogger('uade-worker')

async def claim_project_task():
    with connect() as c:
        rows=c.execute("""SELECT id,project_id,task_key,title,description,assigned_agent,task_type,priority,dependencies,attempt_count
          FROM project_tasks WHERE status='queued' AND (next_attempt_at IS NULL OR next_attempt_at <= now()) ORDER BY CASE priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END,created_at
          FOR UPDATE SKIP LOCKED LIMIT 20""").fetchall()
        for row in rows:
            deps=row[8] or []
            if deps:
                states=c.execute("SELECT id,status FROM project_tasks WHERE id = ANY(%s)",(deps,)).fetchall()
                state_map={x[0]:x[1] for x in states}
                if any(state_map.get(dep)!='done' for dep in deps):
                    continue
            changed=c.execute("UPDATE project_tasks SET status='running',attempt_count=attempt_count+1,started_at=now(),updated_at=now(),error='' WHERE id=%s AND status='queued' RETURNING id",(row[0],)).fetchone()
            if not changed: continue
            c.execute("INSERT INTO agent_runs(project_id,task_id,agent_id,state,input_summary,started_at) VALUES (%s,%s,%s,'running',%s,now())",
                      (row[1],row[0],row[5],row[4][:1000]))
            c.execute("INSERT INTO project_events(project_id,task_id,event,detail) VALUES (%s,%s,'agent_started',%s)",(row[1],row[0],f"{row[5]} started {row[2]}"))
            project=c.execute("SELECT name,description,github_repo FROM projects WHERE id=%s",(row[1],)).fetchone()
            dependency_artifacts=[]
            if deps:
                dependency_artifacts=c.execute("SELECT t.task_key,a.title,a.file_name,a.content FROM project_artifacts a JOIN project_tasks t ON t.id=a.task_id WHERE t.id = ANY(%s) ORDER BY a.id",(deps,)).fetchall()
            return {'id':row[0],'project_id':row[1],'task_key':row[2],'title':row[3],'description':row[4],'assigned_agent':row[5],'task_type':row[6],'priority':row[7],'attempt_count':row[9]+1,'dependency_artifacts':[{'task_key':a[0],'title':a[1],'file_name':a[2],'content':a[3][:7000]} for a in dependency_artifacts], 'project':{'name':project[0],'description':project[1],'github_repo':project[2]}}
    return None

async def process_project_task(task):
    try:
        result=await execute_task(task['project'],task)
        title=str(result.get('title') or task['title'])[:240]
        filename=str(result.get('file_name') or 'deliverable.txt').replace('\\','/').split('/')[-1]
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,120}',filename): filename='deliverable.txt'
        content=str(result.get('content') or '')
        if not content.strip(): raise RuntimeError('AI agent returned an empty deliverable')
        summary=str(result.get('summary') or '')[:2000]
        with connect() as c:
            c.execute("INSERT INTO project_artifacts(project_id,task_id,agent_id,title,file_name,content,summary) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                      (task['project_id'],task['id'],task['assigned_agent'],title,filename,content,summary))
            c.execute("UPDATE project_tasks SET status='done',result_summary=%s,completed_at=now(),updated_at=now(),error='',next_attempt_at=NULL WHERE id=%s",(summary,task['id']))
            c.execute("UPDATE agent_runs SET state='completed',output_summary=%s,completed_at=now() WHERE task_id=%s AND state='running'",(summary,task['id']))
            c.execute("INSERT INTO project_events(project_id,task_id,event,detail) VALUES (%s,%s,'agent_completed',%s)",(task['project_id'],task['id'],f"{task['assigned_agent']} completed {task['task_key']} and saved {filename}"))
            counts=c.execute("SELECT count(*),count(*) FILTER (WHERE status='done'),count(*) FILTER (WHERE status='failed') FROM project_tasks WHERE project_id=%s",(task['project_id'],)).fetchone()
            state='completed' if counts[1]==counts[0] else ('attention_required' if counts[2] else 'running')
            c.execute("UPDATE projects SET status=%s,updated_at=now() WHERE id=%s",(state,task['project_id']))
        await notify_event(task['task_key'],'agent_task_completed','done',summary)
        log.info('AI agent completed %s',task['task_key'])
    except Exception as exc:
        log.exception('AI agent task failed: %s',task['task_key'])
        retry=task['attempt_count']<config.PROJECT_TASK_MAX_ATTEMPTS
        with connect() as c:
            c.execute("UPDATE project_tasks SET status=%s,error=%s,updated_at=now(),next_attempt_at=CASE WHEN %s THEN now() + make_interval(secs => %s) ELSE NULL END WHERE id=%s",('queued' if retry else 'failed',str(exc)[:3000],retry,min(300,15*task['attempt_count']),task['id']))
            c.execute("UPDATE agent_runs SET state=CASE WHEN %s THEN 'retrying' ELSE 'failed' END,error=%s,completed_at=now() WHERE task_id=%s AND state='running'",(retry,str(exc)[:3000],task['id']))
            c.execute("INSERT INTO project_events(project_id,task_id,event,detail) VALUES (%s,%s,%s,%s)",(task['project_id'],task['id'],'agent_retry' if retry else 'agent_failed',str(exc)[:3000]))
            if not retry: c.execute("UPDATE projects SET status='attention_required',updated_at=now() WHERE id=%s",(task['project_id'],))
        await notify_event(task['task_key'],'agent_task_failed' if not retry else 'agent_task_retry','failed' if not retry else 'queued',str(exc))

async def run():
    for attempt in range(30):
        try: init_db(); break
        except Exception:
            if attempt == 29: raise
            await asyncio.sleep(2)
    log.info('UADE worker started; polling every %s seconds', config.POLL_SECONDS)
    last_k8s_scan = 0.0
    while True:
        identifier=None
        try:
            now_mono=asyncio.get_running_loop().time()
            if now_mono-last_k8s_scan >= max(30, config.K8S_AUTO_SCAN_SECONDS):
                await scan_and_investigate()
                last_k8s_scan=asyncio.get_running_loop().time()
            with connect() as c:
                c.execute("""UPDATE incidents SET status=CASE WHEN attempt_count < 3 THEN 'queued' ELSE 'failed' END,
                    processing_started_at=NULL,error=COALESCE(error,'Worker lease expired; recovered automatically.'),
                    next_attempt_at=CASE WHEN attempt_count < 3 THEN now() ELSE NULL END,updated_at=now()
                    WHERE status='investigating' AND processing_started_at < now() - interval '15 minutes'""")
                row=c.execute("""SELECT identifier FROM incidents WHERE status='queued' AND (next_attempt_at IS NULL OR next_attempt_at <= now())
                    ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1""").fetchone()
                if row:
                    identifier=row[0]
                    c.execute("UPDATE incidents SET status='investigating',processing_started_at=now(),last_attempt_at=now(),attempt_count=attempt_count+1,updated_at=now() WHERE identifier=%s",(identifier,))
            if identifier:
                log.info('Processing incident %s',identifier)
                await investigate(identifier)
                continue
            task=await claim_project_task()
            if task:
                log.info('Processing project task %s with %s',task['task_key'],task['assigned_agent'])
                await process_project_task(task)
                continue
            await asyncio.sleep(max(1,config.POLL_SECONDS))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception('Worker loop error while processing %s',identifier)
            await asyncio.sleep(3)

if __name__ == '__main__':
    asyncio.run(run())
