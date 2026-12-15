import os

def get(name, default=""):
    return os.getenv(name, default)

GROQ_API_KEY = get("GROQ_API_KEY")
GROQ_MODEL = get("GROQ_MODEL", "openai/gpt-oss-120b")
GITHUB_TOKEN = get("GITHUB_TOKEN")
DATABASE_URL = get("DATABASE_URL")
APPROVAL_API_KEY = get("APPROVAL_API_KEY")
DASHBOARD_ACCESS_KEY = get("DASHBOARD_ACCESS_KEY")
N8N_WEBHOOK_KEY = get("N8N_WEBHOOK_KEY")
N8N_APPROVAL_WEBHOOK_URL = get("N8N_APPROVAL_WEBHOOK_URL", "http://n8n:5678/webhook/uade-approval")
N8N_EVENT_WEBHOOK_URL = get("N8N_EVENT_WEBHOOK_URL", "http://n8n:5678/webhook/uade-event")
PROMETHEUS_URL = get("PROMETHEUS_URL", "http://prometheus:9090")
POLL_SECONDS = int(get("POLL_SECONDS", "5"))
ALLOWED_RESTART_CONTAINERS = {x.strip() for x in get("ALLOWED_RESTART_CONTAINERS", "demo-web").split(",") if x.strip()}
ALLOWED_STOP_CONTAINERS = {x.strip() for x in get("ALLOWED_STOP_CONTAINERS", "uade-cpu-demo").split(",") if x.strip()}
ALLOWED_START_CONTAINERS = {x.strip() for x in get("ALLOWED_START_CONTAINERS", "demo-web").split(",") if x.strip()}
AUTO_RESOLVE_VERIFIED = get("AUTO_RESOLVE_VERIFIED", "true").lower() == "true"
GENERIC_TIMEZONE = get("GENERIC_TIMEZONE", "Asia/Kolkata")

AUTONOMY_MODE = get("AUTONOMY_MODE", "bounded_autonomous")
PROJECT_TASK_MAX_ATTEMPTS = max(1, min(5, int(get("PROJECT_TASK_MAX_ATTEMPTS", "2"))))
