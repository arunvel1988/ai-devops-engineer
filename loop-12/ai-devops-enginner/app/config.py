import os

def get(name, default=""):
    return os.getenv(name, default)

# Provider abstraction: switch only these LLM_* settings; agent workflows stay unchanged.
LLM_PROVIDER_NAME = get("LLM_PROVIDER_NAME", "Ollama")
LLM_API_STYLE = get("LLM_API_STYLE", "openai").lower()  # openai | anthropic
LLM_BASE_URL = get("LLM_BASE_URL", "http://ollama:11434/v1").rstrip("/")
LLM_API_KEY = get("LLM_API_KEY", "ollama")
LLM_MODEL = get("LLM_MODEL", "qwen3:8b")
LLM_TIMEOUT = float(get("LLM_TIMEOUT", "300"))
LLM_MAX_TOKENS = int(get("LLM_MAX_TOKENS", "7000"))
LLM_ANALYSIS_TIMEOUT = float(get("LLM_ANALYSIS_TIMEOUT", "300"))
LLM_ANALYSIS_MAX_TOKENS = int(get("LLM_ANALYSIS_MAX_TOKENS", "900"))
LLM_SMALL_MODEL = get("LLM_SMALL_MODEL", "qwen3:1.7b")
LLM_SMALL_TIMEOUT = float(get("LLM_SMALL_TIMEOUT", "75"))

LLM_CHAT_MODEL = get("LLM_CHAT_MODEL", "")
LLM_CHAT_TIMEOUT = float(get("LLM_CHAT_TIMEOUT", "90"))

GITHUB_TOKEN = get("GITHUB_TOKEN")
GITHUB_WEBHOOK_SECRET = get("GITHUB_WEBHOOK_SECRET")
DATABASE_URL = get("DATABASE_URL")
APPROVAL_API_KEY = get("APPROVAL_API_KEY")
DASHBOARD_ACCESS_KEY = get("DASHBOARD_ACCESS_KEY")
N8N_WEBHOOK_KEY = get("N8N_WEBHOOK_KEY")
N8N_APPROVAL_WEBHOOK_URL = get("N8N_APPROVAL_WEBHOOK_URL", "http://n8n:5678/webhook/uade-approval")
N8N_EVENT_WEBHOOK_URL = get("N8N_EVENT_WEBHOOK_URL", "http://n8n:5678/webhook/uade-event")
PROMETHEUS_URL = get("PROMETHEUS_URL", "http://prometheus:9090")
POLL_SECONDS = int(get("POLL_SECONDS", "10"))
ALLOWED_RESTART_CONTAINERS = {x.strip() for x in get("ALLOWED_RESTART_CONTAINERS", "uade-direct-demo-web").split(",") if x.strip()}
ALLOWED_STOP_CONTAINERS = {x.strip() for x in get("ALLOWED_STOP_CONTAINERS", "uade-direct-cpu-demo,uade-direct-mem-demo").split(",") if x.strip()}
ALLOWED_START_CONTAINERS = {x.strip() for x in get("ALLOWED_START_CONTAINERS", "uade-direct-demo-web").split(",") if x.strip()}
AUTO_RESOLVE_VERIFIED = get("AUTO_RESOLVE_VERIFIED", "true").lower() == "true"
GENERIC_TIMEZONE = get("GENERIC_TIMEZONE", "Asia/Kolkata")
AUTONOMY_MODE = get("AUTONOMY_MODE", "bounded_autonomous")
PROJECT_TASK_MAX_ATTEMPTS = max(1, min(3, int(get("PROJECT_TASK_MAX_ATTEMPTS", "2"))))

K8S_AUTO_INCIDENTS_ENABLED = get('K8S_AUTO_INCIDENTS_ENABLED', 'true').lower() == 'true'
K8S_AUTO_SCAN_SECONDS = int(get('K8S_AUTO_SCAN_SECONDS', '60'))
