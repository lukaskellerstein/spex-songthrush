#!/bin/sh
set -eu
outbox="${OUTBOX_DIR:-/outbox}"
mkdir -p "$outbox/email" "$outbox/sms"
chown app:app "$outbox" "$outbox/email" "$outbox/sms"
exec setpriv --reuid=app --regid=app --init-groups "$@"
