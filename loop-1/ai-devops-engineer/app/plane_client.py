import html
import httpx
from . import config

def configured():
    return bool(config.PLANE_API_URL and config.PLANE_API_KEY and
                config.PLANE_WORKSPACE_SLUG and config.PLANE_PROJECT_ID)

def headers():
    return {
        "X-Api-Key": config.PLANE_API_KEY,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

def project_path():
    return (f"/api/v2/workspaces/{config.PLANE_WORKSPACE_SLUG}"
            f"/projects/{config.PLANE_PROJECT_ID}")

async def create_work_item(alert):
    """Create and assign a Plane work item. This is called by Alertmanager's relay only."""
    if not configured():
        raise RuntimeError("Plane API is not configured. Check PLANE_* values in .env.")
    labels = alert.get("labels") or {}
    annotations = alert.get("annotations") or {}
    alert_name = labels.get("alertname", "InfrastructureAlert")
    summary = annotations.get("summary") or f"{alert_name}: infrastructure incident"
    description = annotations.get("description") or "Alertmanager reported an infrastructure incident."
    fingerprint = alert.get("fingerprint") or ""
    detail_html = (
        "<h3>Alertmanager incident</h3>"
        f"<p><b>Alert:</b> {html.escape(alert_name)}</p>"
        f"<p><b>Severity:</b> {html.escape(str(labels.get('severity', 'unknown')))}</p>"
        f"<p><b>Service:</b> {html.escape(str(labels.get('service', labels.get('job', 'unknown'))))}</p>"
        f"<p><b>Description:</b> {html.escape(str(description))}</p>"
        f"<p><b>Fingerprint:</b> {html.escape(fingerprint)}</p>"
        f"<h4>Labels</h4><pre>{html.escape(str(labels))}</pre>"
        f"<h4>Annotations</h4><pre>{html.escape(str(annotations))}</pre>"
        f"<p>Created automatically by Alertmanager → Plane Relay. AI investigation starts only after assignment.</p>"
    )
    priority = "urgent" if str(labels.get("severity", "")).lower() in ("critical", "page") else "high"
    body = {
        "name": str(summary)[:255],
        "description_html": detail_html,
        "priority": priority,
        "external_source": "prometheus-alertmanager",
        "external_id": fingerprint[:255],
    }
    if config.PLANE_ASSIGNEE_EMAIL:
        body["assignees"] = [config.PLANE_ASSIGNEE_EMAIL]
    url = config.PLANE_API_URL + project_path() + "/work-items/"
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(url, headers=headers(), json=body)
        response.raise_for_status()
        return response.json()

async def list_work_items():
    url = config.PLANE_API_URL + project_path() + "/work-items/"
    params = {
        "expand": "assignees,state",
        "fields": "id,name,description_html,identifier,priority,assignee_ids,created_at,external_id,external_source,state_id",
        "count": "false",
        "order_by": "-created_at",
    }
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(url, headers=headers(), params=params)
        response.raise_for_status()
        data = response.json()
        if isinstance(data, list):
            return data
        return data.get("results", data.get("items", []))

async def add_comment(work_item_id, message, external_id):
    url = (config.PLANE_API_URL + project_path() +
           f"/work-items/{work_item_id}/comments/upsert/")
    body = {
        "comment_html": "<p>" + html.escape(message).replace("\n", "<br>") + "</p>",
        "access": "INTERNAL",
        "external_source": "universal-ai-devops-agent",
        "external_id": external_id[:255],
    }
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(url, headers=headers(), json=body)
        response.raise_for_status()
        return response.json()

async def update_state(work_item_id, state_name):
    """Move a Plane work item to a named workflow state (e.g. Done).

    Plane API v2 accepts `state` as the exact state name, resolved
    case-insensitively within the project. A failure is raised so the
    incident workflow never silently claims the ticket was closed.
    """
    if not state_name:
        raise ValueError("Plane target state name is empty")
    url = config.PLANE_API_URL + project_path() + f"/work-items/{work_item_id}/"
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.patch(url, headers=headers(), json={"state": state_name})
        if response.is_error:
            raise RuntimeError(
                f"Plane could not move {work_item_id} to state '{state_name}' "
                f"(HTTP {response.status_code}): {response.text[:1200]}"
            )
        return response.json() if response.content else {"id": work_item_id, "state": state_name}
