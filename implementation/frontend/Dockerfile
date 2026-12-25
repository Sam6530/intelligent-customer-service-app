ARG BASE_REGISTRY=docker.io/library
ARG NODE_BASE_IMAGE=${BASE_REGISTRY}/node:22-bookworm-slim
ARG NGINX_BASE_IMAGE=${BASE_REGISTRY}/nginx:1.28-alpine
FROM ${NODE_BASE_IMAGE} AS build
WORKDIR /app
RUN corepack enable
COPY package.json pnpm-lock.yaml ./
RUN corepack pnpm@10.20.0 install --frozen-lockfile
COPY . .
RUN corepack pnpm@10.20.0 run build

FROM ${NGINX_BASE_IMAGE}
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
