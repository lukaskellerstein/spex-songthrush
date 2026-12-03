# Built from the repository root. pg_dump must be as new as the server.
FROM docker.io/library/postgres:18-alpine
RUN apk add --no-cache tzdata
COPY ops/backup/backup.sh /ops/backup.sh
ENTRYPOINT []
CMD ["sh", "/ops/backup.sh", "loop"]
