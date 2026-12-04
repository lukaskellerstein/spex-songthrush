#!/bin/sh
# Load made-up sample data for trying the system out. Run it once, after docker compose up.
# Do not run it on a system with real data.
set -e
cd "$(dirname "$0")/.."
docker compose exec -T identity python -m identity.sample
docker compose exec -T school python -m school.sample
docker compose exec -T billing python -m billing.sample
