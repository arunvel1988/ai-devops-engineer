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
AUTO_CLOSE_VERIFIED = get("AUTO_CLOSE_VERIFIED", "false").lower() == "true"
IN_PROGRESS_STATE = get("PLANE_IN_PROGRESS_STATE", "In Progress")
ALLOWED_RESTART_CONTAINERS = {
    item.strip() for item in get("ALLOWED_RESTART_CONTAINERS", "demo-web").split(",") if item.strip()
}
