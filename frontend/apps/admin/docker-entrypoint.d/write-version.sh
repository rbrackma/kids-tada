#!/bin/sh
# Runs automatically before nginx starts (official nginx image convention: any
# executable *.sh in /docker-entrypoint.d/ runs at container start). Writes the
# deploy timestamp at that moment — the moment Watchtower actually (re)started
# this container — alongside the version/sha baked in at build time (Dockerfile
# ARG VERSION/GIT_SHA), so the frontend can fetch /version.json and show both.
# program_bytes is what this container takes on the disk, for Admin → Système → Données (ADR-0086).
set -eu

kib=$(du -sxk / 2>/dev/null | cut -f1) || true

cat > /usr/share/nginx/html/version.json <<JSON
{"version":"${APP_VERSION:-dev}","git_sha":"${GIT_SHA:-unknown}","started_at":"$(date -u +%Y-%m-%dT%H:%M:%SZ)","program_bytes":$((${kib:-0} * 1024))}
JSON
