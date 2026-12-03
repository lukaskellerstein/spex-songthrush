# Build context is the repository root.
FROM nginxinc/nginx-unprivileged:1.30-alpine
# Docker's DNS is 127.0.0.11, other engines differ: take it from /etc/resolv.conf.
# UPSTREAM_SUFFIX: appended to the service names (Kubernetes needs full names, as nginx's
# resolver ignores search domains). TRUSTED_PROXIES: one network (CIDR) of a proxy in front.
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 GATEWAY_READ_TIMEOUT=60s UPSTREAM_SUFFIX="" TRUSTED_PROXIES=127.0.0.1/32
RUN rm /etc/nginx/conf.d/default.conf
COPY gateway/nginx.conf gateway/api.conf /etc/nginx/
COPY gateway/templates/ /etc/nginx/templates/
