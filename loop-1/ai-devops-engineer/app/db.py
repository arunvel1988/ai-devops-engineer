import psycopg
from .config import DATABASE_URL

def connect():
    return psycopg.connect(DATABASE_URL)

def init_db():
    with connect() as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS seen_alerts (
          fingerprint TEXT PRIMARY KEY,
          plane_work_item_id TEXT,
          plane_identifier TEXT,
          first_seen TIMESTAMPTZ DEFAULT now(),
          last_seen TIMESTAMPTZ DEFAULT now()
        )""")
        conn.execute("ALTER TABLE seen_alerts ADD COLUMN IF NOT EXISTS plane_work_item_id TEXT")
        conn.execute("ALTER TABLE seen_alerts ADD COLUMN IF NOT EXISTS plane_identifier TEXT")
        conn.execute("""
        CREATE TABLE IF NOT EXISTS issue_jobs (
          issue_key TEXT PRIMARY KEY,
          work_item_id TEXT NOT NULL,
          state TEXT NOT NULL DEFAULT 'queued',
          alert_payload JSONB,
          proposal TEXT,
          updated_at TIMESTAMPTZ DEFAULT now(),
          detail TEXT
        )""")
        conn.execute("ALTER TABLE issue_jobs ADD COLUMN IF NOT EXISTS work_item_id TEXT")
        conn.execute("ALTER TABLE issue_jobs ADD COLUMN IF NOT EXISTS alert_payload JSONB")
        conn.execute("ALTER TABLE issue_jobs ADD COLUMN IF NOT EXISTS proposal TEXT")
        conn.execute("ALTER TABLE issue_jobs ADD COLUMN IF NOT EXISTS ticket_closed BOOLEAN NOT NULL DEFAULT FALSE")
        conn.execute("ALTER TABLE issue_jobs ADD COLUMN IF NOT EXISTS closure_error TEXT")
