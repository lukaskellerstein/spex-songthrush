FROM postgres:17-alpine
COPY --chmod=755 databases.sh backup.sh schedule.sh restore.sh /usr/local/bin/
CMD ["schedule.sh"]
