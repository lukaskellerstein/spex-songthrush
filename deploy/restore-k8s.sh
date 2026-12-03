#!/usr/bin/env bash
# Put all data on Kubernetes back as it was in a backup:  deploy/restore-k8s.sh <backup>
# Without a name it lists the backups. Uses the current kubectl context.
set -euo pipefail
NS=songthrush
APPS="gateway identity school billing messages"
kc() { kubectl -n "$NS" "$@"; }

job() { # job <name> <shell command>: run it where the backups and the passwords are
  kc delete job "$1" --ignore-not-found >/dev/null
  kc create job "$1" --from=cronjob/backup --dry-run=client -o json |
    python3 -c 'import json,sys; j=json.load(sys.stdin); s=j["spec"]; s["backoffLimit"]=0; p=s["template"]["spec"]; p["restartPolicy"]="Never"; p["containers"][0]["command"]=["bash","-c",sys.argv[1]]; s["template"].setdefault("metadata",{})["labels"]={"app":"backup"}; print(json.dumps(j))' "$2" |
    kc apply -f - >/dev/null
  if ! kc wait --for=condition=complete "job/$1" --timeout=600s >/dev/null; then
    kc logs "job/$1" >&2
    echo "$1 failed. The services are left stopped; see the log above." >&2
    exit 1
  fi
  kc logs "job/$1"
}

if [ -z "${1:-}" ]; then
  job list-backups "ls -1 /backups | grep -E '^20'"
  exit 0
fi
name=$1
[[ "$name" =~ ^20[0-9A-Za-z_-]+$ ]] || { echo "not a backup name" >&2; exit 2; }
read -r -p "All data will be as it was at $name. Type yes to go on: " answer
[ "$answer" = "yes" ] || exit 1
for app in $APPS; do kc scale "deployment/$app" --replicas=0; done
for app in $APPS; do kc rollout status "deployment/$app"; done
job restore "bash /ops/backup.sh now before-restore && bash /ops/backup.sh restore $name"
# Events still waiting belong to the data that was replaced: start NATS empty.
kc scale statefulset/nats --replicas=0
kc rollout status statefulset/nats
kc delete pvc data-nats-0
kc scale statefulset/nats --replicas=1
kc rollout status statefulset/nats
for app in $APPS; do kc scale "deployment/$app" --replicas=1; done
echo "Done."
