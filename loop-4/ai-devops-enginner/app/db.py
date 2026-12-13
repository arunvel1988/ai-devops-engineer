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
          error TEXT,
          ticket_type TEXT NOT NULL DEFAULT 'incident',
          title TEXT NOT NULL DEFAULT '',
          project TEXT NOT NULL DEFAULT 'Operations',
          assignee TEXT NOT NULL DEFAULT 'Unassigned',
          ticket_status TEXT NOT NULL DEFAULT 'todo',
          priority TEXT NOT NULL DEFAULT 'medium',
          created_by TEXT NOT NULL DEFAULT 'Alertmanager',
          due_date DATE,
          tags TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
          source TEXT NOT NULL DEFAULT 'alert',
          processing_started_at TIMESTAMPTZ,
          attempt_count INTEGER NOT NULL DEFAULT 0,
          last_attempt_at TIMESTAMPTZ,
          next_attempt_at TIMESTAMPTZ,
          knowledge_saved_at TIMESTAMPTZ
        )""")
        for statement in [
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS ticket_type TEXT NOT NULL DEFAULT 'incident'",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS title TEXT NOT NULL DEFAULT ''",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS project TEXT NOT NULL DEFAULT 'Operations'",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS assignee TEXT NOT NULL DEFAULT 'Unassigned'",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS ticket_status TEXT NOT NULL DEFAULT 'todo'",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS priority TEXT NOT NULL DEFAULT 'medium'",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS created_by TEXT NOT NULL DEFAULT 'Alertmanager'",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS due_date DATE",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS tags TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[]",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS source TEXT NOT NULL DEFAULT 'alert'",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS processing_started_at TIMESTAMPTZ",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS attempt_count INTEGER NOT NULL DEFAULT 0",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS last_attempt_at TIMESTAMPTZ",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS next_attempt_at TIMESTAMPTZ",
          "ALTER TABLE incidents ADD COLUMN IF NOT EXISTS knowledge_saved_at TIMESTAMPTZ",
        ]: conn.execute(statement)
        conn.execute("UPDATE incidents SET title=summary WHERE title=''")
        conn.execute("UPDATE incidents SET processing_started_at=updated_at WHERE status='investigating' AND processing_started_at IS NULL")
        conn.execute("UPDATE incidents SET ticket_status='done' WHERE status='resolved' AND ticket_status<>'done'")
        conn.execute("UPDATE incidents SET ticket_type='incident',source='alert' WHERE fingerprint NOT LIKE 'manual:%'")
        conn.execute("""
        CREATE TABLE IF NOT EXISTS ticket_comments (
          id BIGSERIAL PRIMARY KEY,
          ticket_identifier TEXT NOT NULL,
          author TEXT NOT NULL DEFAULT 'Operator',
          body TEXT NOT NULL,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS incidents_one_active_fingerprint ON incidents(fingerprint) WHERE status <> 'resolved'")

        conn.execute("""
        CREATE TABLE IF NOT EXISTS ticket_artifacts (
          id BIGSERIAL PRIMARY KEY,
          ticket_identifier TEXT NOT NULL,
          artifact_type TEXT NOT NULL,
          title TEXT NOT NULL,
          content TEXT NOT NULL,
          created_by TEXT NOT NULL DEFAULT 'Groq AI',
          created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")

        conn.execute("""
        CREATE TABLE IF NOT EXISTS action_proposals (
          id BIGSERIAL PRIMARY KEY,
          ticket_identifier TEXT NOT NULL REFERENCES incidents(identifier) ON DELETE CASCADE,
          action_type TEXT NOT NULL,
          target TEXT NOT NULL DEFAULT '',
          parameters JSONB NOT NULL DEFAULT '{}'::jsonb,
          rationale TEXT NOT NULL DEFAULT '',
          risk TEXT NOT NULL DEFAULT 'MEDIUM',
          rollback TEXT NOT NULL DEFAULT '',
          status TEXT NOT NULL DEFAULT 'pending',
          requested_by TEXT NOT NULL DEFAULT 'AI DevOps Engineer',
          approved_by TEXT,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          expires_at TIMESTAMPTZ NOT NULL DEFAULT now() + interval '30 minutes',
          executed_at TIMESTAMPTZ,
          result TEXT NOT NULL DEFAULT ''
        )""")
        conn.execute("""
        CREATE TABLE IF NOT EXISTS incident_knowledge (
          id BIGSERIAL PRIMARY KEY,
          incident_identifier TEXT UNIQUE NOT NULL,
          title TEXT NOT NULL,
          service TEXT NOT NULL DEFAULT '',
          alert_name TEXT NOT NULL DEFAULT '',
          root_cause TEXT NOT NULL DEFAULT '',
          resolution TEXT NOT NULL DEFAULT '',
          evidence TEXT NOT NULL DEFAULT '',
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(title,'') || ' ' || coalesce(service,'') || ' ' || coalesce(alert_name,'') || ' ' || coalesce(root_cause,'') || ' ' || coalesce(resolution,''))) STORED
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS incident_knowledge_search_idx ON incident_knowledge USING GIN(search_vector)")
        conn.execute("CREATE INDEX IF NOT EXISTS incidents_worker_queue_idx ON incidents(status,next_attempt_at,created_at)")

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
