import asyncio, hashlib, json, logging
from fastapi import FastAPI, Request, HTTPException
from . import config
from .db import init_db, connect
from .plane_client import configured, create_work_item

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("plane-relay")
app = FastAPI(title="Alertmanager to Plane Ticket Relay")

def fingerprint_for(alert):
    return alert.get("fingerprint") or hashlib.sha256(
        json.dumps(alert, sort_keys=True).encode()
    ).hexdigest()

async def handle_alert(alert):
    fingerprint = fingerprint_for(alert)
    if alert.get("status") != "firing":
        # Allow a later recurrence of the same alert fingerprint to create a fresh ticket.
        with connect() as conn:
            conn.execute("DELETE FROM seen_alerts WHERE fingerprint=%s", (fingerprint,))
        return {"resolved": True, "fingerprint": fingerprint, "ticket_created": False}
    if not configured():
        raise RuntimeError("Plane is not configured")
    with connect() as conn:
        inserted = conn.execute(
            """INSERT INTO seen_alerts(fingerprint) VALUES (%s)
               ON CONFLICT DO NOTHING RETURNING fingerprint""",
            (fingerprint,)
        ).fetchone()
        if not inserted:
            conn.execute("UPDATE seen_alerts SET last_seen=now() WHERE fingerprint=%s", (fingerprint,))
            row = conn.execute("SELECT plane_identifier FROM seen_alerts WHERE fingerprint=%s",
                               (fingerprint,)).fetchone()
            return {"duplicate": True, "plane_identifier": row[0] if row else None,
                    "fingerprint": fingerprint}

    alert["fingerprint"] = fingerprint
    try:
        item = await create_work_item(alert)
        identifier = item.get("identifier") or item.get("id")
        item_id = item.get("id") or identifier
        with connect() as conn:
            conn.execute(
                """UPDATE seen_alerts
                   SET plane_work_item_id=%s, plane_identifier=%s, last_seen=now()
                   WHERE fingerprint=%s""",
                (item_id, identifier, fingerprint)
            )
        log.info("Created Plane ticket %s and assigned to %s", identifier, config.PLANE_ASSIGNEE_EMAIL)
        return {
            "ticket_created": True,
            "platform": "Plane",
            "identifier": identifier,
            "work_item_id": item_id,
            "assigned_to": config.PLANE_ASSIGNEE_EMAIL or "Plane project default assignee",
        }
    except Exception:
        with connect() as conn:
            conn.execute("DELETE FROM seen_alerts WHERE fingerprint=%s", (fingerprint,))
        raise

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

@app.get("/health")
async def health():
    return {"status": "ok", "plane_configured": configured(), "role": "alertmanager-to-plane-ticket-relay"}

@app.post("/alertmanager")
async def alertmanager(request: Request):
    payload = await request.json()
    results = []
    for alert in payload.get("alerts", []):
        try:
            results.append(await handle_alert(alert))
        except Exception as exc:
            log.exception("Alert to Plane ticket creation failed")
            results.append({"error": str(exc)})
    return {"received": len(payload.get("alerts", [])), "results": results}
