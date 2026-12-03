FROM postgres:17-alpine
COPY backup.sh restore.sh /scripts/
RUN chmod +x /scripts/*.sh
ENTRYPOINT []
CMD ["/scripts/backup.sh", "loop"]
