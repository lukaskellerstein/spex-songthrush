# Songthrush on Kubernetes

A kustomize base for the whole system in the namespace `songthrush`.

**What has and has not been tried.** The manifests have only been rendered, with
`kubectl kustomize deploy/k8s`. Nothing here has been applied to a cluster, no image has
been pushed to a registry, and restoring a backup on Kubernetes is neither scripted nor
tried. Of the commands below only `docker compose build` and
`kubectl kustomize deploy/k8s` were run; `docker tag`, `docker push` and every command
that talks to a cluster were **not**. Treat them as untested.

## What you get

- The gateway and the web app, the four services (one copy each), as Deployments.
- Four Postgres databases and NATS as StatefulSets, each with its own volume.
- Volumes `outbox` (the message files) and `backups`.
- A CronJob that makes a backup every night at 01:30 Europe/Prague.
- NetworkPolicies: nothing comes in except along the edges the system needs. They work
  only if your cluster's network plugin enforces them.
- ClusterIP Services only. The Ingress, its TLS certificate and its address are yours:
  point it at the Service `gateway`, port 8080.

## Before applying

1. **Images.** Build them from the repository root with Compose, then tag and push them
   to your registry under the names set in `kustomization.yaml` (`images:`). Compose
   names them `songthrush-<name>`, for the names gateway, web, identity, school, billing,
   messages, nats and backup:

       docker compose build
       docker tag songthrush-gateway registry.example.com/songthrush/gateway:1
       docker push registry.example.com/songthrush/gateway:1

2. **Secrets.** Replace every `CHANGE-ME` in `secret.yaml`: two random secrets of 32
   characters or more, and four database passwords (letters, digits, `-`, `_`). Do not
   commit the real values.
3. **Addresses**, in the ConfigMap in the same file: `PUBLIC_URL` (the address people
   open), `TRUSTED_PROXIES` (the network of your ingress, so that the real address of a
   visitor is seen; leave `127.0.0.1/32` if unsure), the school's bank account, address and
   company number, and `CARD_PROVIDER` (`none` until a real provider exists). See the main
   README, "Before real use".
4. **Cluster name.** The gateway finds the services as
   `<name>.songthrush.svc.cluster.local` (`UPSTREAM_SUFFIX` in `web.yaml`). Change it if
   your cluster's domain or the namespace differs.

## Applying

    kubectl kustomize deploy/k8s
    kubectl apply -k deploy/k8s
    kubectl -n songthrush get pods

The first director:

    kubectl -n songthrush exec deploy/identity -- python -m app.cli create-director --email director@your-school.example --password 'a long password'

## Sample data

Only for trying the system, never on the real one. `scripts/sample-data.sh` works through
Compose; on a cluster the same files in `ops/seed/` are fed to the pods by hand, in the
script's order, for example:

    kubectl -n songthrush exec -i deploy/school -- python - check < ops/seed/school.py

(then `billing check`, `identity accounts`, `billing stock`, `school load`, which prints
two numbers, `identity wait-parents <first>` and `billing wait <first> <second>`).

## Backups

The CronJob writes into the volume `backups`; a failed backup is a failed Job:

    kubectl -n songthrush get jobs
    kubectl -n songthrush create job --from=cronjob/backup backup-now

Copy the volume somewhere outside the cluster yourself, with `erased-families.txt`, and
delete copies older than 30 days (see the main README, "Backups").

Restoring is not scripted here. `scripts/restore.sh` shows the order that keeps the data
right: stop the gateway and the services; save the current state; load the four dumps
(`backup.py restore-databases`); delete the event stream (`python -m app.cli
delete-stream` in school); erase again the families erased since the backup
(`erased-list` piped into `erase-listed`); hold reminders and new blocks, because payments
may be missing (`python -m app.cli hold-reminders` in billing); `backup.py restore-finished`;
start everything. Until `restore-finished` the databases are marked and the services refuse
to start, so run the one-off commands in pods of their own. Rehearse it before you depend
on it.
