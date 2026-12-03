# Build context is the repository root.
FROM nginxinc/nginx-unprivileged:1.30-alpine
# Docker's DNS is 127.0.0.11, other engines differ: take it from /etc/resolv.conf.
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 GATEWAY_READ_TIMEOUT=60s
RUN rm /etc/nginx/conf.d/default.conf
COPY gateway/nginx.conf gateway/api.conf /etc/nginx/
COPY gateway/templates/ /etc/nginx/templates/
