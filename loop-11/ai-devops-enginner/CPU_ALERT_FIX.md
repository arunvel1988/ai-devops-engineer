# Separate container CPU alert

- Preserved the existing DemoWebDown, HostHighCPU, and HostHighMemory rules in prometheus/alerts.yml.
- Moved ContainerHighCPU into prometheus/cpu-alerts.yml.
- Added cpu-alerts.yml to Prometheus rule_files and to the Prometheus image.
- Simplified the expression to CPU cores > 0.24 for 1 minute.
- Set the bundled CPU demo quota to 0.30 cores.

Rebuild only Prometheus after extracting: `docker compose build prometheus && docker compose up -d prometheus`. Then run `./demo-high-cpu-start.sh`. No `down -v` and no volume deletion are required.
