#!/bin/sh
# Reads back a password, key or token that Kids-TaDa keeps, to find out why a connection fails.
# Run it ON THE NAS, in the deployment directory, as an administrator:
#
#   sudo sh scripts/show-secrets.sh            # what is kept, and whether it can still be opened
#   sudo sh scripts/show-secrets.sh pronote    # shows its values on this screen
#
# Names: giphy google pronote schulmanager familylink steam familysafety onedrive
#
# Admin never shows a secret again once it has it, for security: anybody on your Wi-Fi can open Admin.
# This is the only way back (ADR-0080). Never paste what it shows in a chat or a GitHub issue.
set -eu

what=${1:-}
case "$what" in
  ''|giphy|google|pronote|schulmanager|familylink|steam|familysafety|onedrive) ;;
  *) echo "Unknown: $what. Names: giphy google pronote schulmanager familylink steam familysafety onedrive"; exit 2 ;;
esac

running() { docker ps --format '{{.Names}}' | grep -qx "$1"; }

# read_back <name> <container> <arguments when its values are asked for>
read_back() {
  [ -z "$what" ] || [ "$what" = "$1" ] || return 0
  if ! running "$2"; then
    # Listing: only what runs. Asked for by name: say why there is nothing.
    [ -z "$what" ] || echo "$1: the container $2 is not running."
    return 0
  fi
  if [ -z "$what" ]; then
    # The backend lists giphy and google together.
    [ "$1" = google ] || docker exec "$2" python -m app.show_secret
  else
    docker exec "$2" python -m app.show_secret "$3"
  fi
}

read_back giphy        kids-tada-backend             giphy
read_back google       kids-tada-backend             google
read_back pronote      kids-tada-school-pronote      --show
read_back schulmanager kids-tada-school-schulmanager --show
read_back familylink   kids-tada-familylink          --show
read_back steam        kids-tada-steam               --show
read_back familysafety kids-tada-familysafety        --show

if [ -z "$what" ] || [ "$what" = onedrive ]; then
  for c in $(docker ps --format '{{.Names}}' | grep '^kids-tada-storage-onedrive-' || true); do
    if ! docker exec "$c" test -s /onedrive/conf/refresh_token; then
      echo "onedrive: $c: nothing kept"
    elif [ -z "$what" ]; then
      echo "onedrive: $c: kept, not encrypted"
    else
      echo "onedrive: $c:"; docker exec "$c" cat /onedrive/conf/refresh_token; echo
    fi
  done
fi

if [ -n "$what" ]; then
  echo
  echo "These values open an account: close this window when you are done, and send them to nobody."
fi
