#!/usr/bin/env bash
# Every test, type check and lint. The stack tests need Docker;
# `scripts/check.sh --no-docker` leaves them out.
set -euo pipefail
cd "$(dirname "$0")/.."

(
  cd backend
  uv run ruff check .
  uv run ruff format --check .
  uv run mypy
  if [ "${1:-}" = "--no-docker" ]; then
    uv run pytest -q
  else
    uv run pytest -q -m "stack or not stack"
  fi
)
(
  cd web
  [ -d node_modules ] || npm ci
  npm run --silent lint
  npm run --silent typecheck
  npm test --silent
)
