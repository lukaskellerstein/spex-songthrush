# One image per service: docker build --build-arg SERVICE=school .
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim
ARG SERVICE
WORKDIR /app
ENV UV_LINK_MODE=copy PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY st_common ./st_common
COPY st_${SERVICE} ./st_${SERVICE}
RUN useradd --uid 10001 --create-home app && mkdir -p /outbox && chown app /outbox
USER app
ENV PATH="/app/.venv/bin:$PATH" SERVICE=${SERVICE} PYTHONPATH=/app
CMD ["sh", "-c", "exec uvicorn st_$SERVICE.main:app --factory --host 0.0.0.0 --port 8000 --no-access-log"]
