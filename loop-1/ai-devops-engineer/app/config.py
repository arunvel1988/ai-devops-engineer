import os

def get(name, default=""):
    return os.getenv(name, default)

PLANE_API_URL = get("PLANE_API_URL", "http://host.docker.internal:8081").rstrip("/")
PLANE_API_KEY = get("PLANE_API_KEY")
PLANE_WORKSPACE_SLUG = get("PLANE_WORKSPACE_SLUG")
PLANE_PROJECT_ID = get("PLANE_PROJECT_ID")
PLANE_ASSIGNEE_EMAIL = get("PLANE_ASSIGNEE_EMAIL").strip().lower()
GROQ_API_KEY = get("GROQ_API_KEY")
GROQ_MODEL = get("GROQ_MODEL", "openai/gpt-oss-120b")
DATABASE_URL = get("DATABASE_URL")
POLL_SECONDS = int(get("POLL_SECONDS", "15"))
APPROVAL_API_KEY = get("APPROVAL_API_KEY")
AUTO_CLOSE_VERIFIED = get("AUTO_CLOSE_VERIFIED", "true").lower() == "true"
PLANE_DONE_STATE = get("PLANE_DONE_STATE", "Done").strip() or "Done"
IN_PROGRESS_STATE = get("PLANE_IN_PROGRESS_STATE", "In Progress")
ALLOWED_RESTART_CONTAINERS = {
    item.strip() for item in get("ALLOWED_RESTART_CONTAINERS", "demo-web").split(",") if item.strip()
}

# Dashboard and n8n approval orchestration
DASHBOARD_ACCESS_KEY = get("DASHBOARD_ACCESS_KEY")
N8N_APPROVAL_WEBHOOK_URL = get("N8N_APPROVAL_WEBHOOK_URL", "http://n8n:5678/webhook/uade-approval")
N8N_WEBHOOK_KEY = get("N8N_WEBHOOK_KEY")
PROMETHEUS_URL = get("PROMETHEUS_URL", "http://prometheus:9090")
N8N_EVENT_WEBHOOK_URL = get("N8N_EVENT_WEBHOOK_URL", "http://n8n:5678/webhook/uade-event")
