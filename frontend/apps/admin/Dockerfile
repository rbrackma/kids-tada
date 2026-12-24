# Build context is the REPO ROOT (not frontend/) so this image can also bundle
# doc-as-code-architecture/, doc-as-code-specifications/, doc-as-code-database/ and docs/ alongside the built Admin SPA — see compose.yml.
FROM node:26-alpine AS build
WORKDIR /workspace

# Same version as package.json's packageManager. Node no longer ships corepack.
RUN npm install -g pnpm@12.30.1

COPY frontend/package.json frontend/pnpm-workspace.yaml frontend/pnpm-lock.yaml ./
COPY frontend/packages/i18n/package.json packages/i18n/package.json
COPY frontend/packages/types/package.json packages/types/package.json
COPY frontend/packages/ui/package.json packages/ui/package.json
COPY frontend/packages/demo-tour/package.json packages/demo-tour/package.json
COPY frontend/apps/admin/package.json apps/admin/package.json
RUN pnpm install --frozen-lockfile

COPY frontend/packages/ packages/
COPY frontend/apps/admin/ apps/admin/
RUN pnpm --filter admin build

FROM nginx:1.31-alpine
COPY --from=build /workspace/apps/admin/dist /usr/share/nginx/html
COPY doc-as-code-architecture/ /usr/share/nginx/html/doc-as-code-architecture/
COPY doc-as-code-specifications/ /usr/share/nginx/html/doc-as-code-specifications/
COPY doc-as-code-database/ /usr/share/nginx/html/doc-as-code-database/
COPY docs/ /usr/share/nginx/html/docs/
COPY frontend/api.nginx.conf /etc/nginx/snippets/api.conf
COPY frontend/apps/admin/nginx.conf /etc/nginx/conf.d/default.conf
# A mistake in them stops the build here, rather than Admin at its next start.
RUN nginx -t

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
