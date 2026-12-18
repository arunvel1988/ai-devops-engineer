# PostgreSQL credential reconciliation

The official PostgreSQL image applies `POSTGRES_PASSWORD` only when it first
initializes an empty data directory. Updating `.env` later does not change the
password stored inside an existing PostgreSQL volume. This caused the agent to
fail startup with `password authentication failed for user "uade"`.

The canonical launcher (`./start.sh`) now:

1. Starts PostgreSQL and waits for its health check.
2. Uses the initialized PostgreSQL superuser over the container's local socket
   to set that role's password to the current `POSTGRES_PASSWORD` from `.env`.
3. Verifies TCP password authentication against `127.0.0.1`.
4. Starts the AI agent, worker and remaining services only after verification.

No database volume is deleted or recreated. Existing database contents remain
in place. Always use `./start.sh` (or `./restart.sh`) rather than directly
starting `agent` or `worker` with `docker compose up`, because direct Compose
commands bypass this credential-reconciliation step.
