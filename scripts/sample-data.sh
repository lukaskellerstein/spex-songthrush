#!/usr/bin/env bash
# Load the sample school (PRD D10) into the running system. Only on an empty one: it
# refuses where there are families or any school setup.
#   scripts/sample-data.sh
# COMPOSE_PROJECT_NAME and COMPOSE_FILE are honoured; SAMPLE_SERVICE_PREFIX is for the
# end-to-end tests, whose services are named test-e2e-*.
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_IGNORE_ORPHANS=1
prefix=${SAMPLE_SERVICE_PREFIX:-}

# The code in ops/seed/ is fed into the running containers: no image holds sample data.
seed() {
  local service=$1
  shift
  docker compose exec -T "${prefix}${service}" python - "$@" <"ops/seed/${service}.py"
}

# Nothing is written anywhere unless both agree.
seed school check
seed billing check

echo "Creating staff accounts..."
details=$(seed identity accounts)
# Said at once: if a later step fails, a second run is refused and this is the only copy.
echo "${details}"
echo "Adding instruments and teachers' rates..."
seed billing stock
echo "Setting up the school, the families and the timetable (about a minute)..."
counts=$(seed school load)
read -r families enrolments <<<"$counts"
echo "Waiting for the other services to hear about it..."
seed identity wait-parents "$families"
seed billing wait "$families" "$enrolments"

echo
echo "Sample data loaded: ${families} families, ${enrolments} places in the timetable."
echo "${details}"
echo "Parents sign in without a password: on the sign-in page ask for a link for, e.g.,"
echo "rodina01@example.com (Czech) or rodina06@example.com (English); the e-mail with the"
echo "link appears in data/outbox/email/."
