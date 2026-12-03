# Test image of the shared package. Build context is the repository root.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv
COPY constraints.txt ./
COPY libs/common/pyproject.toml ./common/
COPY libs/common/songthrush_common ./common/songthrush_common
RUN pip install -c constraints.txt "./common[test]"
COPY libs/common/tests ./tests
RUN useradd --system --uid 10001 app
USER app
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]
