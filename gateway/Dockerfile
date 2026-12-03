FROM nginxinc/nginx-unprivileged:1.29-alpine
COPY default.conf.template /etc/nginx/templates/default.conf.template
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 \
    IDENTITY_HOST=identity SCHOOL_HOST=school BILLING_HOST=billing MESSAGES_HOST=messages WEB_HOST=web \
    TRUSTED_PROXY=127.0.0.1/32
