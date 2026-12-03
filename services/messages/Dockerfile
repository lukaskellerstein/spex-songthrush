# Build context is the repository root.
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv
COPY constraints.txt /build/
COPY libs/common/pyproject.toml /build/common/
COPY libs/common/songthrush_common /build/common/songthrush_common
COPY services/messages/pyproject.toml /build/service/
RUN pip install -c /build/constraints.txt /build/common /build/service
RUN useradd --system --uid 10001 app

FROM base AS test
RUN pip install -c /build/constraints.txt "/build/common[test]"
COPY services/messages/app ./app
COPY services/messages/migrations ./migrations
COPY services/messages/tests ./tests
USER app
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]

FROM base AS runtime
COPY services/messages/app ./app
COPY services/messages/migrations ./migrations
COPY services/messages/entrypoint.sh /usr/local/bin/entrypoint.sh
# Starts as root only to take ownership of the bind-mounted outbox, then drops to `app`.
ENTRYPOINT ["/bin/sh", "/usr/local/bin/entrypoint.sh"]
EXPOSE 8000
CMD ["uvicorn", "app.main:build_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
