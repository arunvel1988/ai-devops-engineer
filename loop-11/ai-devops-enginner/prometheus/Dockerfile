FROM prom/prometheus:v3.1.0
USER root
COPY --chown=65534:65534 prometheus.yml /etc/prometheus/prometheus.yml
COPY --chown=65534:65534 alerts.yml /etc/prometheus/alerts.yml
COPY --chown=65534:65534 cpu-alerts.yml /etc/prometheus/cpu-alerts.yml
COPY --chown=65534:65534 memory-alerts.yml /etc/prometheus/memory-alerts.yml
COPY --chown=65534:65534 kubernetes-alerts.yml /etc/prometheus/kubernetes-alerts.yml
RUN chmod 0444 /etc/prometheus/prometheus.yml /etc/prometheus/alerts.yml /etc/prometheus/cpu-alerts.yml /etc/prometheus/memory-alerts.yml /etc/prometheus/kubernetes-alerts.yml
USER 65534:65534
