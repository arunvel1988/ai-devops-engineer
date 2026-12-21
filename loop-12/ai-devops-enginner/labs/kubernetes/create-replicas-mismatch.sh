#!/usr/bin/env bash
set -euo pipefail
NS="${1:-uade-lab-replicas}"
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$NS" create deployment replicas-demo --image=nginx:1.27 --replicas=3 --dry-run=client -o yaml | kubectl apply -f -
# Apply a deliberately impossible scheduling constraint to make replicas unavailable.
kubectl -n "$NS" patch deployment replicas-demo --type='merge' -p '{"spec":{"template":{"spec":{"nodeSelector":{"uade-lab-node":"does-not-exist"}}}}}'
echo "Created replica availability lab in namespace $NS"
echo "Cleanup: kubectl delete namespace $NS"
