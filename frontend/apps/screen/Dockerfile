# Build context is frontend/ (not apps/screen/) so the pnpm workspace's shared
# packages (packages/types, packages/ui) are reachable — see compose.yml.
FROM node:20-alpine AS build
WORKDIR /workspace

RUN corepack enable && corepack prepare pnpm@12.3.4 --activate

COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY packages/i18n/package.json packages/i18n/package.json
COPY packages/types/package.json packages/types/package.json
COPY packages/ui/package.json packages/ui/package.json
COPY apps/screen/package.json apps/screen/package.json
RUN pnpm install --frozen-lockfile

COPY packages/ packages/
COPY apps/screen/ apps/screen/
RUN pnpm --filter screen build

FROM nginx:1.27-alpine
COPY --from=build /workspace/apps/screen/dist /usr/share/nginx/html
COPY apps/screen/nginx.conf /etc/nginx/conf.d/default.conf

# Baked in at build time by CI (ADR-0015); write-version.sh turns them into a
# static /version.json at container start, once nginx is actually serving —
# see docker-entrypoint.d/write-version.sh.
ARG VERSION=dev
ARG GIT_SHA=unknown
ENV APP_VERSION=$VERSION
ENV GIT_SHA=$GIT_SHA
COPY apps/screen/docker-entrypoint.d/write-version.sh /docker-entrypoint.d/20-write-version.sh
RUN chmod +x /docker-entrypoint.d/20-write-version.sh

EXPOSE 80
