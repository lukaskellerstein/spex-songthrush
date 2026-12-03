#!/usr/bin/env bash
# Run tests in containers against throwaway Postgres (AD-13).
#   scripts/test.sh                 all unit and integration suites
#   scripts/test.sh identity        one suite: common identity school billing messages web gateway
# COMPOSE_PROJECT_NAME is honoured. A running app stack is left alone.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

all=(common identity school billing messages web gateway)

case "${1:-}" in
  "") suites=("${all[@]}") ;;
  common | identity | school | billing | messages | web | gateway) suites=("$1") ;;
  e2e)
    echo "The end-to-end suite arrives with ticket 9." >&2
    exit 1
    ;;
  *)
    echo "usage: scripts/test.sh [common|identity|school|billing|messages|web|gateway|e2e]" >&2
    exit 2
    ;;
esac

# The app's containers share the project name; they are not "orphans" to act on.
export COMPOSE_IGNORE_ORPHANS=1
compose() { docker compose -f compose.test.yaml "$@"; }

# Removes only what compose.test.yaml defines. Never add --remove-orphans here.
cleanup() { compose down --timeout 5 >/dev/null 2>&1; }
trap cleanup EXIT
trap 'exit 130' INT TERM

failed=()
for suite in "${suites[@]}"; do
  echo
  echo "=== ${suite} ==="
  # `run --build` does not rebuild what a suite only depends on.
  if [[ $suite == gateway ]] && ! compose build test-gateway-nginx test-gateway-stub; then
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
