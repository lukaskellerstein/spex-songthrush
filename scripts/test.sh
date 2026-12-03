#!/usr/bin/env bash
# Run tests in containers against throwaway Postgres (AD-13).
#   scripts/test.sh                 all unit and integration suites
#   scripts/test.sh identity        one suite: common identity school billing messages web gateway backup
#   scripts/test.sh e2e             the whole path through the gateway, on a fresh stack of its own
# COMPOSE_PROJECT_NAME is honoured. A running app stack is left alone.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

all=(common identity school billing messages web gateway backup)

case "${1:-}" in
  "") suites=("${all[@]}") ;;
  common | identity | school | billing | messages | web | gateway | backup) suites=("$1") ;;
  e2e) suites=(e2e) ;;
  *)
    echo "usage: scripts/test.sh [common|identity|school|billing|messages|web|gateway|backup|e2e]" >&2
    exit 2
    ;;
esac

# The app's containers share the project name; they are not "orphans" to act on.
export COMPOSE_IGNORE_ORPHANS=1
compose() { docker compose -f compose.test.yaml "$@"; }

# The end-to-end stack: its services hold throwaway volumes, which `down` alone would keep.
e2e_services=(test-e2e-runner test-e2e-gateway test-e2e-web
  test-e2e-identity test-e2e-school test-e2e-billing test-e2e-messages
  test-e2e-identity-db test-e2e-school-db test-e2e-billing-db test-e2e-messages-db
  test-e2e-nats)
remove_e2e() { compose rm --stop --force --volumes "${e2e_services[@]}" >/dev/null 2>&1; }

# Removes only what compose.test.yaml defines. Never add --remove-orphans here.
cleanup() {
  remove_e2e
  compose down --timeout 5 >/dev/null 2>&1
}
trap cleanup EXIT
trap 'exit 130' INT TERM

sample_data() {
  COMPOSE_FILE=compose.test.yaml SAMPLE_SERVICE_PREFIX=test-e2e- scripts/sample-data.sh </dev/null
}

# A fresh stack, the sample data in it (and refused a second time), then the runner.
run_e2e() {
  local output password status=0
  remove_e2e # nothing left over from an interrupted run
  compose up -d --build --quiet-build --wait test-e2e-gateway || return 1
  output=$(sample_data) || return 1
  echo "$output"
  password=$(awk '/^Password: /{print $2; exit}' <<<"$output")
  if sample_data >/dev/null 2>&1; then
    echo "sample data was loaded a second time: it must refuse" >&2
    return 1
  fi
  echo "A second load of the sample data is refused."
  E2E_PASSWORD=$password compose run --rm --build --quiet-build -T test-e2e-runner </dev/null || status=1
  return $status
}

failed=()
for suite in "${suites[@]}"; do
  echo
  echo "=== ${suite} ==="
  if [[ $suite == e2e ]]; then
    if ! run_e2e; then
      compose logs --tail 5 test-e2e-gateway test-e2e-identity test-e2e-school \
        test-e2e-billing test-e2e-messages >&2
      failed+=("${suite}")
    fi
    continue
  fi
  # `run --build` does not rebuild what a suite only depends on.
  if [[ $suite == gateway ]] && ! compose build test-gateway-nginx test-gateway-proxied test-gateway-stub; then
    failed+=("${suite}")
    continue
  fi
  compose run --rm --build -T "test-${suite}" </dev/null || failed+=("${suite}")
done

echo
if ((${#failed[@]})); then
  echo "FAILED: ${failed[*]}" >&2
  exit 1
fi
echo "All passed: ${suites[*]}"
