FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.15 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY songthrush songthrush
RUN uv sync --frozen --no-dev --no-editable
RUN useradd --uid 1000 --create-home app \
    && mkdir -p /run/songthrush /outbox \
    && chown app /run/songthrush /outbox
USER app
ENV PATH=/app/.venv/bin:$PATH
ENTRYPOINT ["python", "-m", "songthrush.common.run"]
