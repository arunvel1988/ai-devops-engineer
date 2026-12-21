#!/usr/bin/env bash
set -euo pipefail
NS="${1:-uade-lab-crash}"
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$NS" create deployment broken-app --image=busybox:1.36 --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$NS" patch deployment broken-app --type='strategic' -p '{"spec":{"template":{"spec":{"containers":[{"name":"busybox","image":"busybox:1.36","command":["sh","-c","echo intentional crash; exit 1"]}]}}}}'
echo "Created CrashLoopBackOff lab in namespace $NS"
echo "Cleanup: kubectl delete namespace $NS"
