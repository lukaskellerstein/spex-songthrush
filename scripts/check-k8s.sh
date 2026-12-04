#!/bin/sh
# Check the Kubernetes files against the schemas, without a cluster. Needs kubectl and Docker.
set -eu
cd "$(dirname "$0")/.."
kubectl kustomize . | docker run --rm -i ghcr.io/yannh/kubeconform:v0.7.0 -strict -summary
