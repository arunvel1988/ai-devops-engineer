# Optional n8n

n8n is included as an optional Compose profile only. It is not in the core incident path.

Start it with:

```bash
docker compose --profile optional up -d n8n
```

The core flow is Prometheus -> Alertmanager -> Plane Relay -> Plane ticket assigned to AI DevOps Engineer -> Plane polling worker -> Groq investigation.
