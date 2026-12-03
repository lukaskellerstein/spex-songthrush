# Built from the repository root: docker build -f services/billing/Dockerfile .
FROM docker.io/library/python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /build
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock ./
COPY libs/common libs/common
COPY services/identity/pyproject.toml services/identity/
COPY services/school/pyproject.toml services/school/
COPY services/billing/pyproject.toml services/billing/
COPY services/messages/pyproject.toml services/messages/
RUN uv export --frozen --package songthrush-billing --no-dev --no-emit-workspace -o /tmp/requirements.txt \
    && uv pip install --system --no-cache -r /tmp/requirements.txt \
    && uv pip install --system --no-cache --no-deps ./libs/common
WORKDIR /service
COPY services/billing/app app
COPY services/billing/migrations migrations
CMD ["python", "-m", "common.serve"]
