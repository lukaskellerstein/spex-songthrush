FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH
WORKDIR /app
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache
COPY common common
COPY identity identity
COPY school school
COPY billing billing
COPY messages messages
RUN useradd --system --uid 10001 --user-group app && mkdir /outbox && chown app /outbox
USER app
CMD ["sh", "-c", "python -m common.migrate \"$SERVICE\" && exec uvicorn \"$SERVICE.main:app\" --host 0.0.0.0 --port 8000"]
