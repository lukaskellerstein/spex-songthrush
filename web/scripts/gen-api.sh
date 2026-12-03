#!/bin/sh
# Generates TypeScript types from each service's OpenAPI description, without running the services.
set -eu
cd "$(dirname "$0")/../.."
mkdir -p web/src/api/types
for service in identity school billing messages; do
  (cd "services/$service" && uv run python -c 'import json; from app.main import app; print(json.dumps(app.openapi()))') \
    > "web/src/api/types/$service.json"
  (cd web && npx openapi-typescript "src/api/types/$service.json" -o "src/api/types/$service.d.ts" >/dev/null)
  rm "web/src/api/types/$service.json"
done
