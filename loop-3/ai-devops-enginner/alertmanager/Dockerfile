FROM prom/alertmanager:v0.28.1
USER root
COPY --chown=65534:65534 alertmanager.yml /etc/alertmanager/alertmanager.yml
RUN chmod 0444 /etc/alertmanager/alertmanager.yml
USER 65534:65534
