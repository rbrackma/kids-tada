#!/bin/sh
# Takes a child off the screens, when Admin may not (CHILD_DELETION_ONLY_ON_NAS=true in .env).
# Run it ON THE NAS, in the deployment directory, as an administrator:
#
#   sudo sh scripts/remove-child.sh            # the children, with their ids
#   sudo sh scripts/remove-child.sh child1     # asks for the name, removes the child, restarts the backend
#
# Nothing is erased: Admin, Système, Enfants, « Enfants retirés » brings the child back with their coins.
set -eu

if [ $# -eq 0 ]; then
  exec docker exec kids-tada-backend python -m app.remove_child
fi
docker exec -i kids-tada-backend python -u -m app.remove_child "$1"
# The running backend has the children in memory. The kiosk comes back by itself.
docker restart kids-tada-backend > /dev/null
echo "Kids-TaDa restarted. The kiosk follows within a minute."
