# syntax=docker/dockerfile:1
# Contract for this image (Phase 0 must satisfy it):
#   - apps/web/package.json declares "packageManager": "pnpm@<version>" and has pnpm-lock.yaml
#   - scripts: dev, build, lint, typecheck, test, test:e2e, format, gen:api
#   - vite.config.ts: server.host true, server.allowedHosts includes "web" and "localhost",
#     proxy "/api" (with ws: true) -> process.env.VITE_API_PROXY_TARGET
ARG NODE_VERSION=24

FROM node:${NODE_VERSION}-slim AS base
ENV PNPM_HOME=/pnpm PATH="/pnpm:${PATH}"
RUN corepack enable
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

# ---- dev: Vite dev server; source is bind-mounted by compose, node_modules stays in the image volume
FROM base AS dev
COPY . .
EXPOSE 5173
CMD ["pnpm", "dev", "--host", "0.0.0.0", "--port", "5173"]

# ---- e2e: Playwright with the browser version that matches the installed @playwright/test
FROM base AS e2e
RUN pnpm exec playwright install --with-deps chromium
COPY . .
CMD ["pnpm", "test:e2e"]

# ---- build + prod: static files behind nginx
FROM base AS build
ARG VITE_API_BASE_URL=""
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
COPY . .
RUN pnpm build

FROM nginx:1.27-alpine AS prod
# Where nginx forwards /api; the deploy sets the api's Cloud Run URL (https://...run.app).
ENV API_UPSTREAM=http://api:8000
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
EXPOSE 8080
