#!/usr/bin/env bash
# One-time migration for the container and volume renames (ADR-0035, and ADR-0042 for the
# classifier). Safe to run more than once, and on a deployment at ANY of the older names.
#
# Docker cannot rename a volume, and Compose treats a differently-named volume as a NEW,
# EMPTY one — so starting the renamed stack without this would leave the backend on a
# fresh database and orphan the coins, tasks and history in the old volume. This copies
# the data across first.
#
# Run it ON THE NAS, in the deployment directory, after `git pull` and BEFORE the first
# `docker compose up -d` with the new compose.yml:
#
#     sudo ./scripts/migrate-container-names.sh --dry-run     # look before doing anything
#     sudo ./scripts/migrate-container-names.sh               # asks before it stops anything
#
# What it does, in order:
#   1. Stops and removes the OLD containers (gracefully — SQLite must not be copied while
#      the backend has it open). Compose recreates them under the new names.
#   2. For each old volume, creates the new one and copies the data across.
#   3. VERIFIES each copy by checksum and stops if any file differs.
#
# What it will never do:
#   - delete an old volume (it prints the command; you run it after checking),
#   - overwrite a new volume that already has data (so re-running is safe),
#   - guess when an old volume name is ambiguous (it stops and lists the candidates).
#
# Set DOCKER to change the docker command (default: docker).

set -euo pipefail

DOCKER="${DOCKER:-docker}"
DRY_RUN=0
ASSUME_YES=0

# Containers as they were named before the renames. The Watchtower one had no explicit
# name, so Compose generated it from the project and service. `kids-tada-classify` is the
# classifier's name between ADR-0035 and ADR-0042 (now kids-tada-scanner-classifier).
OLD_CONTAINERS=(backend screen admin pronote scan classify kids-tada-classify kids-tada-watchtower-1)

# old volume name (without Compose's project prefix) : new volume name
#
# ORDER MATTERS where two old names feed one new volume: the NEWEST name comes first. A
# deployment that already migrated once has both, and the newer one holds the live data;
# the older one is only the rollback copy the first migration left behind, and must never be
# what gets copied. (A volume that already has data is never overwritten, so whichever pair
# runs first wins.)
VOLUMES=(
  "kids-data:kids-tada-backend-data"
  "pronote-data:kids-tada-school-pronote-data"
  "kids-tada-classify-data:kids-tada-scanner-classifier-data"
  "classify-data:kids-tada-scanner-classifier-data"
)

usage() {
  sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'
}

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --yes|-y) ASSUME_YES=1 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown option: $arg (see --help)" >&2; exit 64 ;;
  esac
done

say() { printf '%s\n' "$*"; }
step() { printf '\n== %s\n' "$*"; }

# Runs a command that CHANGES something, or just says what it would run.
change() {
  if [ "$DRY_RUN" -eq 1 ]; then
    say "   [dry-run] $*"
  else
    "$@"
  fi
}

if ! $DOCKER info >/dev/null 2>&1; then
  say "Cannot talk to Docker. On a Synology, run this with sudo: sudo $0 $*" >&2
  exit 1
fi

container_exists() { $DOCKER inspect "$1" >/dev/null 2>&1; }
volume_exists() { $DOCKER volume ls --format '{{.Name}}' | grep -Fxq "$1"; }

# The real name of an old volume: the bare name, or Compose's "<project>_<name>".
# Prints nothing if there is none; exits the script if there is more than one.
find_old_volume() {
  local key="$1" matches
  matches="$($DOCKER volume ls --format '{{.Name}}' | grep -E "^(.+_)?${key}\$" || true)"
  if [ "$(printf '%s' "$matches" | grep -c .)" -gt 1 ]; then
    say "More than one volume looks like '$key' — refusing to guess which is yours:" >&2
    printf '  %s\n' $matches >&2
    say "Remove or rename the ones that are not this deployment's, then run again." >&2
    exit 2
  fi
  printf '%s' "$matches"
}

volume_is_empty() {
  $DOCKER run --rm -v "$1":/v alpine sh -c 'test -z "$(ls -A /v)"'
}

# One checksum for a whole volume's files, independent of copy order.
volume_checksum() {
  $DOCKER run --rm -v "$1":/v:ro alpine sh -c 'cd /v && find . -type f -exec md5sum {} + | sort -k2 | md5sum'
}

# -- 1. the old containers ------------------------------------------------------------

step "Old containers"
to_remove=()
for name in "${OLD_CONTAINERS[@]}"; do
  if container_exists "$name"; then
    to_remove+=("$name")
    say "   found: $name"
  fi
done
if [ "${#to_remove[@]}" -eq 0 ]; then
  say "   none — nothing to stop"
elif [ "$DRY_RUN" -eq 0 ] && [ "$ASSUME_YES" -eq 0 ]; then
  say ""
  say "This will STOP and REMOVE the containers above (their data volumes are kept)."
  printf 'Continue? [y/N] '
  read -r answer || answer=""
  answer="${answer%$'\r'}"  # a terminal or pipe that sends CRLF must not turn "y" into "no"
  case "$answer" in
    y|Y|yes|YES) ;;
    *) say "Aborted; nothing was changed."; exit 1 ;;
  esac
fi
for name in "${to_remove[@]+"${to_remove[@]}"}"; do
  change $DOCKER stop -t 30 "$name" >/dev/null
  change $DOCKER rm "$name" >/dev/null
  say "   removed: $name"
done

# -- 2 & 3. the volumes ---------------------------------------------------------------

migrated=()
old_names=()
for pair in "${VOLUMES[@]}"; do
  old_key="${pair%%:*}"
  new="${pair##*:}"
  step "Volume: $old_key -> $new"

  old="$(find_old_volume "$old_key")"
  if [ -z "$old" ]; then
    say "   no old '$old_key' volume — that feature was never used here; skipping"
    continue
  fi
  say "   old volume: $old"

  if volume_exists "$new" && ! volume_is_empty "$new"; then
    case " ${migrated[*]:-} " in
      *" $new "*) say "   $new was just filled from a newer volume — this older one is not used" ;;
      *) say "   $new already has data — leaving it exactly as it is (not overwriting)" ;;
    esac
    continue
  fi

  change $DOCKER volume create "$new" >/dev/null
  say "   copying..."
  change $DOCKER run --rm -v "$old":/from:ro -v "$new":/to alpine sh -c 'cp -a /from/. /to/'

  if [ "$DRY_RUN" -eq 1 ]; then
    say "   [dry-run] would verify the copy by checksum"
    continue
  fi
  before="$(volume_checksum "$old")"
  after="$(volume_checksum "$new")"
  if [ "$before" != "$after" ]; then
    say "   VERIFICATION FAILED: '$new' does not match '$old'." >&2
    say "   Nothing has been deleted. Your original data is intact in '$old'." >&2
    exit 3
  fi
  say "   verified: identical (checksum $before)"
  migrated+=("$new")
  old_names+=("$old")
done

# -- next steps -----------------------------------------------------------------------

step "Done"
if [ "$DRY_RUN" -eq 1 ]; then
  say "That was a dry run: nothing was stopped, created or copied."
  exit 0
fi
say "Migrated: ${migrated[*]:-nothing (already up to date)}"
say ""
say "Next:"
say "  sudo docker compose pull && sudo docker compose up -d"
say "  curl http://localhost:8000/config       # then check a known task/coin balance survived"
say ""
if [ "${#old_names[@]}" -gt 0 ]; then
  say "Only AFTER you have checked everything works, you may delete the old volumes:"
  for name in "${old_names[@]}"; do
    say "  sudo docker volume rm $name"
  done
  say "(This script never does that for you.)"
fi
