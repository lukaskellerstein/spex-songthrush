#!/bin/sh
# `./songthrush sample-data`: made-up data to try the system with. Never loads by itself.
set -eu
cd "$(dirname "$0")/.."
# The school refuses if it already holds data, and then nothing else runs.
docker compose exec -T school python -m app.cli.sample_data
docker compose exec -T billing python -m app.cli.sample_data
docker compose exec -T identity python -m app.cli.sample_data
