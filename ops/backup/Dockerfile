# Build context is the repository root.
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-17 tzdata \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY ops/backup/backup.py ./
RUN useradd --system --uid 10001 app

FROM base AS test
COPY ops/backup/tests ./tests
# Run by the tests against a stand-in for docker.
COPY scripts/restore.sh ./scripts/restore.sh
USER app
CMD ["python", "-m", "unittest", "discover", "-v", "-s", "tests", "-t", "."]

FROM base AS runtime
COPY ops/backup/entrypoint.sh /usr/local/bin/entrypoint.sh
# Starts as root only to take ownership of the bind-mounted backups, then drops to `app`.
ENTRYPOINT ["/bin/sh", "/usr/local/bin/entrypoint.sh"]
CMD ["serve"]
