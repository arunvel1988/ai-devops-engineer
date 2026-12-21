"""Provider-neutral connection registry for Kubernetes and CI/CD systems.
Credentials are encrypted at rest with a key derived from DASHBOARD_ACCESS_KEY.
This registry validates connectivity; provider-specific incident ingestion and
remediation adapters are enabled incrementally and are not implied by a saved row.
"""
import base64, hashlib, json, os, tempfile
from typing import Any
from fastapi import APIRouter, Header, HTTPException, Request
from cryptography.fernet import Fernet, InvalidToken
import httpx
from . import config
from .db import connect

router = APIRouter()


def _fernet():
    secret = (config.DASHBOARD_ACCESS_KEY or '').encode()
    if not secret:
        raise HTTPException(500, 'DASHBOARD_ACCESS_KEY must be configured')
    key = base64.urlsafe_b64encode(hashlib.sha256(b'uade-provider-v1:' + secret).digest())
    return Fernet(key)


def _auth(key):
    if not config.DASHBOARD_ACCESS_KEY or key != config.DASHBOARD_ACCESS_KEY:
        raise HTTPException(401, 'Dashboard access key is missing or invalid')


def init_provider_db():
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS provider_connections (
          id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,
          provider TEXT NOT NULL, endpoint TEXT NOT NULL DEFAULT '', environment TEXT NOT NULL DEFAULT 'development',
          credential_ciphertext TEXT NOT NULL DEFAULT '', settings JSONB NOT NULL DEFAULT '{}'::jsonb,
          status TEXT NOT NULL DEFAULT 'not_tested', last_test_at TIMESTAMPTZ,
          last_test_message TEXT NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now())""")



def seed_default_connections():
    """Create the initial Kind and GitHub connection records once.

    Kind uses the kubeconfig mounted into the agent container. GitHub reuses
    GITHUB_TOKEN when configured; otherwise it creates a visible connection
    placeholder that the operator can complete from the UI.
    """
    kube_path = os.getenv('KUBECONFIG', '/root/.kube/config')
    kube_text = ''
    endpoint = ''
    try:
        with open(kube_path, 'r', encoding='utf-8') as f:
            kube_text = f.read()
        import yaml
        doc = yaml.safe_load(kube_text) or {}
        current = doc.get('current-context', '')
        context = next((x for x in doc.get('contexts', []) if x.get('name') == current), {})
        cluster_name = (context.get('context') or {}).get('cluster')
        cluster = next((x for x in doc.get('clusters', []) if x.get('name') == cluster_name), {})
        endpoint = ((cluster.get('cluster') or {}).get('server') or '').strip()
    except Exception:
        kube_text = ''
    github_token = os.getenv('GITHUB_TOKEN', '').strip()
    with connect() as db:
        exists = db.execute("SELECT id FROM provider_connections WHERE category='kubernetes' AND provider='kind' AND name='Kind Lab' LIMIT 1").fetchone()
        if not exists and kube_text and endpoint:
            cipher = _fernet().encrypt(kube_text.encode()).decode()
            db.execute("""INSERT INTO provider_connections(name,category,provider,endpoint,environment,credential_ciphertext,status,last_test_message)
                VALUES('Kind Lab','kubernetes','kind',%s,'development',%s,'not_tested','Default local Kind connection; run Test connection.')""", (endpoint,cipher))
        exists = db.execute("SELECT id FROM provider_connections WHERE category='cicd' AND provider='github' AND name='GitHub' LIMIT 1").fetchone()
        if not exists:
            cipher = _fernet().encrypt(github_token.encode()).decode() if github_token else ''
            status = 'not_tested' if github_token else 'needs_credentials'
            message = 'Default GitHub connection from GITHUB_TOKEN.' if github_token else 'Add a GitHub token using Edit connection, then test access.'
            db.execute("""INSERT INTO provider_connections(name,category,provider,endpoint,environment,credential_ciphertext,status,last_test_message)
                VALUES('GitHub','cicd','github','https://api.github.com','development',%s,%s,%s)""", (cipher,status,message))

def _public(row):
    return {'id': row[0], 'name': row[1], 'category': row[2], 'provider': row[3],
            'endpoint': row[4], 'environment': row[5], 'settings': row[6] or {},
            'status': row[7], 'last_test_at': row[8].isoformat() if row[8] else None,
            'last_test_message': row[9], 'created_at': row[10].isoformat() if row[10] else None,
            'has_credential': bool(row[11])}


@router.get('/api/connections')
async def list_connections(x_dashboard_key: str = Header(default='')):
    _auth(x_dashboard_key)
    with connect() as db:
        rows = db.execute("""SELECT id,name,category,provider,endpoint,environment,settings,status,
          last_test_at,last_test_message,created_at,credential_ciphertext FROM provider_connections ORDER BY created_at DESC""").fetchall()
    return {'connections': [_public(r) for r in rows]}


@router.post('/api/connections')
async def create_connection(request: Request, x_dashboard_key: str = Header(default='')):
    _auth(x_dashboard_key)
    body = await request.json()
    name = str(body.get('name', '')).strip()[:120]
    category = str(body.get('category', '')).lower().strip()
    provider = str(body.get('provider', '')).lower().strip()
    endpoint = str(body.get('endpoint', '')).strip()[:1000]
    environment = str(body.get('environment', 'development')).lower().strip()
    credential = str(body.get('credential', '') or '')
    settings = body.get('settings') or {}
    allowed = {
      'kubernetes': {'kind','eks','gke','aks','openshift','kubernetes'},
      'cicd': {'github','gitlab','azure_devops','jenkins'},
    }
    if category not in allowed or provider not in allowed[category]:
        raise HTTPException(400, 'Unsupported provider/category combination')
    if not name: raise HTTPException(400, 'Connection name is required')
    if category == 'kubernetes' and not credential:
        raise HTTPException(400, 'Paste the cluster kubeconfig YAML in the credential field')
    if category == 'kubernetes' and (not endpoint or not endpoint.startswith(('https://','http://'))):
        raise HTTPException(400, 'Kubernetes API server endpoint is required (https://host:port)')
    if category == 'cicd' and provider in {'github','gitlab','azure_devops','jenkins'} and not credential:
        raise HTTPException(400, 'A provider access token or API credential is required')
    if not isinstance(settings, dict): raise HTTPException(400, 'settings must be an object')
    cipher = _fernet().encrypt(credential.encode()).decode() if credential else ''
    with connect() as db:
        row = db.execute("""INSERT INTO provider_connections(name,category,provider,endpoint,environment,credential_ciphertext,settings)
          VALUES(%s,%s,%s,%s,%s,%s,%s::jsonb)
          RETURNING id,name,category,provider,endpoint,environment,settings,status,last_test_at,last_test_message,created_at,credential_ciphertext""",
          (name,category,provider,endpoint,environment,cipher,json.dumps(settings))).fetchone()
    return {'connection': _public(row)}


@router.put('/api/connections/{connection_id}')
async def update_connection(connection_id: int, request: Request, x_dashboard_key: str = Header(default='')):
    _auth(x_dashboard_key)
    body = await request.json()
    with connect() as db:
        row = db.execute('SELECT category,provider FROM provider_connections WHERE id=%s', (connection_id,)).fetchone()
        if not row: raise HTTPException(404, 'Connection not found')
        endpoint = body.get('endpoint')
        name = body.get('name')
        environment = body.get('environment')
        settings = body.get('settings')
        credential = body.get('credential')
        fields=[]; values=[]
        for column, value in [('name',name),('endpoint',endpoint),('environment',environment)]:
            if value is not None:
                fields.append(column+'=%s'); values.append(str(value).strip())
        if settings is not None:
            if not isinstance(settings, dict): raise HTTPException(400, 'settings must be an object')
            fields.append('settings=%s::jsonb'); values.append(json.dumps(settings))
        if credential is not None and str(credential):
            fields.append('credential_ciphertext=%s'); values.append(_fernet().encrypt(str(credential).encode()).decode())
        if not fields: return {'updated': True, 'id': connection_id}
        fields.append('updated_at=now()'); values.append(connection_id)
        db.execute('UPDATE provider_connections SET '+','.join(fields)+' WHERE id=%s', values)
    return {'updated': True, 'id': connection_id}


@router.delete('/api/connections/{connection_id}')
async def delete_connection(connection_id: int, x_dashboard_key: str = Header(default='')):
    _auth(x_dashboard_key)
    with connect() as db:
        cur = db.execute('DELETE FROM provider_connections WHERE id=%s', (connection_id,))
        if cur.rowcount == 0: raise HTTPException(404, 'Connection not found')
    return {'deleted': True, 'id': connection_id}


async def _test_kubernetes(provider, endpoint, credential):
    from kubernetes import client, config as kube_config
    import yaml
    try: parsed = yaml.safe_load(credential)
    except Exception as exc: raise ValueError(f'Invalid kubeconfig YAML: {exc}')
    if not isinstance(parsed, dict) or not parsed.get('clusters') or not parsed.get('users'):
        raise ValueError('Kubeconfig must contain clusters and users')
    fd, path = tempfile.mkstemp(prefix='uade-kube-', text=True)
    try:
        os.write(fd, credential.encode()); os.close(fd)
        kube_config.load_kube_config(config_file=path)
        cfg = client.Configuration.get_default_copy()
        if endpoint:
            cfg.host = endpoint.rstrip('/')
        api_client = client.ApiClient(configuration=cfg)
        api = client.CoreV1Api(api_client)
        nodes = api.list_node(_request_timeout=12)
        namespaces = api.list_namespace(_request_timeout=12)
        return f'Connected: Kubernetes API responded; {len(nodes.items)} node(s), {len(namespaces.items)} namespace(s).'
    finally:
        try: os.close(fd)
        except OSError: pass
        try: os.unlink(path)
        except OSError: pass


async def _test_cicd(provider, endpoint, credential, settings):
    timeout = httpx.Timeout(15)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as c:
        if provider == 'github':
            base=(endpoint or 'https://api.github.com').rstrip('/')
            r = await c.get(base + '/user', headers={'Authorization': f'Bearer {credential}', 'Accept':'application/vnd.github+json'})
            r.raise_for_status(); return f"Connected to GitHub as {r.json().get('login','authenticated user')}"
        if provider == 'gitlab':
            base = (endpoint or 'https://gitlab.com').rstrip('/')
            r = await c.get(base + '/api/v4/user', headers={'PRIVATE-TOKEN': credential})
            r.raise_for_status(); return f"Connected to GitLab as {r.json().get('username','authenticated user')}"
        if provider == 'azure_devops':
            org = endpoint.rstrip('/')
            if not org: raise ValueError('Azure DevOps organization URL is required')
            import base64 as b64
            auth = b64.b64encode((':' + credential).encode()).decode()
            r = await c.get(org + '/_apis/projects?api-version=7.1', headers={'Authorization': 'Basic ' + auth})
            r.raise_for_status(); return f"Connected to Azure DevOps; {len(r.json().get('value', []))} project(s) visible."
        if provider == 'jenkins':
            base = endpoint.rstrip('/')
            user = str(settings.get('username',''))
            if not base or not user: raise ValueError('Jenkins URL and username are required')
            r = await c.get(base + '/api/json', auth=(user, credential))
            r.raise_for_status(); return f"Connected to Jenkins; {len(r.json().get('jobs', []))} job(s) visible."
    raise ValueError('No connection test available for this provider')


@router.post('/api/connections/{connection_id}/test')
async def test_connection(connection_id: int, x_dashboard_key: str = Header(default='')):
    _auth(x_dashboard_key)
    with connect() as db:
        row = db.execute('SELECT id,category,provider,endpoint,credential_ciphertext,settings FROM provider_connections WHERE id=%s', (connection_id,)).fetchone()
    if not row: raise HTTPException(404, 'Connection not found')
    try:
        credential = _fernet().decrypt(row[4].encode()).decode() if row[4] else ''
        if row[1] == 'kubernetes': message = await _test_kubernetes(row[2], row[3], credential)
        elif row[1] == 'cicd': message = await _test_cicd(row[2], row[3], credential, row[5] or {})
        else: raise ValueError('Unsupported connection category')
        status = 'connected'
    except Exception as exc:
        message = str(exc)[:1000]
        status = 'error'
    with connect() as db:
        db.execute('UPDATE provider_connections SET status=%s,last_test_at=now(),last_test_message=%s,updated_at=now() WHERE id=%s', (status,message,connection_id))
    return {'id': connection_id, 'status': status, 'message': message}


async def _discover_kubernetes(endpoint: str, credential: str):
    """Discover cluster resources using the saved kubeconfig and optional API override."""
    from kubernetes import client, config as kube_config
    fd, path = tempfile.mkstemp(prefix='uade-kube-discover-', text=True)
    try:
        os.write(fd, credential.encode()); os.close(fd)
        kube_config.load_kube_config(config_file=path)
        cfg = client.Configuration.get_default_copy()
        if endpoint:
            cfg.host = endpoint.rstrip('/')
        api_client = client.ApiClient(configuration=cfg)
        core = client.CoreV1Api(api_client)
        apps = client.AppsV1Api(api_client)
        version = client.VersionApi(api_client).get_code()
        nodes = core.list_node(_request_timeout=15)
        namespaces = core.list_namespace(_request_timeout=15)
        pods = core.list_pod_for_all_namespaces(_request_timeout=15)
        services = core.list_service_for_all_namespaces(_request_timeout=15)
        deployments = apps.list_deployment_for_all_namespaces(_request_timeout=15)
        events = core.list_event_for_all_namespaces(_request_timeout=15)
        return {'provider':'kubernetes','cluster':{'git_version':version.git_version,'platform':version.platform},
          'resources':[
            {'type':'namespace','id':x.metadata.name,'name':x.metadata.name} for x in namespaces.items
          ] + [{'type':'node','id':x.metadata.name,'name':x.metadata.name,'status':(x.status.conditions[-1].type if x.status.conditions else 'Unknown')} for x in nodes.items]
          + [{'type':'deployment','id':f'{x.metadata.namespace}/{x.metadata.name}','name':x.metadata.name,'namespace':x.metadata.namespace} for x in deployments.items]
          + [{'type':'pod','id':f'{x.metadata.namespace}/{x.metadata.name}','name':x.metadata.name,'namespace':x.metadata.namespace,'phase':x.status.phase} for x in pods.items]
          + [{'type':'service','id':f'{x.metadata.namespace}/{x.metadata.name}','name':x.metadata.name,'namespace':x.metadata.namespace} for x in services.items]
          + [{'type':'event','id':f'{x.metadata.namespace}/{x.metadata.name}','name':x.reason or x.metadata.name,'namespace':x.metadata.namespace,'message':(x.message or '')[:300]} for x in events.items]}
    finally:
        try: os.close(fd)
        except OSError: pass
        try: os.unlink(path)
        except OSError: pass


async def _discover_cicd(provider: str, endpoint: str, credential: str, settings: dict):
    timeout = httpx.Timeout(25)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as c:
        if provider == 'github':
            base=(endpoint or 'https://api.github.com').rstrip('/')
            headers={'Authorization':f'Bearer {credential}','Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'}
            repos=[]
            r=await c.get(base+'/user/repos?per_page=100&sort=updated',headers=headers);r.raise_for_status()
            for repo in r.json():
                repos.append({'type':'repository','id':str(repo['id']),'name':repo['full_name'],'default_branch':repo.get('default_branch')})
            workflows=[]
            for repo in repos[:50]:
                owner,name=repo['name'].split('/',1)
                wr=await c.get(f'{base}/repos/{owner}/{name}/actions/workflows?per_page=100',headers=headers)
                if wr.is_success:
                    workflows += [{'type':'workflow','id':f"{repo['id']}:{w['id']}",'name':f"{repo['name']} / {w['name']}",'repository':repo['name']} for w in wr.json().get('workflows',[])]
            return {'provider':provider,'resources':repos+workflows,'note':'Workflow discovery is limited to the first 50 visible repositories.'}
        if provider == 'gitlab':
            base=(endpoint or 'https://gitlab.com').rstrip('/'); headers={'PRIVATE-TOKEN':credential}
            r=await c.get(base+'/api/v4/projects?membership=true&simple=true&per_page=100&order_by=last_activity_at',headers=headers);r.raise_for_status()
            projects=[{'type':'project','id':str(p['id']),'name':p['path_with_namespace'],'default_branch':p.get('default_branch')} for p in r.json()]
            pipelines=[]
            for p in projects[:50]:
                pr=await c.get(f"{base}/api/v4/projects/{p['id']}/pipelines?per_page=20",headers=headers)
                if pr.is_success:
                    pipelines += [{'type':'pipeline','id':f"{p['id']}:{x['id']}",'name':f"{p['name']} / pipeline {x['id']}",'project':p['name'],'status':x.get('status')} for x in pr.json()]
            return {'provider':provider,'resources':projects+pipelines,'note':'Recent pipeline discovery is limited to the first 50 visible projects.'}
        if provider == 'azure_devops':
            base=endpoint.rstrip('/'); auth=base64.b64encode((':'+credential).encode()).decode(); headers={'Authorization':'Basic '+auth}
            r=await c.get(base+'/_apis/projects?api-version=7.1',headers=headers);r.raise_for_status()
            projects=r.json().get('value',[]); resources=[]
            for p in projects:
                resources.append({'type':'project','id':p['id'],'name':p['name']})
                pr=await c.get(base+'/'+p['name']+'/_apis/git/repositories?api-version=7.1',headers=headers)
                if pr.is_success:
                    resources += [{'type':'repository','id':x['id'],'name':p['name']+' / '+x['name'],'project':p['name']} for x in pr.json().get('value',[])]
                pl=await c.get(base+'/'+p['name']+'/_apis/pipelines?api-version=7.1',headers=headers)
                if pl.is_success:
                    resources += [{'type':'pipeline','id':str(x['id']),'name':p['name']+' / '+x['name'],'project':p['name']} for x in pl.json().get('value',[])]
            return {'provider':provider,'resources':resources}
        if provider == 'jenkins':
            base=endpoint.rstrip('/'); user=str(settings.get('username',''))
            if not user: raise ValueError('Jenkins username is required')
            r=await c.get(base+'/api/json?tree=jobs[name,url,color,_class]',auth=(user,credential));r.raise_for_status()
            return {'provider':provider,'resources':[{'type':'job','id':x['url'],'name':x['name'],'status':x.get('color')} for x in r.json().get('jobs',[])]}
    raise ValueError('Discovery is not implemented for this provider')


@router.post('/api/connections/{connection_id}/discover')
async def discover_connection(connection_id: int, x_dashboard_key: str = Header(default='')):
    _auth(x_dashboard_key)
    with connect() as db:
        row=db.execute('SELECT category,provider,endpoint,credential_ciphertext,settings FROM provider_connections WHERE id=%s',(connection_id,)).fetchone()
    if not row: raise HTTPException(404,'Connection not found')
    try:
        credential=_fernet().decrypt(row[3].encode()).decode() if row[3] else ''
        result=await (_discover_kubernetes(row[2],credential) if row[0]=='kubernetes' else _discover_cicd(row[1],row[2],credential,row[4] or {}))
        result['connection_id']=connection_id
        return result
    except Exception as exc:
        raise HTTPException(502, f'Resource discovery failed: {str(exc)[:800]}')


@router.put('/api/connections/{connection_id}/selection')
async def save_connection_selection(connection_id: int, request: Request, x_dashboard_key: str = Header(default='')):
    _auth(x_dashboard_key)
    body=await request.json(); selected=body.get('selected',[])
    if not isinstance(selected,list) or len(selected)>5000 or not all(isinstance(x,str) for x in selected):
        raise HTTPException(400,'selected must be an array of resource IDs')
    with connect() as db:
        row=db.execute('SELECT settings FROM provider_connections WHERE id=%s',(connection_id,)).fetchone()
        if not row: raise HTTPException(404,'Connection not found')
        settings=row[0] or {}; settings['selected_resources']=selected
        db.execute('UPDATE provider_connections SET settings=%s::jsonb,updated_at=now() WHERE id=%s',(json.dumps(settings),connection_id))
    return {'saved':True,'selected_count':len(selected)}
