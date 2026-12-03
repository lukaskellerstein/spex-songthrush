#!/usr/bin/env bash
# Check the Kubernetes files against the Kubernetes schemas. No cluster is needed or
# touched. Needs Docker, and the internet to fetch the checker and the schemas.
set -euo pipefail
cd "$(dirname "$0")/.."

docker run --rm -v "$PWD/deploy/k8s:/k8s:ro" ghcr.io/yannh/kubeconform:v0.7.0 \
  -strict -summary -kubernetes-version 1.34.0 -ignore-filename-pattern kustomization /k8s
