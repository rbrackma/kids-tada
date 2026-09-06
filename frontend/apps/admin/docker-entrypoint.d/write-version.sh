#!/bin/sh
# Runs automatically before nginx starts (official nginx image convention: any
# executable *.sh in /docker-entrypoint.d/ runs at container start). Writes the
# deploy timestamp at that moment — the moment Watchtower actually (re)started
# this container — alongside the version/sha baked in at build time (Dockerfile
# ARG VERSION/GIT_SHA), so the frontend can fetch /version.json and show both.
set -eu

cat > /usr/share/nginx/html/version.json <<JSON
{"version":"${APP_VERSION:-dev}","git_sha":"${GIT_SHA:-unknown}","started_at":"$(date -u +%Y-%m-%dT%H:%M:%SZ)"}
JSON
