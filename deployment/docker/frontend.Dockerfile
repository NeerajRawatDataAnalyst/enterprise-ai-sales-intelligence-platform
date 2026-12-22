FROM node:24-alpine AS build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.31-alpine
# Security fixes released since the base image was built; CI scans the result.
USER root
RUN apk upgrade --no-cache
USER 101
ENV PORT=8080 API_UPSTREAM=http://api:8080 API_HOST=api NGINX_ENVSUBST_FILTER="^(PORT|API_)"
COPY deployment/docker/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /build/dist /usr/share/nginx/html
EXPOSE 8080
