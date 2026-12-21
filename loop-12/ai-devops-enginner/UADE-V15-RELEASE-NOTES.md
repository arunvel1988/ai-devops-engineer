# UADE v15 – GitHub Intelligence: In-Page Logs & Focused AI Evidence

## What's new

- GitHub workflow logs can be opened inside the UADE CI/CD Intelligence page.
- Workflow workspace has Overview, Jobs, Logs and AI Analysis tabs.
- Logs can be browsed by file, searched, and filtered to likely error lines.
- Logs are fetched on demand and cached in the existing `ci_investigations.evidence` JSONB record after an investigation.
- A deterministic Python failure summarizer extracts failed jobs/steps and surrounding error context.
- The AI diagnosis prompt receives the structured failure summary and bounded excerpts, not the complete raw log archive.
- Raw (secret-redacted) log excerpts remain accessible in the UI for human review.
- GitHub token, bearer credential, password/secret assignment and AWS access-key patterns are redacted before logs are stored or displayed.
- Existing Docker and Kubernetes workflows, model defaults and approval gates are retained from v14.

## GitHub investigation data flow

1. Fetch workflow run and job metadata from GitHub.
2. Download the per-job log archive.
3. Redact common credential patterns.
4. Store raw redacted log content separately from the compact AI evidence.
5. Parse failed jobs/steps and extract surrounding lines around likely errors.
6. Send only the compact failure-focused summary and excerpts to the configured AI model.
7. Display complete available redacted logs in the Logs tab and diagnosis in AI Analysis.

## Install / update

Extract the ZIP, then follow the existing setup/start instructions. Keep your existing `.env` and Docker volumes. Rebuild the application containers using the project's normal `./start.sh` workflow if required by your installation. Do not run `docker compose down -v`.

## Notes and limitations

- GitHub log archives are still downloaded from GitHub, but they are not wholesale included in the LLM prompt.
- The parser uses deterministic error-pattern and context-window extraction. It is a heuristic; unusual failures may require opening raw logs or adding parser patterns.
- Credential redaction is pattern-based and cannot guarantee detection of every possible secret format. Review logs before sharing them externally.
- Background investigations still use FastAPI BackgroundTasks as in v14; this is not a durable queue across agent-container restarts.
- Static validation is not a substitute for running this package against the user's GitHub repository, Ollama models, Docker Compose stack and Kind cluster.
