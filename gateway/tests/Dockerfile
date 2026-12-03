# Test image of the gateway suite: the stub and the tests. Build context is the repository root.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY gateway/tests/stub.py gateway/tests/test_gateway.py ./
USER nobody
CMD ["python", "-m", "unittest", "-v", "test_gateway"]
