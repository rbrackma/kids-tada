#!/usr/bin/env bash
# Configures Chromium kiosk mode autostart for the child task screen.
set -euo pipefail

SCREEN_URL="${SCREEN_URL:-http://localhost:5173}"
AUTOSTART_DIR="$HOME/.config/lxsession/LXDE-pi"

mkdir -p "$AUTOSTART_DIR"

cat > "$AUTOSTART_DIR/autostart" <<EOF
@xset s off
@xset -dpms
@xset s noblank
@chromium-browser --noerrdialogs --disable-infobars --kiosk --app=${SCREEN_URL}
EOF

echo "Kiosk autostart configured for: ${SCREEN_URL}"
echo "Reboot to apply."
