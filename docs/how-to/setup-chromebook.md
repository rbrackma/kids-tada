# How-To: Set Up on a Chromebook

The Chromebook is used only as a **kiosk display** — it runs Chrome and shows the screen app full-screen.
The backend and frontend build live on another always-on machine on your LAN (NAS, Raspberry Pi, Mac, etc.).
**No Linux (Crostini) is required on the Chromebook.**

> **If your Chromebook does support Linux (Crostini)** and you want everything self-contained on it, see
> [Option B — All-in-one with Linux](#option-b--all-in-one-with-linux-crostini) at the bottom.

---

## Option A — Chromebook as thin client (recommended, no Linux needed)

### A1. Run the backend on another LAN machine

Pick any always-on machine: Synology NAS, Raspberry Pi, Mac, Windows PC.

- **NAS:** follow [deploy-on-synology-nas.md](deploy-on-synology-nas.md) — exposes the backend on your LAN.
- **Mac / Linux PC:** `cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000`
- **Raspberry Pi:** same as Mac/Linux above (Python 3.11+ required).

Note the machine's LAN IP address (e.g. `192.168.1.42`).

### A2. Build and serve the frontend on the same machine

```bash
# On the backend machine (not the Chromebook)
cd frontend
pnpm install

# Point the screen app at your backend IP
echo "VITE_API_URL=http://192.168.1.42:8000" > apps/screen/.env.local

pnpm --filter screen build          # outputs to apps/screen/dist/
cd apps/screen
npx serve dist -l 12345 -s           # serves at http://192.168.1.42:12345
```

> Alternatively, mount `apps/screen/dist/` as a static site in your NAS web server or
> use `python3 -m http.server 12345` inside the `dist/` folder.

### A3. Open Chrome on the Chromebook

1. Open Chrome (already installed — no setup needed).
2. Navigate to `http://192.168.1.42:12345` (use your machine's actual IP).
3. Press the **full-screen key** (top-row ⬜ key, or **F4** on some models) to go full-screen.

That's it. The Chromebook is now a kiosk.

### A4. Make it survive reboots

**Pin the URL as a Chrome app:**

1. Navigate to `http://192.168.1.42:12345` in Chrome.
2. Click the **⋮ menu → Save and share → Create shortcut**.
3. Tick **Open as window**, click Create.
4. Right-click the new app in the launcher → **Pin to Shelf**.
5. In Chrome's Settings → On startup → **Open a specific page** → add the URL.

**Auto full-screen on open:**  
ChromeOS doesn't support `--kiosk` without management, but you can work around it:

- Open the app → press full-screen key → ChromeOS remembers the window state per app.

---

## Option B — All-in-one with Linux (Crostini)

> Only available on Chromebooks that support Linux (Settings → Developers → Linux development environment).
> Older or ARM-only models may not have this option.

### B1. Enable Linux and install dependencies

1. **Settings → Advanced → Developers → Linux development environment → Turn on**
2. Open the **Terminal** app.

```bash
sudo apt update && sudo apt install -y git python3-venv python3-pip curl
curl -fsSL https://deb.nodesource.com/setup_26.x | sudo bash -
sudo apt install -y nodejs
npm install -g pnpm
```

### B2. Clone, configure, and run

```bash
git clone https://github.com/rbrackma/kids-tada.git ~/kids-tada
cd ~/kids-tada
cp .env.example .env
# The file works as it is: the children go in Admin → Système → 👧 Enfants, once it runs.

# Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --host 0.0.0.0 --port 8000 &

# Frontend
cd ../frontend
pnpm install && pnpm --filter screen build
cd apps/screen && npx serve dist -l 12345 &
```

Copy `google-api-credentials.json` and `google-api-token.json` from your dev machine:

```bash
scp google-api-credentials.json google-api-token.json <chromebook-ip>:~/kids-tada/
```

### B3. Open Chrome in full-screen

Navigate to `http://localhost:12345` and press the full-screen key.

**Auto-start on login** — add to `~/.bashrc` or create a cron `@reboot` entry:

```bash
#!/bin/bash
cd ~/kids-tada
source backend/.venv/bin/activate
uvicorn backend/app/main:app --host 0.0.0.0 --port 8000 &
sleep 3
npx serve frontend/apps/screen/dist -l 12345 -s &
```

---

## PIR Sensor Note

The HC-SR501 requires GPIO — not available on Chromebooks. Screen-wake on motion is future work (webcam-based detection). See `hardware/README.md`.

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Screen shows blank / can't connect | Confirm backend machine is on LAN, IP is correct, port 8000 is not firewalled |
| Coin count or tasks don't update | Hard-reload with **Ctrl+Shift+R** on the Chromebook |
| Full-screen exits on tap | Use the full-screen key again; consider a managed ChromeOS kiosk policy for permanent full-screen |
| Option B: Linux container not starting | **Settings → Linux → Shut down Linux** then reopen Terminal |
| Option B: `pnpm: command not found` | `npm install -g pnpm` |
| Token expired | Re-run OAuth flow on a machine with a browser, copy new `google-api-token.json` to the backend machine |

2. Follow the setup wizard (creates a Debian 12 container).
3. Open the **Terminal** app (pin it to the shelf for easy access).

---

