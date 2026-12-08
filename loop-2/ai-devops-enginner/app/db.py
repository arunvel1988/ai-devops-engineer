import psycopg
from .config import DATABASE_URL

def connect():
    return psycopg.connect(DATABASE_URL)

def init_db():
    with connect() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS incidents (
          id BIGSERIAL PRIMARY KEY,
          identifier TEXT UNIQUE,
          fingerprint TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'queued',
          severity TEXT NOT NULL DEFAULT 'warning',
          alert_name TEXT NOT NULL DEFAULT 'UnknownAlert',
          service TEXT NOT NULL DEFAULT 'unknown',
          summary TEXT NOT NULL DEFAULT '',
          description TEXT NOT NULL DEFAULT '',
          labels JSONB NOT NULL DEFAULT '{}'::jsonb,
          annotations JSONB NOT NULL DEFAULT '{}'::jsonb,
          evidence TEXT NOT NULL DEFAULT '',
          proposal TEXT NOT NULL DEFAULT '',
          remediation TEXT NOT NULL DEFAULT '',
          resolution TEXT NOT NULL DEFAULT '',
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          resolved_at TIMESTAMPTZ,
          approved_by TEXT,
          error TEXT
        )""")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS incidents_one_active_fingerprint ON incidents(fingerprint) WHERE status <> 'resolved'")
        conn.execute("""
        CREATE TABLE IF NOT EXISTS incident_events (
          id BIGSERIAL PRIMARY KEY,
          incident_identifier TEXT NOT NULL,
          event TEXT NOT NULL,
          detail TEXT NOT NULL DEFAULT '',
          created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")

def add_event(conn, identifier, event, detail=''):
    conn.execute("INSERT INTO incident_events(incident_identifier,event,detail) VALUES (%s,%s,%s)", (identifier,event,detail[:4000]))
