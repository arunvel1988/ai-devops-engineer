#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
python -m compileall -q app
python - <<'PY'
import ast
from pathlib import Path
routes=set()
for source in Path('app').glob('*.py'):
    tree=ast.parse(source.read_text())
    routes.update(d.args[0].value for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) for d in n.decorator_list if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr in {'get','post','put','delete'} and d.args and isinstance(d.args[0],ast.Constant))
required={'/kubernetes','/kubernetes/labs','/kubernetes/connections','/api/monitoring/containers'}
missing=required-routes
if missing:
    raise SystemExit('Missing routes: '+', '.join(sorted(missing)))
print('Python syntax compilation: OK')
print('Required HTTP route declarations: OK')
main_source=Path('app/main.py').read_text()
assert "','.join(c.image.tags)" not in main_source, 'Docker monitor must not inspect lazy image.tags'
assert "get_pod_logs" in Path('app/k8s_mcp_client.py').read_text() and "'context':{'type':'string'" in Path('app/k8s_mcp_client.py').read_text(), 'MCP logs tool must accept context'
assert "nginx:uade-invalid-test" in Path('app/k8s_auto_incidents.py').read_text(), 'Known lab fixture remediation missing'
print('Docker image-inspect regression guard: OK')
print('Kubernetes lab remediation and MCP context checks: OK')
try:
    import yaml
    compose=yaml.safe_load(Path('docker-compose.yml').read_text())
    for service in ('agent','worker'):
        svc=compose['services'][service]
        assert '/var/run/docker.sock:/var/run/docker.sock' in svc.get('volumes',[])
        assert svc.get('environment',{}).get('DOCKER_HOST') == 'unix:///var/run/docker.sock'
    print('Docker Compose YAML and socket mounts: OK')
except ImportError:
    print('PyYAML unavailable; skipped YAML parsing (install requirements to enable).')
PY
if command -v docker >/dev/null 2>&1; then
  docker-compose config -q
  echo 'Docker Compose config: OK'
else
  echo 'Docker Compose CLI not installed; skipped Compose config validation.'
fi
echo 'UADE v21.2 static validation passed.'
