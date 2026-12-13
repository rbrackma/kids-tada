# Build context is the REPO ROOT (not frontend/) so this image can also bundle
# doc-as-code-architecture/, doc-as-code-specifications/ and docs/ alongside the built Admin SPA — see compose.yml.
FROM node:20-alpine AS build
WORKDIR /workspace

RUN corepack enable && corepack prepare pnpm@12.3.4 --activate

COPY frontend/package.json frontend/pnpm-workspace.yaml frontend/pnpm-lock.yaml ./
COPY frontend/packages/i18n/package.json packages/i18n/package.json
COPY frontend/packages/types/package.json packages/types/package.json
COPY frontend/packages/ui/package.json packages/ui/package.json
COPY frontend/apps/admin/package.json apps/admin/package.json
RUN pnpm install --frozen-lockfile

COPY frontend/packages/ packages/
COPY frontend/apps/admin/ apps/admin/
RUN pnpm --filter admin build

FROM nginx:1.27-alpine
COPY --from=build /workspace/apps/admin/dist /usr/share/nginx/html
COPY doc-as-code-architecture/ /usr/share/nginx/html/doc-as-code-architecture/
COPY doc-as-code-specifications/ /usr/share/nginx/html/doc-as-code-specifications/
COPY docs/ /usr/share/nginx/html/docs/
COPY frontend/apps/admin/nginx.conf /etc/nginx/conf.d/default.conf

# Baked in at build time by CI (ADR-0015); write-version.sh turns them into a
# static /version.json at container start, once nginx is actually serving —
# see docker-entrypoint.d/write-version.sh.
ARG VERSION=dev
ARG GIT_SHA=unknown
ENV APP_VERSION=$VERSION
ENV GIT_SHA=$GIT_SHA
COPY frontend/apps/admin/docker-entrypoint.d/write-version.sh /docker-entrypoint.d/20-write-version.sh
RUN chmod +x /docker-entrypoint.d/20-write-version.sh

EXPOSE 80
