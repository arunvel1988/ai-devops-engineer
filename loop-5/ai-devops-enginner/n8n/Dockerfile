FROM n8nio/n8n:latest
USER root
COPY --chown=1000:1000 workflows/ /workflows/
RUN find /workflows -type d -exec chmod 0555 {} \; && find /workflows -type f -exec chmod 0444 {} \;
USER node
