FROM python:3.13-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TZ=Europe/Prague
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home app
ARG SERVICE
ENV SERVICE=${SERVICE}
COPY common/st_common ./st_common
COPY ${SERVICE}/${SERVICE}_app ./${SERVICE}_app
USER app
EXPOSE 8000
CMD ["sh", "-c", "python -m st_common.migrate ${SERVICE}_app && exec uvicorn ${SERVICE}_app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
