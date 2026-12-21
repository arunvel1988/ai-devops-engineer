"""Automatic Kubernetes unhealthy-workload detection and AI ticket investigation."""
import asyncio, json, logging, uuid, time
from psycopg.types.json import Jsonb
from .db import connect, add_event
from .kubernetes_agent import snapshot, _k8s_failure_evidence
from .model_client import chat
from . import config

log = logging.getLogger('uade-k8s-auto-incidents')


def _image_pull_diagnosis(namespace, pod_name, pod_evidence):
    """Build a deterministic, UI-compatible diagnosis from Kubernetes facts."""
    unhealthy = next((p for p in (pod_evidence.get('unhealthy_pods') or []) if p.get('namespace') == namespace and p.get('name') == pod_name), {})
    images = unhealthy.get('images') or []
    image = images[0].get('image') if images else None
    events = pod_evidence.get('related_events') or []
    messages = ' '.join(str(e.get('message') or '') for e in events)
    lower = messages.lower()
    if any(x in lower for x in ('manifest unknown', 'not found', 'pull access denied', 'repository does not exist')):
        cause = 'The container image repository or tag does not exist, or is not accessible. Kubernetes reports an image-not-found / access-denied response.'
    elif any(x in lower for x in ('unauthorized', 'authentication required', 'denied: requested access')):
        cause = 'The registry rejected the image pull because registry authentication or authorization is missing or invalid.'
    elif any(x in lower for x in ('no such host', ' i/o timeout', 'connection timed out', 'tls handshake', 'x509')):
        cause = 'The node cannot reliably reach or trust the image registry. Check DNS, network egress, proxy and registry TLS.'
    elif 'toomanyrequests' in lower or 'rate limit' in lower:
        cause = 'The image registry rate-limited this node. Check registry limits and configure an authenticated pull-through/cache strategy.'
    else:
        cause = 'The kubelet cannot pull the configured image. The exact cause is not proven by the available event text; inspect the full registry error before changing the image.'
    is_lab_case = namespace == 'uade-lab-imagepull' and image == 'nginx:uade-invalid-test'
    recommended = ('For this disposable UADE lab only, replace the intentionally invalid image with nginx:stable-alpine.' if is_lab_case else
                   'Do not guess a production image tag. Compare the configured image with the release manifest or the last known-good ReplicaSet; use a rollback only after approval.')
    return {
      'status':'ACTION_REQUIRED', 'confidence':'HIGH' if ('not found' in lower or 'manifest unknown' in lower or is_lab_case) else 'MEDIUM',
      'summary':f'Image pull failure detected for {namespace}/{pod_name}.',
      'overall_summary':f'Kubernetes cannot pull image {image or "(image not captured)"} for pod {namespace}/{pod_name}.',
      'impact':'The affected pod cannot start; the deployment may have fewer ready replicas than desired.',
      'likely_cause':cause, 'root_cause':cause, 'risk':'Low for the isolated lab correction; production image changes require approval and a verified release reference.',
      'recommended_action':recommended,
      'recommended_actions':[recommended], 'recommended_plan':[recommended],
      'steps':[f'Inspect pod image reference: {image or "unknown"}.', 'Review Warning events for the registry response.', 'Confirm the owning Deployment and compare its image to a known-good release.', recommended],
      'facts':[f'Pod: {namespace}/{pod_name}', f'Configured image: {image or "unknown"}'] + [str(e.get('message'))[:500] for e in events[:5]],
      'commands':[f'kubectl describe pod {pod_name} -n {namespace}', f'kubectl get deployment -n {namespace} -o wide'],
      'verification':['Check that the new pod reaches Ready.', 'Check Deployment availableReplicas equals desired replicas.', 'Confirm no new ErrImagePull or ImagePullBackOff events.'],
      'rollback':'Restore the previously recorded Deployment image or roll back to the previous known-good ReplicaSet.',
      'approval_required':not is_lab_case,
      'tool_findings':[f'Observed image: {image or "unknown"}', *[str(e.get('reason'))+': '+str(e.get('message'))[:350] for e in events[:8]]],
      'missing_information':[] if events else ['Kubernetes warning events with the registry error message.'],
      'remediation_command':('kubectl set image deployment/<deployment> <container>=nginx:stable-alpine -n uade-lab-imagepull' if is_lab_case else None)
    }


def _autofix_known_lab_imagepull(namespace, pod_name):
    """Auto-correct only the deliberately broken, disposable v21 lab fixture."""
    if namespace != 'uade-lab-imagepull':
        return {'executed':False, 'reason':'Automatic image changes are disabled outside the disposable UADE image-pull lab.'}
    from .kubernetes_agent import _apis
    core, apps, _, _ = _apis()
    pod = core.read_namespaced_pod(pod_name, namespace)
    containers = pod.spec.containers or []
    broken = [c for c in containers if c.image == 'nginx:uade-invalid-test']
    if not broken:
        return {'executed':False, 'reason':'The exact known-bad lab image was not found; no image was changed.'}
    owner = next((o for o in (pod.metadata.owner_references or []) if o.kind == 'ReplicaSet'), None)
    if not owner:
        return {'executed':False, 'reason':'Pod is not owned by a ReplicaSet; no image was changed.'}
    rs = apps.read_namespaced_replica_set(owner.name, namespace)
    dep_owner = next((o for o in (rs.metadata.owner_references or []) if o.kind == 'Deployment'), None)
    if not dep_owner:
        return {'executed':False, 'reason':'ReplicaSet is not owned by a Deployment; no image was changed.'}
    dep = apps.read_namespaced_deployment(dep_owner.name, namespace)
    new_containers=[]
    changed=[]
    for c in (dep.spec.template.spec.containers or []):
        image = 'nginx:stable-alpine' if c.image == 'nginx:uade-invalid-test' else c.image
        if image != c.image: changed.append({'container':c.name,'from':c.image,'to':image})
        new_containers.append({'name':c.name,'image':image})
    if not changed:
        return {'executed':False, 'reason':'Deployment template did not contain the exact known-bad lab image.'}
    apps.patch_namespaced_deployment(dep_owner.name, namespace, {'spec':{'template':{'spec':{'containers':new_containers}}}})
    deadline=time.time()+75
    last={'ready':0,'desired':dep.spec.replicas or 1}
    while time.time()<deadline:
        current=apps.read_namespaced_deployment(dep_owner.name, namespace)
        desired=current.spec.replicas or 1
        ready=current.status.ready_replicas or 0
        last={'ready':ready,'desired':desired,'generation':current.metadata.generation,'observed_generation':current.status.observed_generation}
        if ready >= desired and (current.status.observed_generation or 0) >= (current.metadata.generation or 0):
            return {'executed':True,'verified':True,'deployment':dep_owner.name,'changed_images':changed,'rollout':last,'message':'The known-bad lab image was replaced and the Deployment is Ready.'}
        time.sleep(3)
    return {'executed':True,'verified':False,'deployment':dep_owner.name,'changed_images':changed,'rollout':last,'message':'Image updated, but rollout readiness was not verified within 75 seconds. Keep the incident open.'}

async def scan_and_investigate(namespace=None, pod_name=None, alert_name=None):
    """Create deduplicated tickets for unhealthy pods and investigate new ones.

    Called by the worker as a periodic safety net and immediately by the
    Alertmanager webhook for pod-specific Kubernetes alerts.
    """
    if not getattr(config, 'K8S_AUTO_INCIDENTS_ENABLED', True):
        return
    try:
        evidence = await asyncio.to_thread(snapshot, namespace)
    except Exception as exc:
        # A disabled/unavailable cluster must not stop the main incident worker.
        log.warning('Kubernetes auto-scan unavailable: %s', str(exc)[:500])
        return
    for pod in evidence.get('pods', []):
        if pod_name and pod.get('name') != pod_name:
            continue
        problems=[]
        if pod.get('phase') not in ('Running', 'Succeeded'):
            problems.append(f"phase={pod.get('phase')}")
        for container in pod.get('containers', []):
            if container.get('waiting_reason'):
                problems.append(f"{container.get('name')}: {container.get('waiting_reason')} ({container.get('waiting_message') or ''})")
            elif container.get('terminated_reason') and pod.get('phase') != 'Succeeded':
                problems.append(f"{container.get('name')}: terminated {container.get('terminated_reason')}")
            elif container.get('last_terminated_reason') in ('OOMKilled', 'Error'):
                problems.append(f"{container.get('name')}: last termination {container.get('last_terminated_reason')} ({container.get('last_terminated_message') or ''})")
            elif not container.get('ready') and pod.get('phase') == 'Running':
                problems.append(f"{container.get('name')}: not ready")
        if alert_name:
            problems.append(f'Prometheus alert: {alert_name}')
        if not problems:
            continue
        ns, name = pod.get('namespace','default'), pod.get('name','unknown')
        fingerprint=f'kubernetes:{ns}:{name}'
        title=f'Kubernetes pod unhealthy: {ns}/{name}'
        summary='; '.join(problems)[:1800]
        # Keep automatic ticket evidence focused on this unhealthy pod. The
        # helper fetches bounded current/previous log tails and redacts secrets.
        pod_evidence=await asyncio.to_thread(_k8s_failure_evidence,{**evidence,'pods':[pod]})
        pod_evidence['related_events']=[e for e in evidence.get('events',[]) if e.get('namespace')==ns and name in (e.get('object') or '')][:20]
        with connect() as db:
            row=db.execute("""INSERT INTO incidents(fingerprint,status,severity,alert_name,service,summary,description,labels,annotations,evidence,ticket_type,title,project,assignee,ticket_status,priority,created_by,source)
              VALUES (%s,'investigating','high','KubernetesPodUnhealthy',%s,%s,%s,%s,%s,%s,'incident',%s,'Kubernetes','Kubernetes Engineer','in_progress','high','Kubernetes Monitor','kubernetes')
              ON CONFLICT (fingerprint) WHERE status <> 'resolved' DO NOTHING
              RETURNING id,identifier""",
              (fingerprint,f'{ns}/{name}',summary,f"Pod {ns}/{name} is unhealthy. Detected automatically by UADE Kubernetes monitor.",
               Jsonb({'namespace':ns,'pod':name}),Jsonb({'summary':summary}),json.dumps(pod_evidence,ensure_ascii=False,default=str),title)).fetchone()
            if not row:
                continue
            dbid, identifier=row
            if not identifier:
                identifier=f'INC-{dbid:06d}'
                db.execute('UPDATE incidents SET identifier=%s WHERE id=%s',(identifier,dbid))
            add_event(db,identifier,'ticket_created','Automatically detected unhealthy Kubernetes pod; AI investigation started.')
        try:
            # Always produce a deterministic diagnosis for image-pull failures, even
            # when the configured LLM/provider or MCP tool-calling is unavailable.
            image_pull = any('ImagePullBackOff' in str(x) or 'ErrImagePull' in str(x) for x in problems)
            diagnosis = _image_pull_diagnosis(ns, name, pod_evidence) if image_pull else None
            tool_trace = []
            # The disposable lab's intentionally invalid image is an exact,
            # deterministic fixture. Do not let a slow/unavailable LLM block its
            # safe lab-only correction. Other incidents still use the AI/MCP loop.
            known_lab_fixture = bool(image_pull and ns == 'uade-lab-imagepull' and any(
                item.get('image') == 'nginx:uade-invalid-test'
                for pod_row in (pod_evidence.get('unhealthy_pods') or [])
                if pod_row.get('name') == name for item in (pod_row.get('images') or [])))
            if not known_lab_fixture:
                try:
                    from .k8s_mcp_client import investigate
                    ai_diagnosis, tool_trace = await investigate(
                        question=f"Automatically detected unhealthy pod {ns}/{name}: {summary}",
                        evidence=pod_evidence, namespace=ns, pod_name=name)
                    if isinstance(ai_diagnosis, dict):
                        if diagnosis:
                            diagnosis['ai_assessment'] = ai_diagnosis
                        else:
                            diagnosis = ai_diagnosis
                except Exception as ai_exc:
                    log.warning('AI/MCP analysis unavailable for %s; retaining deterministic evidence diagnosis: %s', identifier, str(ai_exc)[:500])
                    if diagnosis is None:
                        diagnosis = {'status':'ACTION_REQUIRED','summary':f'Unhealthy Kubernetes pod {ns}/{name}.',
                      'overall_summary':f'Pod {ns}/{name} is unhealthy. AI analysis was unavailable; no infrastructure change was made.',
                      'likely_cause':summary,'confidence':'MEDIUM','recommended_action':'Review the collected pod status and events, then choose a safe remediation.',
                      'steps':['Inspect pod details and owner controller.','Review warning events and container status.'],
                      'facts':[summary],'commands':[f'kubectl describe pod {name} -n {ns}'],
                      'verification':['Confirm the pod becomes Ready.'],'approval_required':True,'risk':'Unknown until root cause is established.',
                      'missing_information':['Successful AI/MCP analysis']}
            diagnosis = diagnosis or {'status':'ACTION_REQUIRED','summary':f'Unhealthy Kubernetes pod {ns}/{name}.','confidence':'LOW','approval_required':True}
            diagnosis['mcp_tool_trace'] = tool_trace
            remediation_text = ''
            final_status = 'analysis_ready'
            if image_pull and ns == 'uade-lab-imagepull':
                fix = await asyncio.to_thread(_autofix_known_lab_imagepull, ns, name)
                diagnosis['lab_remediation'] = fix
                if fix.get('executed') and fix.get('verified'):
                    final_status = 'resolved'
                    remediation_text = fix.get('message','Lab image corrected and rollout verified.')
                    diagnosis['status']='RESOLVED'
                    diagnosis['recommended_action']='Corrected the intentionally invalid lab image to nginx:stable-alpine; Deployment rollout is Ready.'
                    diagnosis['approval_required']=False
                    diagnosis['verification']=['Deployment observedGeneration matches generation.','Ready replicas equal desired replicas.','The lab Deployment rollout is healthy.']
                elif fix.get('executed'):
                    remediation_text = fix.get('message','Image update requested; rollout not yet verified.')
                    diagnosis['status']='ACTION_REQUIRED'
                    diagnosis['approval_required']=False
                else:
                    diagnosis['lab_remediation']=fix
            with connect() as db:
                if final_status == 'resolved':
                    db.execute("UPDATE incidents SET status='resolved',ticket_status='done',remediation=%s,resolution=%s,evidence=%s,proposal=%s,resolved_at=now(),updated_at=now(),processing_started_at=NULL WHERE identifier=%s",
                      (remediation_text,remediation_text,json.dumps(pod_evidence,ensure_ascii=False,default=str),json.dumps(diagnosis,ensure_ascii=False,default=str),identifier))
                    add_event(db,identifier,'remediation_verified',remediation_text[:1500])
                else:
                    db.execute("UPDATE incidents SET status='analysis_ready',evidence=%s,proposal=%s,remediation=%s,updated_at=now(),processing_started_at=NULL WHERE identifier=%s",
                      (json.dumps(pod_evidence,ensure_ascii=False,default=str),json.dumps(diagnosis,ensure_ascii=False,default=str),remediation_text,identifier))
                    add_event(db,identifier,'ai_investigation_completed',str(diagnosis.get('overall_summary') or diagnosis.get('root_cause') or 'Kubernetes AI investigation completed')[:1500])
            log.info('Created and investigated Kubernetes incident ticket %s for %s/%s',identifier,ns,name)
        except Exception as exc:
            # Do not label a ticket failed merely because an optional AI provider
            # failed. The collected evidence remains available for manual review.
            fallback={'status':'ACTION_REQUIRED','summary':f'Investigation partially completed for {ns}/{name}.',
              'overall_summary':'Evidence was collected, but automated diagnosis could not complete.',
              'likely_cause':summary,'confidence':'LOW','recommended_action':'Review Kubernetes events and pod specification; no changes were made.',
              'steps':['Review collected pod events.','Inspect the owning Deployment image and rollout history.'],
              'facts':[summary],'commands':[f'kubectl describe pod {name} -n {ns}'],'verification':['Confirm pod reaches Ready.'],
              'approval_required':True,'risk':'Not assessed; no remediation executed.'}
            with connect() as db:
                db.execute("UPDATE incidents SET status='analysis_ready',proposal=%s,error=%s,processing_started_at=NULL,updated_at=now() WHERE identifier=%s",(json.dumps(fallback),str(exc)[:2500],identifier))
                add_event(db,identifier,'ai_investigation_degraded','Evidence retained; no automatic remediation was performed.')
            log.exception('Kubernetes investigation degraded for ticket %s',identifier)
    # Close automatically detected incidents only after the pod is no longer
    # present in the unhealthy set. This is a live-state check, not an AI claim.
    unhealthy_now={f"{p.get('namespace','default')}/{p.get('name','unknown')}" for p in evidence.get('pods', []) if p.get('phase') not in ('Running','Succeeded') or any((c.get('waiting_reason') or (not c.get('ready') and p.get('phase')=='Running')) for c in p.get('containers', []))}
    if namespace is not None or pod_name is not None:
        return
    with connect() as db:
        active=db.execute("SELECT identifier,service FROM incidents WHERE source='kubernetes' AND status NOT IN ('resolved','failed') AND created_at < now() - interval '5 minutes'").fetchall()
        for identifier,service in active:
            if service not in unhealthy_now:
                db.execute("UPDATE incidents SET status='resolved',ticket_status='done',resolved_at=now(),updated_at=now(),resolution='Kubernetes monitor verified the pod is no longer unhealthy.' WHERE identifier=%s",(identifier,))
                add_event(db,identifier,'incident_resolved','Kubernetes monitor verified recovery; ticket closed automatically.')
