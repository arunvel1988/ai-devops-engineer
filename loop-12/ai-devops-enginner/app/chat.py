"""Ops chat: answers questions from the incident database (RAG) plus live container data, via the configured LLM.
Read-only. Falls back to a deterministic answer built from the retrieved records if the LLM is unavailable."""
import asyncio, json, re
from datetime import datetime, timedelta, timezone
from . import config
from .db import connect
from .model_client import chat as llm_chat

STOP = set('the a an and or of to in on for with what which who when where why how is are was were be been did do does tell me show give list about any all there that this those these from my our us have has had can you please also major alert alerts incident incidents ticket tickets happened happen last past'.split())

def _window(msg, tz_min):
    """Parse relative time words into a UTC window using the browser's UTC offset (minutes ahead of UTC)."""
    m = msg.lower(); now = datetime.now(timezone.utc); local = now + timedelta(minutes=tz_min)
    sod = local.replace(hour=0, minute=0, second=0, microsecond=0)
    def utc(dt): return dt - timedelta(minutes=tz_min)
    if 'yesterday' in m: return 'yesterday', utc(sod - timedelta(days=1)), utc(sod)
    if 'today' in m or 'this morning' in m: return 'today', utc(sod), now
    if 'last week' in m or 'past week' in m or 'this week' in m: return 'the last 7 days', now - timedelta(days=7), now
    if 'last month' in m or 'past month' in m: return 'the last 30 days', now - timedelta(days=30), now
    g = re.search(r'(?:last|past)\s+(\d+)\s*(hour|hr|day|minute|min)', m)
    if g:
        n = int(g.group(1)); unit = g.group(2)
        delta = timedelta(hours=n) if unit in ('hour', 'hr') else timedelta(days=n) if unit == 'day' else timedelta(minutes=n)
        return f'the last {n} {unit}(s)', now - delta, now
    if 'last hour' in m: return 'the last hour', now - timedelta(hours=1), now
    return None, None, None

COLS = "identifier,created_at,alert_name,service,severity,status,ticket_status,title,summary,resolution,proposal"

def _row(r):
    cause = ''
    try:
        p = json.loads(r[10] or '{}'); cause = str(p.get('likely_cause') or p.get('summary') or '')[:160]
    except Exception: pass
    return {'identifier': r[0], 'created_at': r[1], 'alert_name': r[2], 'service': r[3], 'severity': r[4], 'status': r[5],
            'ticket_status': r[6], 'title': (r[7] or r[8] or '')[:110], 'resolution': (r[9] or '')[:120], 'cause': cause}

def retrieve(msg, tz_min):
    label, start, end = _window(msg, tz_min)
    words = [w for w in re.findall(r'[a-zA-Z0-9_\-]{4,}', msg.lower()) if w not in STOP]
    ids = re.findall(r'inc-\d+', msg.lower())
    rows, kb, stats = [], [], []
    with connect() as c:
        if ids:
            rows = c.execute(f"SELECT {COLS} FROM incidents WHERE lower(identifier)=ANY(%s) LIMIT 5", ([i for i in ids],)).fetchall()
        elif label:
            rows = c.execute(f"SELECT {COLS} FROM incidents WHERE created_at>=%s AND created_at<%s ORDER BY (severity='critical') DESC, created_at DESC LIMIT 15", (start, end)).fetchall()
            stats = c.execute("SELECT alert_name, severity, count(*) FROM incidents WHERE created_at>=%s AND created_at<%s GROUP BY 1,2 ORDER BY 3 DESC LIMIT 10", (start, end)).fetchall()
        elif words:
            pats = [f'%{w}%' for w in words[:6]]
            rows = c.execute(f"SELECT {COLS} FROM incidents WHERE alert_name ILIKE ANY(%s) OR service ILIKE ANY(%s) OR title ILIKE ANY(%s) OR summary ILIKE ANY(%s) ORDER BY created_at DESC LIMIT 10", (pats, pats, pats, pats)).fetchall()
        if not rows and not label:
            rows = c.execute(f"SELECT {COLS} FROM incidents ORDER BY created_at DESC LIMIT 8").fetchall()
        q = ' '.join(words[:8])
        if q:
            try:
                kb = c.execute("SELECT incident_identifier,title,root_cause,resolution FROM incident_knowledge WHERE search_vector @@ plainto_tsquery('english',%s) ORDER BY ts_rank(search_vector,plainto_tsquery('english',%s)) DESC LIMIT 4", (q, q)).fetchall()
            except Exception: kb = []
    return label, start, end, [_row(r) for r in rows], stats, kb

async def live_context(msg):
    """Live data only when the question is about the present state."""
    if not re.search(r'\b(now|current|currently|live|process|processes|cpu|memory|ram|usage|running|container|docker|health|status)\b', msg.lower()):
        return ''
    import docker
    from .diagnostics import diagnose_container, summarize
    from .tools import execute_tool
    parts = []
    try:
        host = await execute_tool('host_health_snapshot', {})
        parts.append('HOST NOW: ' + json.dumps({k: (round(v, 1) if isinstance(v, float) else v) for k, v in host.items()}))
    except Exception: pass
    try:
        conts = await asyncio.to_thread(lambda: docker.from_env().containers.list(all=True))
        parts.append('CONTAINERS: ' + ', '.join(f'{c.name}={c.status}' for c in conts[:25]))
        named = [c.name for c in conts if c.status == 'running' and (c.name.lower() in msg.lower() or c.name.replace('uade-direct-', '') in msg.lower())]
        if not named and re.search(r'cpu|memory|process|ram|usage', msg.lower()):
            named = [c.name for c in conts if c.status == 'running' and 'demo' in c.name][:2]
        for n in named[:2]:
            parts.append(summarize(await asyncio.to_thread(diagnose_container, n)))
    except Exception as exc:
        parts.append(f'(Docker live data unavailable: {str(exc)[:100]})')
    return '\n'.join(parts)[:1800]

def _fmt(r):
    ts = r['created_at'].strftime('%Y-%m-%d %H:%M UTC') if hasattr(r['created_at'], 'strftime') else str(r['created_at'])
    s = f"- {r['identifier']} | {ts} | {r['alert_name']} on {r['service']} | {r['severity']} | status={r['status']}/{r['ticket_status']} | {r['title']}"
    if r['cause']: s += f" | cause: {r['cause']}"
    if r['resolution']: s += f" | resolution: {r['resolution']}"
    return s

def _fallback(label, rows, stats, live):
    if not rows and not live: return "I couldn't find any matching incidents" + (f" for {label}." if label else ".")
    out = []
    if label: out.append(f"Here is what I found for {label} ({len(rows)} incident(s) shown). The AI model did not respond, so this is a plain summary of the records:")
    else: out.append("The AI model did not respond, so here are the most relevant records:")
    out += [_fmt(r) for r in rows[:10]]
    if live: out.append('\nLive data:\n' + live)
    return '\n'.join(out)

async def ask(message, history, tz_min=0):
    message = message.strip()[:800]
    label, start, end, rows, stats, kb = await asyncio.to_thread(retrieve, message, tz_min)
    live = await live_context(message)
    ctx = []
    if label: ctx.append(f"TIME WINDOW: {label} ({start:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M} UTC). Incidents in window: {len(rows)} shown.")
    if stats: ctx.append('COUNTS: ' + '; '.join(f'{a}/{s} x{n}' for a, s, n in stats))
    ctx.append('INCIDENTS:\n' + ('\n'.join(_fmt(r) for r in rows) if rows else '(none found)'))
    if kb: ctx.append('PAST VERIFIED KNOWLEDGE:\n' + '\n'.join(f'- {k[0]} {k[1]} | cause={k[2]} | fix={k[3]}' for k in kb))
    if live: ctx.append(live)
    context = '\n'.join(ctx)[:3600]
    system = ("You are UADE, an SRE assistant. Answer ONLY from the CONTEXT. Be concise: short sentences, bullets for lists, "
              "mention incident IDs and times. If the context has no answer, say so. Never invent incidents, numbers or processes. "
              "You are read-only and cannot change infrastructure.")
    msgs = [{'role': 'system', 'content': system}]
    for h in (history or [])[-4:]:
        if h.get('role') in ('user', 'assistant') and h.get('content'):
            msgs.append({'role': h['role'], 'content': str(h['content'])[:500]})
    msgs.append({'role': 'user', 'content': f"/no_think\nCONTEXT:\n{context}\n\nQUESTION: {message}"})
    models = [(getattr(config, 'LLM_CHAT_MODEL', '') or config.LLM_MODEL, config.LLM_CHAT_TIMEOUT)]
    if config.LLM_PROVIDER_NAME.strip().lower() == 'ollama' and config.LLM_SMALL_MODEL not in (models[0][0],):
        models.append((config.LLM_SMALL_MODEL, 60))
    answer, used, degraded = None, None, False
    for model, timeout in models:
        try:
            res = await llm_chat(msgs, temperature=0.2, max_tokens=500, timeout=timeout, model_override=model)
            text = (res.get('content') or '').strip()
            text = re.sub(r'<think>.*?</think>', '', text, flags=re.S).strip()
            if text: answer, used = text, model; break
        except Exception:
            continue
    if not answer:
        answer, used, degraded = _fallback(label, rows, stats, live), 'none (fallback)', True
    sources = [{'identifier': r['identifier'], 'title': r['title'], 'alert_name': r['alert_name'], 'severity': r['severity'],
                'status': r['status'], 'created_at': r['created_at'].isoformat() if hasattr(r['created_at'], 'isoformat') else str(r['created_at'])} for r in rows[:6]]
    return {'answer': answer, 'sources': sources, 'window': label, 'model': used, 'degraded': degraded, 'live': bool(live)}
