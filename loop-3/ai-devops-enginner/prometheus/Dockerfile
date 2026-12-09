FROM prom/prometheus:v3.1.0
USER root
COPY --chown=65534:65534 prometheus.yml /etc/prometheus/prometheus.yml
COPY --chown=65534:65534 alerts.yml /etc/prometheus/alerts.yml
RUN chmod 0444 /etc/prometheus/prometheus.yml /etc/prometheus/alerts.yml
USER 65534:65534
