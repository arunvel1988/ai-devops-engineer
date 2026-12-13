"""Dedicated durable ticket worker. Run as a separate Compose service."""
import asyncio, logging
from .db import init_db, connect
from .main import investigate
from . import config

logging.basicConfig(level=logging.INFO)
log=logging.getLogger('uade-worker')

async def run():
    for attempt in range(30):
        try: init_db(); break
        except Exception:
            if attempt == 29: raise
            await asyncio.sleep(2)
    log.info('UADE worker started; polling every %s seconds', config.POLL_SECONDS)
    while True:
        identifier=None
        try:
            with connect() as c:
                # Recover work abandoned by a crashed worker. A job is never claimed by two workers.
                c.execute("""UPDATE incidents SET status=CASE WHEN attempt_count < 3 THEN 'queued' ELSE 'failed' END,
                    processing_started_at=NULL,error=COALESCE(error,'Worker lease expired; recovered automatically.'),
                    next_attempt_at=CASE WHEN attempt_count < 3 THEN now() ELSE NULL END,updated_at=now()
                    WHERE status='investigating' AND processing_started_at < now() - interval '15 minutes'""")
                row=c.execute("""SELECT identifier FROM incidents
                    WHERE status='queued' AND (next_attempt_at IS NULL OR next_attempt_at <= now())
                    ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1""").fetchone()
                if row:
                    identifier=row[0]
                    c.execute("UPDATE incidents SET status='investigating',processing_started_at=now(),last_attempt_at=now(),attempt_count=attempt_count+1,updated_at=now() WHERE identifier=%s",(identifier,))
            if identifier:
                log.info('Processing %s',identifier)
                await investigate(identifier)
            else:
                await asyncio.sleep(max(1,config.POLL_SECONDS))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception('Worker loop error while processing %s',identifier)
            await asyncio.sleep(3)

if __name__ == '__main__':
    asyncio.run(run())
