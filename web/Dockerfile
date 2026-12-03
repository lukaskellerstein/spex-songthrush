# Build context is the repository root.
FROM node:24-alpine AS deps
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM deps AS test
COPY web/ ./
# Vite writes temporary files next to its config and under node_modules.
RUN chown node:node /web /web/node_modules
USER node
CMD ["npm", "test"]

FROM deps AS build
COPY web/ ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.30-alpine AS runtime
COPY web/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
