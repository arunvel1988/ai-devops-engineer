#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
if ! docker exec uade-direct-ollama ollama list >/dev/null 2>&1; then echo "Ollama container is not ready. Run ./start.sh first."; exit 1; fi
docker exec uade-direct-ollama ollama list
docker compose exec -T agent python - <<'PYCODE'
import json, urllib.request
url = "http://ollama:11434/api/chat"
payload = {
    "model": "qwen3:8b",
    "messages": [{"role": "user", "content": "/no_think\nReply exactly: OLLAMA_OK"}],
    "stream": False,
    "think": False,
    "options": {"temperature": 0, "num_predict": 80},
}
req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=180) as response:
    data = json.load(response)
content = (data.get("message") or {}).get("content") or ""
print("Ollama response:", content)
if not content.strip():
    raise SystemExit("Ollama returned empty content; inspect model/runtime compatibility.")
PYCODE
echo "Native Ollama Qwen3 test completed."
