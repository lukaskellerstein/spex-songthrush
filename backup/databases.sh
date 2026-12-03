# The databases and how to reach them. Read by backup.sh and restore.sh.
DATABASES="identity school billing messages"
BACKUPS=${BACKUPS:-/backups}

# on <database> <command> [arguments]: run a PostgreSQL command against its server.
# The host is <name>-db and the user is <name>. The password is <NAME>_DB_PASSWORD,
# or the name itself, as on a developer's computer.
# (sh has no local variables, so these have names no caller uses.)
on() {
  on_server=$1
  on_command=$2
  shift 2
  on_variable="$(echo "$on_server" | tr '[:lower:]' '[:upper:]')_DB_PASSWORD"
  eval "on_password=\${$on_variable:-$on_server}"
  PGPASSWORD=$on_password "$on_command" -h "$on_server-db" -U "$on_server" "$@"
}
