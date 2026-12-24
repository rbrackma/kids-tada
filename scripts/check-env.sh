#!/bin/sh
# Which lines of .env can go? Almost everything moved to Admin (ADR-0078).
# Run it ON THE NAS, in the deployment directory, as an administrator:
#
#   sudo sh scripts/check-env.sh            # only looks: names, never values
#   sudo sh scripts/check-env.sh --clean    # asks, keeps a copy, then takes out the lines that can go
#
# Kids-TaDa reads none of the old lines. One « can go » when the child or account it is about is
# in the database, so nothing is lost with it, or when it only says what happens without it.
set -eu

FILE=.env
BACKUP=.env.before-cleanup
CLEAN=0
case "${1:-}" in
  "") ;;
  --clean) CLEAN=1 ;;
  *) echo "Usage: sudo sh scripts/check-env.sh [--clean]" >&2; exit 2 ;;
esac
[ -f "$FILE" ] || { echo "No .env here. Go to the Kids-TaDa folder first." >&2; exit 1; }
docker info > /dev/null 2>&1 || { echo "Docker doesn't answer. Run it with sudo, on the NAS." >&2; exit 1; }

# Asks a container whether every child the old lines are about is in its own database. Reads the
# file itself. $1: container  $2: start of the lines  $3: what makes a block complete  $4: table
copied() {
  docker exec "$1" python -c '
import re, sys
from dotenv import dotenv_values
from app import models
from app.core.config import ENV_FILE
from app.db.session import SessionLocal
start, needed, table = sys.argv[1:]
env = dotenv_values(ENV_FILE)
db = SessionLocal()
for key, child in env.items():
    if re.fullmatch(start + r"\d+_ID", key) and env.get(key[:-2] + needed):
        assert db.get(getattr(models, table), child)
' "$2" "$3" "$4" > /dev/null 2>&1 && echo yes || echo no
}

names=$(sed -n 's/^[[:space:]]*\([A-Za-z_][A-Za-z0-9_]*\)[[:space:]]*=.*/\1/p' "$FILE")
has() { printf '%s\n' "$names" | grep -q "$1"; }

onedrive=no
if has '^STORAGE_CHILD' || grep -q '^[[:space:]]*COMPOSE_FILE[[:space:]]*=.*storage' "$FILE"; then onedrive=yes; fi

household=$(copied kids-tada-backend CHILD_ ID HouseholdChild)
pronote=yes; schulmanager=yes; steam=yes; familylink=yes; familysafety=yes
if has '^PRONOTE_CHILD_'; then pronote=$(copied kids-tada-school-pronote PRONOTE_CHILD_ EDUCONNECT_PASSWORD SchoolLogin); fi
if has '^SCHULMANAGER_CHILD_'; then schulmanager=$(copied kids-tada-school-schulmanager SCHULMANAGER_CHILD_ PASSWORD SchoolLogin); fi
if has '^STEAM_CHILD_'; then steam=$(copied kids-tada-steam STEAM_CHILD_ STEAMID ChildLink); fi
if has '^FAMILYLINK_CHILD_'; then familylink=$(copied kids-tada-familylink FAMILYLINK_CHILD_ PERSON_ID ChildLink); fi
if has '^FAMILYSAFETY_CHILD_'; then familysafety=$(copied kids-tada-familysafety FAMILYSAFETY_CHILD_ MEMBER_ID ChildLink); fi

# Is the value the one used without the line?  $1: name  $2: that value, as a pattern
usual() { grep -qE "^[[:space:]]*$1[[:space:]]*=[[:space:]]*['\"]?$2['\"]?[[:space:]]*\$" "$FILE"; }

go=""; keep=""; wait=""; unknown=""
sort_by() { # $1: copied or not   $2: the name
  if [ "$1" = yes ]; then go="$go $2"; else wait="$wait $2"; fi
}
for name in $names; do
  case "$name" in
    CHILD_DELETION_ONLY_ON_NAS) keep="$keep $name" ;;
    CHILD_[0-9]*_GIF_KEYWORDS|CHILD_[0-9]*_GIPHY_KEYWORDS|CHILD_[0-9]*_CREDENTIALS_FILE) go="$go $name" ;;
    CHILD_[0-9]*_*|COIN_MODE|DEFAULT_COIN_VALUE|HOMEWORK_COIN_VALUE|GRADE_COIN_VALUE|DOCUMENT_FILING_COINS) sort_by "$household" "$name" ;;
    HOMEWORK_BASE_HORIZON_DAYS|HOMEWORK_MAX_EXTRA_DAYS) sort_by "$household" "$name" ;;
    SCHOOL_MODULE_URL|HOMEWORK_PROVIDER_URL) sort_by "$household" "$name" ;;
    # COMPOSE_PROFILES starts a module and connects it. Without that line, the address still counts.
    DOCUMENTS_PROVIDER_URL|FAMILYLINK_PROVIDER_URL|STEAM_PROVIDER_URL|FAMILYSAFETY_PROVIDER_URL)
      if has '^COMPOSE_PROFILES$'; then go="$go $name"; else keep="$keep $name"; fi ;;
    PRONOTE_CHILD_*) sort_by "$pronote" "$name" ;;
    SCHULMANAGER_CHILD_*) sort_by "$schulmanager" "$name" ;;
    STEAM_CHILD_*) sort_by "$steam" "$name" ;;
    FAMILYLINK_CHILD_*) sort_by "$familylink" "$name" ;;
    FAMILYSAFETY_CHILD_*) sort_by "$familysafety" "$name" ;;
    # Nothing reads these any more.
    GIPHY_*|GIF_*|GTASKS_*|HOMEWORK_AHEAD_BONUS_COINS|SCREEN_SLEEP_AFTER_SECONDS|REPO_BASE_URL|FAMILYLINK_INITIAL_COOKIE) go="$go $name" ;;
    TIMEZONE) if usual "$name" Europe/Paris; then go="$go $name"; else keep="$keep $name"; fi ;;
    DEMO_MODE) if usual "$name" "(false|0)"; then go="$go $name"; else keep="$keep $name"; fi ;;
    DATABASE_URL) if usual "$name" "sqlite:///\./data/kids-tasks\.db"; then go="$go $name"; else keep="$keep $name"; fi ;;
    COMPOSE_*|MEMORY_SAMPLE_SECONDS|SECRETS_DIR|KIDS_TADA_*) keep="$keep $name" ;;
    SCAN_*|CLASSIFY_*|STORAGE_*|PRONOTE_*|SCHULMANAGER_*|STEAM_*|FAMILYLINK_*|FAMILYSAFETY_*) keep="$keep $name" ;;
    *) unknown="$unknown $name" ;;
  esac
done

show() { # $1: title   $2: names
  [ -n "$2" ] || return 0
  printf '\n%s\n' "$1"
  for n in $2; do echo "  $n"; done
}
if [ "$onedrive" = yes ] && ! has '^STORAGE_CHILD1_FOLDER$'; then
  show "MISSING: OneDrive needs it, the child's name exactly as in Admin. Add it to .env" "STORAGE_CHILD1_FOLDER"
fi
show "KEEP: Docker or a module needs them" "$keep"
show "CAN GO: in Admin now, no longer used, or what Kids-TaDa does without it" "$go"
show "NOT YET: not found in Admin. Set it there first, or start its container" "$wait"
show "NOT KNOWN to Kids-TaDa: yours to decide" "$unknown"
echo

if [ -z "$go" ]; then echo "Nothing to take out."; exit 0; fi
if [ "$CLEAN" -eq 0 ]; then
  echo "Nothing was changed. To take out what can go:  sudo sh scripts/check-env.sh --clean"
  exit 0
fi

if [ -e "$BACKUP" ]; then echo "$BACKUP is already there. Move or delete it first." >&2; exit 1; fi
printf 'Take out the lines under CAN GO? A copy stays in %s. [y/N] ' "$BACKUP"
read -r answer || answer=""
case "$answer" in y|Y|yes|o|O|oui) ;; *) echo "Nothing was changed."; exit 0 ;; esac

(umask 077; cp "$FILE" "$BACKUP")
# Written into the same file, not replaced by another: containers have this one mounted.
awk -v names="$go" '
  BEGIN { count = split(names, list, " "); for (i = 1; i <= count; i++) gone[list[i]] = 1 }
  { name = $0; sub(/^[ \t]*/, "", name); sub(/[ \t]*=.*/, "", name); if (!(name in gone)) print }
' "$BACKUP" > "$FILE"
echo "Done. Now run:  sudo docker compose up -d"
echo "Look at Admin. When everything is there, delete the copy, which still holds old passwords:"
echo "  sudo rm $BACKUP"
