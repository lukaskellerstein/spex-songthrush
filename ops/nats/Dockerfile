# Build context is the repository root.
FROM nats:2.15-alpine
COPY ops/nats/nats.conf /etc/nats/nats.conf
# A named volume mounted on /data takes this ownership, so the server needs no root.
RUN mkdir -p /data && chown 1000:1000 /data
USER 1000:1000
CMD ["-c", "/etc/nats/nats.conf"]
