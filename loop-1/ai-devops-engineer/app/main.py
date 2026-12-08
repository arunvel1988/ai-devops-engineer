import asyncio, html, json, logging
from fastapi import FastAPI, Request, HTTPException, Header
from . import config
from .db import init_db, connect
from .plane_client import configured, list_work_items, add_comment, update_state
from .investigation import collect_evidence
from .llm import analyse
from pathlib import Path
import httpx
from fastapi.responses import FileResponse

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ai-devops-agent")
app = FastAPI(title="Universal AI DevOps Engineer - Incident Intelligence Platform")
DASHBOARD_FILE = Path(__file__).resolve().parent.parent / "dashboard" / "index.html"

async def wait_for_demo_probe(timeout_seconds: int = 60) -> bool:
    """Wait until Prometheus sees the demo-web HTTP probe recover."""
    deadline = asyncio.get_running_loop().time() + timeout_seconds
    async with httpx.AsyncClient(timeout=4.0) as client:
        while asyncio.get_running_loop().time() < deadline:
            try:
                response = await client.get(f"{config.PROMETHEUS_URL}/api/v1/query",
                                            params={"query": 'probe_success{job="demo-web"}'})
                response.raise_for_status()
                results = response.json().get("data", {}).get("result", [])
                if results and float(results[0]["value"][1]) == 1.0:
                    return True
            except Exception as exc:
                log.warning("Waiting for Prometheus probe: %s", exc)
            await asyncio.sleep(5)
    return False

async def notify_n8n_event(identifier: str, event: str, state: str, summary: str = ""):
    """Best-effort event handoff to n8n for workflow execution/audit history."""
    if not config.N8N_WEBHOOK_KEY or not config.N8N_EVENT_WEBHOOK_URL:
        return
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(config.N8N_EVENT_WEBHOOK_URL,
                headers={"X-UADE-Key": config.N8N_WEBHOOK_KEY},
                json={"identifier": identifier, "event": event, "state": state, "summary": summary[:1200]})
    except Exception as exc:
        log.warning("Could not send %s event for %s to n8n: %s", event, identifier, exc)

def is_assigned_to_ai(item):
    wanted = config.PLANE_ASSIGNEE_EMAIL.lower()
    if not wanted:
        return False
    assignees = item.get("assignees") or []
    for member in assignees:
        if isinstance(member, dict) and str(member.get("email", "")).lower() == wanted:
            return True
    # Fallback if Plane list returns only IDs: assignee email cannot be safely inferred.
    return False

def db_state(identifier):
    with connect() as conn:
        row = conn.execute("SELECT state FROM issue_jobs WHERE issue_key=%s", (identifier,)).fetchone()
        return row[0] if row else None

async def process_assigned_item(item):
    identifier = item.get("identifier") or item.get("id")
    work_item_id = item.get("id") or identifier
    if not identifier or not work_item_id:
        return
    with connect() as conn:
        cur = conn.execute("""
          INSERT INTO issue_jobs(issue_key, work_item_id, state)
          VALUES (%s,%s,'processing')
          ON CONFLICT (issue_key) DO NOTHING
          RETURNING issue_key
        """, (identifier, work_item_id))
        if not cur.fetchone():
            return

    try:
        await update_state(work_item_id, config.IN_PROGRESS_STATE)
        await add_comment(work_item_id,
            "AI DevOps Engineer has picked up this incident because the Plane ticket is assigned to the configured AI account. Investigation is starting.",
            f"investigation-started-{identifier}")
        evidence = collect_evidence(item)
        result = await analyse(item, evidence)
        await add_comment(work_item_id,
            "AI DevOps Engineer investigation (Groq):\n\n" + result +
            "\n\nSTATUS: Investigation complete. Awaiting human approval. No remediation has been executed.",
            f"groq-investigation-{identifier}")
        with connect() as conn:
            conn.execute("""
              UPDATE issue_jobs SET state='awaiting_approval', proposal=%s,
              updated_at=now(), detail=%s WHERE issue_key=%s
            """, (result, evidence[:12000], identifier))
        log.info("Groq investigation posted to Plane work item %s", identifier)
        await notify_n8n_event(identifier, "investigation_completed", "awaiting_approval", "Groq investigation posted to Plane; waiting for human decision.")
    except Exception as exc:
        log.exception("Investigation failed for %s", identifier)
        try:
            await add_comment(work_item_id,
                f"AI DevOps Engineer investigation failed: {str(exc)[:1500]}",
                f"groq-investigation-error-{identifier}")
        except Exception:
            pass
        with connect() as conn:
            conn.execute("UPDATE issue_jobs SET state='failed', updated_at=now(), detail=%s WHERE issue_key=%s",
                         (str(exc)[:4000], identifier))
        await notify_n8n_event(identifier, "investigation_failed", "failed", str(exc))

async def plane_assignment_worker():
    while True:
        try:
            if configured() and config.PLANE_ASSIGNEE_EMAIL:
                items = await list_work_items()
                for item in items:
                    if is_assigned_to_ai(item):
                        await process_assigned_item(item)
        except Exception:
            log.exception("Plane assigned-ticket polling failed")
        await asyncio.sleep(config.POLL_SECONDS)

@app.on_event("startup")
async def startup():
    for attempt in range(30):
        try:
            init_db()
            break
        except Exception:
            if attempt == 29:
                raise
            await asyncio.sleep(2)
    app.state.worker = asyncio.create_task(plane_assignment_worker())

@app.on_event("shutdown")
async def shutdown():
    task = getattr(app.state, "worker", None)
    if task:
        task.cancel()

@app.get("/")
async def dashboard_home():
    return FileResponse(DASHBOARD_FILE)

@app.get("/api/dashboard/overview")
async def dashboard_overview(x_dashboard_key: str = Header(default="")):
    if not config.DASHBOARD_ACCESS_KEY or x_dashboard_key != config.DASHBOARD_ACCESS_KEY:
        raise HTTPException(401, "Dashboard access key is missing or invalid")
    with connect() as conn:
        rows = conn.execute("""
          SELECT issue_key, work_item_id, state, proposal, updated_at, detail,
                 ticket_closed, closure_error
          FROM issue_jobs ORDER BY updated_at DESC LIMIT 100
        """).fetchall()
    jobs = []
    for row in rows:
        jobs.append({
            "identifier": row[0], "work_item_id": row[1], "state": row[2],
            "proposal": row[3] or "", "updated_at": row[4].isoformat() if row[4] else None,
            "detail": row[5] or "", "ticket_closed": bool(row[6]),
            "closure_error": row[7] or ""
        })
    metrics = {"probe_success": None, "host_cpu": None, "host_memory": None}
    queries = {
        "probe_success": 'probe_success{job="demo-web"}',
        "host_cpu": '100 - (avg by(instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)',
        "host_memory": '(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100'
    }
    async with httpx.AsyncClient(timeout=3.0) as client:
        for key, query in queries.items():
            try:
                response = await client.get(f"{config.PROMETHEUS_URL}/api/v1/query", params={"query": query})
                response.raise_for_status()
                result = response.json().get("data", {}).get("result", [])
                if result:
                    metrics[key] = float(result[0]["value"][1])
            except Exception:
                pass
    counts = {"total": len(jobs), "awaiting_approval": 0, "investigating": 0, "completed": 0, "failed": 0}
    for job in jobs:
        state = job["state"]
        if state == "awaiting_approval": counts["awaiting_approval"] += 1
        elif state in ("processing", "queued"): counts["investigating"] += 1
        elif state == "verified" and job["ticket_closed"]: counts["completed"] += 1
        elif state in ("failed", "verification_failed", "verified_close_failed"): counts["failed"] += 1
    return {"jobs": jobs, "counts": counts, "metrics": metrics,
            "services": {"plane": configured(), "groq": bool(config.GROQ_API_KEY), "n8n": bool(config.N8N_APPROVAL_WEBHOOK_URL)}}

@app.post("/api/dashboard/approval")
async def dashboard_approval(request: Request, x_dashboard_key: str = Header(default="")):
    if not config.DASHBOARD_ACCESS_KEY or x_dashboard_key != config.DASHBOARD_ACCESS_KEY:
        raise HTTPException(401, "Dashboard access key is missing or invalid")
    body = await request.json()
    action = body.get("action")
    identifier = str(body.get("identifier", "")).strip()
    if not identifier or action not in ("approve", "reject"):
        raise HTTPException(400, "Provide an incident identifier and approve/reject action")
    if action == "approve":
        container_name = str(body.get("container_name", "demo-web"))
        if container_name not in config.ALLOWED_RESTART_CONTAINERS:
            raise HTTPException(403, "Requested container is not allowlisted")
        body["container_name"] = container_name
    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            response = await client.post(
                config.N8N_APPROVAL_WEBHOOK_URL,
                headers={"X-UADE-Key": config.N8N_WEBHOOK_KEY, "Content-Type": "application/json"},
                json=body
            )
        if response.status_code >= 400:
            raise HTTPException(response.status_code, response.text[:1500])
        try:
            return response.json()
        except Exception:
            return {"status": "submitted", "message": response.text[:1000]}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, f"Could not reach n8n approval workflow: {str(exc)[:500]}")

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "plane_configured": configured(),
        "ai_assignee_email_configured": bool(config.PLANE_ASSIGNEE_EMAIL),
        "groq_configured": bool(config.GROQ_API_KEY),
        "role": "poll-plane-assigned-tickets-then-investigate-with-groq",
    }

@app.get("/jobs")
async def jobs(x_dashboard_key: str = Header(default="")):
    if not config.DASHBOARD_ACCESS_KEY or x_dashboard_key != config.DASHBOARD_ACCESS_KEY:
        raise HTTPException(401, "Dashboard access key is missing or invalid")
    with connect() as conn:
        rows = conn.execute("SELECT issue_key,state,updated_at,detail FROM issue_jobs ORDER BY updated_at DESC LIMIT 100").fetchall()
    return [{"identifier": r[0], "state": r[1], "updated_at": r[2].isoformat(), "detail": r[3]} for r in rows]

@app.post("/approvals/{identifier}/approve")
async def approve(identifier: str, request: Request, x_approval_key: str = Header(default="")):
    if not config.APPROVAL_API_KEY or x_approval_key != config.APPROVAL_API_KEY:
        raise HTTPException(401, "Invalid or missing approval key")
    body = await request.json()
    if body.get("action") != "restart_container":
        raise HTTPException(400, "Only the allowlisted restart_container action is implemented")
    container_name = body.get("container_name", "")
    if container_name not in config.ALLOWED_RESTART_CONTAINERS:
        raise HTTPException(403, f"Container is not allowlisted. Allowed: {sorted(config.ALLOWED_RESTART_CONTAINERS)}")
    with connect() as conn:
        row = conn.execute("SELECT work_item_id,state FROM issue_jobs WHERE issue_key=%s", (identifier,)).fetchone()
    if not row or row[1] != "awaiting_approval":
        raise HTTPException(404, "No investigated work item awaiting approval")
    try:
        import docker
        client = docker.from_env()
        container = client.containers.get(container_name)
        container.restart(timeout=10)
        container.reload()
        docker_running = container.status == "running"
        probe_verified = await wait_for_demo_probe(60) if docker_running and container_name == "demo-web" else docker_running
        verified = docker_running and probe_verified

        recovery_message = (
            f"Human-approved remediation executed for {container_name}. "
            f"Docker running: {docker_running}. Prometheus HTTP probe verified: {probe_verified}. "
            f"Overall recovery verified: {verified}."
        )
        await add_comment(row[0], recovery_message, f"remediation-{identifier}")

        final_state = "verification_failed"
        ticket_closed = False
        closure_error = ""
        final_message = recovery_message

        if verified:
            if config.AUTO_CLOSE_VERIFIED:
                try:
                    # Only close after Docker reports running AND Prometheus confirms HTTP probe success.
                    await update_state(row[0], config.PLANE_DONE_STATE)
                    ticket_closed = True
                    final_state = "verified"
                    final_message += f" Plane ticket {identifier} moved to '{config.PLANE_DONE_STATE}' after successful recovery verification."
                    try:
                        await add_comment(
                            row[0],
                            f"RESOLVED: Prometheus confirms the application is healthy after the approved remediation. "
                            f"This Plane ticket was automatically moved to '{config.PLANE_DONE_STATE}'. "
                            f"Incident workflow completed successfully.",
                            f"ticket-closed-{identifier}"
                        )
                    except Exception as comment_exc:
                        # The state transition already succeeded; record the comment issue without undoing closure.
                        log.warning("Plane ticket %s was closed but resolution comment failed: %s", identifier, comment_exc)
                except Exception as close_exc:
                    closure_error = str(close_exc)[:1800]
                    final_state = "verified_close_failed"
                    final_message += (
                        " Application recovery is verified, BUT the Plane ticket could not be moved to the "
                        f"completed state '{config.PLANE_DONE_STATE}': {closure_error}. "
                        "The ticket remains open and requires operator attention."
                    )
                    try:
                        await add_comment(row[0], final_message, f"ticket-close-error-{identifier}")
                    except Exception:
                        log.exception("Could not post Plane ticket-close failure comment for %s", identifier)
            else:
                final_state = "verified"
                final_message += " AUTO_CLOSE_VERIFIED is false; Plane ticket intentionally remains open."
        else:
            final_message += " Plane ticket remains open because recovery was not verified."

        with connect() as conn:
            conn.execute("""
                UPDATE issue_jobs
                SET state=%s, ticket_closed=%s, closure_error=%s, updated_at=now(), detail=%s
                WHERE issue_key=%s
            """, (final_state, ticket_closed, closure_error or None, final_message, identifier))

        event_name = "ticket_closed" if ticket_closed else final_state
        await notify_n8n_event(identifier, event_name, final_state, final_message)
        return {
            "identifier": identifier,
            "container": container_name,
            "docker_running": docker_running,
            "prometheus_probe_verified": probe_verified,
            "verified": verified,
            "plane_ticket_closed": ticket_closed,
            "plane_target_state": config.PLANE_DONE_STATE if ticket_closed else None,
            "closure_error": closure_error or None,
            "final_state": final_state,
            "message": final_message
        }
    except Exception as exc:
        log.exception("Approved remediation failed for %s", identifier)
        raise HTTPException(500, str(exc))

@app.post("/approvals/{identifier}/reject")
async def reject(identifier: str, request: Request, x_approval_key: str = Header(default="")):
    if not config.APPROVAL_API_KEY or x_approval_key != config.APPROVAL_API_KEY:
        raise HTTPException(401, "Invalid or missing approval key")
    with connect() as conn:
        row = conn.execute("SELECT work_item_id,state FROM issue_jobs WHERE issue_key=%s", (identifier,)).fetchone()
    if not row or row[1] != "awaiting_approval":
        raise HTTPException(404, "No investigated work item awaiting approval")
    await add_comment(row[0], "Human reviewer rejected the proposed remediation. No infrastructure change was made.",
                      f"remediation-rejected-{identifier}")
    with connect() as conn:
        conn.execute("UPDATE issue_jobs SET state='rejected',updated_at=now() WHERE issue_key=%s", (identifier,))
    await notify_n8n_event(identifier, "remediation_rejected", "rejected", "Human reviewer rejected the proposed remediation.")
    return {"identifier": identifier, "rejected": True}
