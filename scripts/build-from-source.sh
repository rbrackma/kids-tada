#!/bin/sh
# Build Kids-TaDa from this checkout and start it, so the version shown everywhere is the
# truth. Run it ON THE NAS, in the deployment directory, usually right after `git pull`:
#
#   sudo sh scripts/build-from-source.sh                    # the services COMPOSE_PROFILES turns on
#   sudo sh scripts/build-from-source.sh --profile scan     # extra `docker compose` options go first
#
# What it fixes:
#   - `docker compose up -d` without `--build` starts the image already pulled from GHCR, so a
#     fresh `git pull` changes nothing and Admin still shows the last release.
#   - A plain `--build` stamps no version, so Admin can't tell a local build from a release.
#     This script stamps the branch (« build de main ») and the commit, or the release number
#     when HEAD sits exactly on a release tag (v1.138.0).
#   - Watchtower replaces any image that differs from GHCR's `latest` within 5 minutes, which
#     would undo this build. Images built here are marked so that it skips them (compose.yml,
#     x-local-build), even if a later `docker compose up -d` starts it again. The script also stops
#     it, because the images running until now may not carry that mark.
#   - Compose sometimes no longer recognises a running container as its own, and `up` then stops on
#     « The container name … is already in use ». The script removes the old containers itself, once
#     the build has worked. No data is lost: it is in volumes and folders, never in a container.
set -eu

cd "$(dirname "$0")/.."

# Under sudo, git refuses a checkout owned by another user ("dubious ownership").
git_() { git -c safe.directory="$(pwd)" "$@"; }

sha=$(git_ rev-parse --short HEAD)
tag=$(git_ describe --tags --exact-match HEAD 2>/dev/null || true)
case "$tag" in
  v[0-9]*.[0-9]*.[0-9]*) version=${tag#v} ;;          # exactly a release: show it as one
  *) version=$(git_ rev-parse --abbrev-ref HEAD)        # a branch, e.g. main
     [ "$version" = "HEAD" ] && version=$sha ;;         # detached, not on a release tag
esac
if [ -n "$(git_ status --porcelain --untracked-files=no)" ]; then
  echo "Note: this checkout has uncommitted changes; they are built too, under $version ($sha)."
fi

# Docker wants a .env, even one that says nothing: every line of the example is optional.
if [ ! -e .env ]; then
  (umask 077; cp .env.example .env)
  echo "Note: there was no .env. Made one from .env.example, where every line is optional."
fi

# Before the build, because one can outlast Watchtower's 5 minutes; and again after it, because
# `up` starts every service, Watchtower included.
docker compose "$@" stop kids-tada-watchtower

echo "Building version '$version' ($sha) from source..."
export KIDS_TADA_BUILD_VERSION="$version" KIDS_TADA_BUILD_SHA="$sha"
docker compose "$@" build

# Only now, so a failed build leaves everything running. Each service's container has the service's
# name (a test checks it). OneDrive's sync containers are not built here: they keep running.
# Never `rm -v` here: that is what could take data with it.
echo "Replacing the old containers..."
services=$(docker compose "$@" config --services)
for name in $services; do
  case "$name" in kids-tada-watchtower | kids-tada-storage-onedrive-*) continue ;; esac
  if docker container inspect "$name" >/dev/null 2>&1; then
    docker stop "$name" >/dev/null
    docker rm "$name" >/dev/null
  fi
done

docker compose "$@" up -d

docker compose "$@" stop kids-tada-watchtower
echo
echo "Done. Admin and the kiosk now show '$version' ($sha)."
echo "It stays until you build again: Watchtower leaves images built here alone."
echo "To go back to automatic updates from GHCR:"
echo "  sudo docker compose pull && sudo docker compose up -d"
