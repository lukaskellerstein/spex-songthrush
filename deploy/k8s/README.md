# Deploying to Kubernetes

These files have been rendered (`kubectl kustomize deploy/k8s`) but **never
applied to a cluster**. Treat the first deployment as a test.

1. Build and push the seven images, then set their names and tags under `images:`
   in `kustomization.yaml`:

       docker build -t REGISTRY/songthrush/identity:1 --build-arg SERVICE=identity backend   # also school, billing, messages
       docker build -t REGISTRY/songthrush/web:1 web
       docker build -t REGISTRY/songthrush/gateway:1 gateway
       docker build -t REGISTRY/songthrush/backup:1 ops/backup

2. Change the address and bank account in `config.yaml` and `ingress.yaml`, and
   provide the TLS secret `songthrush-tls`.
3. Create the namespace and the database password (letters and digits only; it
   goes into a URL), then apply:

       kubectl apply -f deploy/k8s/namespace.yaml
       kubectl -n songthrush create secret generic songthrush-db --from-literal=password=CHOOSE_ONE
       kubectl apply -k deploy/k8s

4. Create the first director:

       kubectl -n songthrush exec -it deploy/identity -- python -m st_identity.cli create-director EMAIL NAME

Before real use:

- Email and SMS are only written to files (the `outbox` volume) and card payment
  is fake. Parents cannot sign in until a real mail sender replaces
  `backend/st_messages/gateways.py`.
- The backup volume lives in the same cluster. Copy it somewhere else.
- The one-command restore is for Docker Compose. In a cluster: scale the four
  services to 0, run `/scripts/restore.sh NAME` in a pod of the backup image with
  the `backups` volume and `PGPASSWORD`, delete the NATS volume's `jetstream`
  folder while NATS is stopped, and scale back up. Rehearse this once.
- NetworkPolicies work only if the cluster's network plugin enforces them.
- Keep one replica of each service.
