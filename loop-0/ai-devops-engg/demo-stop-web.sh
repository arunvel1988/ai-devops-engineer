#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "Stopping demo-web. Blackbox exporter will fail its HTTP probe."
docker-compose stop demo-web
echo "Wait for the Prometheus rule's 30-second 'for' period plus scrape/evaluation time."
echo "Then inspect http://localhost:9090/alerts and the Plane project board."
