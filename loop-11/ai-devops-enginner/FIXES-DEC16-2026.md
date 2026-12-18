# UADE incident investigation fix — 16 Dec 2026

## Root cause found in v4
The v4 incident analyser tried the configured 8B model first and waited up to 75 seconds before trying 1.7B. It also capped the response at 180 tokens while asking for a long 16-field JSON document. The small model could therefore return truncated or malformed JSON. The dashboard also read `services.ollama`, while the API returned `services.ai_provider`, so it displayed a false NOT CONNECTED status.

## Changes in this build
1. Ollama incident analysis tries `qwen3:1.7b` first. The configured larger model is only a short 25-second fallback.
2. The incident prompt is shorter and requests concise values and arrays.
3. The incident output budget is at least 320 tokens, enough for the compact schema.
4. JSON parsing accepts a valid object wrapped in fences or short preamble text; invalid/incomplete JSON is handled by the evidence-based fallback report.
5. The fallback report never proposes infrastructure changes. Remediation still requires human approval and existing allowlist checks.
6. The dashboard/API service key now agrees (`services.ollama`).
7. Existing PostgreSQL and n8n named volumes are preserved. No volume deletion is performed.

## Apply
Extract this ZIP over the existing project directory, keeping your existing `.env` file. Then run:

```bash
chmod +x *.sh
./setup.sh
./check.sh
./start.sh
```

The startup script preserves PostgreSQL data and the n8n encryption key. It also backs up n8n's SQLite database before workflow import.

After startup, run:

```bash
./demo-stop-web.sh
docker compose logs --tail=150 worker
```

Expected: the incident should reach `analysis_ready` or `awaiting_approval` (if a safe action is proposed). If the model still fails, the evidence-based fallback should be saved and the worker should not crash or propose a remediation.

## Validation performed for this archive
- Python modules compiled.
- Shell scripts passed `bash -n`.
- n8n workflow JSON files parsed.
- Docker Compose YAML parsed.
- Mock test verified 1.7B-first selection and JSON extraction from a response containing a thinking preamble and Markdown fences.

A live Docker/Ollama/n8n end-to-end test was not possible in this build environment. Runtime behaviour must still be confirmed on your VM.
