# Kubernetes

For the owners, when they deploy. Nothing here has been run on a cluster: the files are
only checked against the Kubernetes schemas (`scripts/check-kubernetes.sh`).

`k8s/` describes every part of `compose.yaml`, in the namespace `songthrush`. The nightly
backup is a CronJob (02:00, Prague time) that writes to the volume `backups`.

Before `kubectl apply -k deploy/k8s`:

1. Build the three images and push them where the cluster can fetch them:
   `songthrush-backend` (`backend/`), `songthrush-web` (`web/`) and `songthrush-backup`
   (`backup/`). Point to them with `images:` in `k8s/kustomization.yaml`.
2. Set `PUBLIC_URL` in `k8s/services.yaml` to the address people will open. With HTTPS,
   also set `COOKIE_SECURE` to `"true"` for the four services.
3. Make the secret, with new random values (never commit them):

   ```bash
   kubectl create namespace songthrush
   kubectl -n songthrush create secret generic songthrush \
     --from-literal=session-secret="$(openssl rand -hex 32)" \
     --from-literal=identity-db-password="$(openssl rand -hex 24)" \
     --from-literal=school-db-password="$(openssl rand -hex 24)" \
     --from-literal=billing-db-password="$(openssl rand -hex 24)" \
     --from-literal=messages-db-password="$(openssl rand -hex 24)"
   ```

Still to decide, and not in these files: the way in from the internet (the `gateway`
service is only reachable inside the cluster), and how to restore a backup there.
`scripts/restore.sh` works with Docker Compose only.
