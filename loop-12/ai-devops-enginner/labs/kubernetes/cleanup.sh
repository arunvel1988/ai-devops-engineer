#!/usr/bin/env bash
set -euo pipefail
for ns in uade-lab-imagepull uade-lab-crash uade-lab-oom uade-lab-replicas; do
  kubectl delete namespace "$ns" --ignore-not-found --wait=false
done
echo "Requested cleanup of UADE Kubernetes lab namespaces."
