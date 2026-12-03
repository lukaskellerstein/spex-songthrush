# Build context is the repository root. The runner of the end-to-end tests (AD-13).
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY ops/e2e/test_e2e.py ./
CMD ["python", "-m", "unittest", "-v", "-f", "test_e2e"]
