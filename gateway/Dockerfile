FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM nginx:1.28-alpine
# Take the resolver from the container, so that restarted services are found again.
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 \
    IDENTITY_UPSTREAM=identity:8000 SCHOOL_UPSTREAM=school:8000 \
    BILLING_UPSTREAM=billing:8000 MESSAGES_UPSTREAM=messages:8000
COPY gateway/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=web /web/dist /usr/share/nginx/html
EXPOSE 8080
