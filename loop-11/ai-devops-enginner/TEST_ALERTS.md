# Testing every alert

Rebuild Prometheus + agent after applying this ZIP:
`docker compose build prometheus agent && docker compose up -d prometheus agent worker`
Add `uade-direct-mem-demo` to `ALLOWED_STOP_CONTAINERS` in your existing `.env`
(comma-separated, after `uade-direct-cpu-demo`).

## 1. ContainerHighCPU  (safe)
`./demo-high-cpu-start.sh` -> wait ~2 min -> http://VM:9090/alerts -> approve in dashboard -> `./demo-high-cpu-stop.sh`

## 2. ContainerHighMemory  (safe, new)
`./demo-high-memory-start.sh` -> wait ~2 min -> alert + incident ticket -> `./demo-high-memory-stop.sh`

## 3. HostHighCPU  (>80% for 2m, uses a 5m average, so ~6-7 min)
Burn every core for 7 minutes, then it stops by itself:
`for i in $(seq $(nproc)); do timeout 420 sh -c 'while :; do :; done' & done`

## 4. HostHighMemory  (>90% for 2m)  - careful, can trigger the OOM killer
Safer: temporarily change `> 90` to `> 40` in prometheus/alerts.yml, rebuild Prometheus, watch it fire, then restore it.

Validate rule syntax any time:
`docker run --rm --entrypoint promtool -v $PWD/prometheus:/p prom/prometheus:v3.1.0 check rules /p/alerts.yml /p/cpu-alerts.yml /p/memory-alerts.yml`
