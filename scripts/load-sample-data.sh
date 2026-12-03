#!/usr/bin/env bash
# Load the made-up sample data into the running system. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."

for service in school billing; do
  docker compose exec -T "$service" songthrush-sample
done
