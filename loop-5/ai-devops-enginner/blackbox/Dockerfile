FROM prom/blackbox-exporter:v0.25.0
USER root
COPY --chown=65534:65534 blackbox.yml /etc/blackbox/blackbox.yml
RUN chmod 0444 /etc/blackbox/blackbox.yml
USER 65534:65534
