import asyncio, html, json, logging
from fastapi import FastAPI, Request, HTTPException, Header
from . import config
from .db import init_db, connect
from .plane_client import configured, list_work_items, add_comment, update_state
from .investigation import collect_evidence
from .llm import analyse

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ai-devops-agent")
app = FastAPI(title="Universal AI DevOps Engineer - Plane Assigned Ticket Worker")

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
async def jobs():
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
        verified = container.status == "running"
        message = f"Human-approved restart of {container_name} completed. Docker running status: {verified}. Prometheus Blackbox probe will independently verify HTTP availability."
        await add_comment(row[0], message, f"remediation-{identifier}")
        with connect() as conn:
            conn.execute("UPDATE issue_jobs SET state=%s,updated_at=now(),detail=%s WHERE issue_key=%s",
                         ("remediation_executed" if verified else "verification_failed", message, identifier))
        return {"identifier": identifier, "container": container_name, "docker_running": verified,
                "note": "Wait for Prometheus DemoWebDown to resolve before closing the ticket."}
    except Exception as exc:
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
    return {"identifier": identifier, "rejected": True}
