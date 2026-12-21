#!/usr/bin/env bash
set -euo pipefail
NS="${1:-uade-lab-oom}"
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
cat <<YAML | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: memory-hog
  namespace: $NS
spec:
  replicas: 1
  selector:
    matchLabels: {app: memory-hog}
  template:
    metadata:
      labels: {app: memory-hog}
    spec:
      containers:
      - name: memory-hog
        image: polinux/stress
        args: ["--vm", "1", "--vm-bytes", "180M", "--vm-hang", "1"]
        resources:
          limits: {memory: 64Mi}
          requests: {memory: 32Mi}
YAML
echo "Created OOMKilled lab in namespace $NS (image availability and node behavior may affect timing)."
echo "Cleanup: kubectl delete namespace $NS"
