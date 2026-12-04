#!/bin/sh
# Every test, the type checks and the lint. Needs no Docker and no network.
set -e
cd "$(dirname "$0")/.."
(cd backend && uv run pytest -q && uv run ruff check . && uv run mypy)
(cd web && npm test --silent && npm run --silent typecheck && npm run --silent lint)
