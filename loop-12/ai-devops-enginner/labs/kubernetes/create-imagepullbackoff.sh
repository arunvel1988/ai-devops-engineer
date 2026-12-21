#!/usr/bin/env bash
set -euo pipefail
NS="${1:-uade-lab-imagepull}"
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$NS" create deployment broken-web --image=nginx:uade-invalid-test --replicas=1 --dry-run=client -o yaml | kubectl apply -f -
echo "Created ImagePullBackOff lab in namespace $NS"
echo "Observe: kubectl get pods -n $NS -w"
echo "Cleanup: kubectl delete namespace $NS"
