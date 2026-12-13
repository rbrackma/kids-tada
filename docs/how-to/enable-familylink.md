# Enable the Family Link module

Family Link automation is **optional** and off by default. Switching it on means
running one extra container, giving it a Google session cookie, and (separately) telling
the backend to actually call it — all three steps below. Once all three are done, tapping
a screen-time reward on the kiosk grants it for real in Family Link, with no parent step
in between.

Related reading:

- [ADR-0046](../adr/0046-screen-time-rewards-and-family-link.md) — why this exists, the
  spike results, and what's still open
- [Family Link write spike runbook](../spikes/familylink-write-spike.md) — how the
  endpoints this module calls were confirmed to work
- [Add an extra child](add-an-extra-child.md) — the `CHILD_N_*` blocks
  `FAMILYLINK_CHILD_N_ID` must line up with

---

## What "automatic" actually means here

Claiming a reward on the kiosk **always** works the same way it did before this module
existed: it lands in Admin's manual "à accorder" list first. With this module configured
*and* `FAMILYLINK_PROVIDER_URL` set on the backend (step 5 below), the backend then also
tries to grant it for real, immediately — and only on success does it mark the reward
granted right away, skipping the manual step. **A failed attempt for any reason** (cookie
expired, module down, Google rejects the call) **never blocks or undoes the claim** — the
reward simply stays in the manual list, exactly as if this module didn't exist (ADR-0046:
"the child is never denied a reward because Google changed something").

So: no `FAMILYLINK_PROVIDER_URL` on the backend = this module can still be called
directly (`curl`) but claiming on the kiosk never reaches it. Set it, and claiming does.

**This is an unofficial, reverse-engineered API.** Google can change or break it
without notice — see the disclaimer at the top of ADR-0046.

---

## Before you start

You need a Google account that **manages** the children in Family Link (the account
you use in the Family Link app), and two pieces of information this section walks you
through getting: each child's **Family Link person id**, and the **Family Link device
id** of each device a reward can target.

**Follow these steps exactly, in order.** Copying cookies by eye from DevTools (Network
tab, or the Application → Cookies table) is *not* reliable — it's easy to miss one, or
to grab a regional-TLD domain's value (`.google.fr`) instead of the real `.google.com`
one, and the resulting session gets silently rejected. The method below reads cookies
straight from a live, signed-in browser instead, which is what actually works.

> ⚠️ **A headless/automated browser login was tried and rejected.** Google blocks
> WebDriver-controlled sign-ins outright ("This browser or app may not be secure"). The
> steps below never automate the sign-in itself — only a cookie export *after* you've
> signed in by hand — so that block never triggers.

### Step A — Install the one-time tooling

Only needed for the cookie export below, not for running the module itself:

```bash
pip install playwright
playwright install chromium
```

### Step B — Sign in to Google, in a browser *you* start

Close every Edge window first — if Edge is already running, a new window silently
ignores the flag below instead of opening with it.

```bash
& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --remote-debugging-port=9222 --user-data-dir="$env:TEMP\edge-familylink-debug"
```

A fresh Edge window opens (its own temporary profile, not your normal one). Sign in to
<https://familylink.google.com> in it, normally, by hand — 2FA included if asked.

### Step C — Export the cookies from that live session

From the repo root, with that Edge window still open and signed in:

```bash
python3 scripts/export_live_cookies.py
```

This writes `scripts/live_cookies.txt` by reading the cookies straight out of the
browser you just signed in with (over the Chrome DevTools Protocol, port `9222` from
step B) — never by copy-pasting.

### Step D — Get each child's person id and device ids

```bash
python3 scripts/familylink_list.py scripts/live_cookies.txt
```

Its output lists each supervised child with their Family Link person id, and each of
their devices with its own device id — this is where `FAMILYLINK_CHILD_N_PERSON_ID` and
the device ids for `FAMILYLINK_CHILD_N_DEVICES` (step 1 below) come from.

**Keep `scripts/live_cookies.txt`** — its contents are also exactly what you paste as
the module's own cookie in step 3 below. Delete it once that's done
(`rm scripts/live_cookies.txt`); treat it like a password until then, since it opens the
whole Google account.

---

## 1. Configure

All of it lives in `.env` (see `.env.example`'s "Family Link module" section).

```bash
# One block per child who has a Family Link account.
FAMILYLINK_CHILD_1_ID=child1                        # must match the existing CHILD_1_ID
FAMILYLINK_CHILD_1_PERSON_ID=<their Family Link person id>
# "label:device id" pairs, comma-separated. The label is whatever a parent types
# into a ScreenTimeRule's "device" field in Admin (step 1) -- e.g. "Tablette".
FAMILYLINK_CHILD_1_DEVICES=Tablette:<device id>,Portable:<device id>
# Same idea for app rewards: ScreenTimeRule.app is a free-text label (e.g.
# "Minecraft"), resolved here to the real Android package name.
FAMILYLINK_CHILD_1_APPS=Minecraft:com.mojang.minecraftpe

FAMILYLINK_TIMEZONE=Europe/Paris
```

> ⚠️ **`FAMILYLINK_CHILD_N_ID` must match the existing `CHILD_N_ID`.** That is the only
> thing joining a Family Link account to a kiosk child.

Nothing here is the Google cookie itself — that's step 3, either pasted through the
module's own endpoint or (with a noted security trade-off, flagged for review by end of
2026) seeded once from `.env`. Either way it ends up stored only on this module's own
volume (ADR-0046: "the backend never holds the Google cookies. Only this module does").

---

## 2. Start it

```bash
sudo docker compose --profile familylink build kids-tada-familylink
sudo docker compose --profile familylink up -d
```

Add `familylink` to `COMPOSE_PROFILES` in `.env` so it keeps starting on reboot /
`docker compose up -d` without repeating `--profile` each time.

This brings up `kids-tada-familylink` (port `8004`, volume
`kids-tada-familylink-data`). It starts with no cookie and no children until you've
done steps 1 and 3 — `GET /health` reports `"cookie_valid": null` until then, which is
expected, not an error.

---

## 3. Give it a cookie

Two ways to do this — pick whichever fits. Both end with the exact same file on the
module's volume; neither is more "real" than the other.

### Option A — `.env` (easier first setup, a real security trade-off)

> ⚠️ **Review by end of 2026.** This puts a live Google session cookie in a file shared
> with every other container that mounts `.env`, instead of only on this module's own
> volume — a weaker posture than ADR-0046's original design. Added at the household's
> own request, for a smoother first run. Revisit whether it's still worth keeping once
> first-setup friction isn't the concern anymore.

Paste the contents of `scripts/live_cookies.txt` (step C above) as one `.env` value --
**an inline value, not a file path.** It's one long line, often 1000+ characters, since
every one of these cookies is needed (fake values shown; see `.env.example` for the
full shape):

```bash
FAMILYLINK_INITIAL_COOKIE=SID=g.a000AbCd...; HSID=AbCdEf...; SSID=AbCdEf...; APISID=AbCdEf...; SAPISID=AbCdEf...; __Secure-1PAPISID=AbCdEf...; __Secure-1PSID=g.a000AbCd...; __Secure-3PAPISID=AbCdEf...; __Secure-3PSID=g.a000AbCd...; NID=AbCdEfGhIjKl...; SIDCC=AbCdEf...
```

This only takes effect on the module's **very first start with no cookie file yet** —
once it has one (from this or from Option B), restarting never overwrites it, so a
later refresh always needs Option B regardless of what's still sitting in `.env`.
Restart (or first-start) the module, then delete the file:

```bash
sudo docker compose up -d kids-tada-familylink
rm scripts/live_cookies.txt
```

### Option B — `POST /admin/cookie` (how a refresh always works, whichever you chose above)

```bash
python3 -c "
import json, pathlib, urllib.request
cookie = pathlib.Path('scripts/live_cookies.txt').read_text(encoding='utf-8')
req = urllib.request.Request(
    'http://localhost:8004/admin/cookie',
    data=json.dumps({'cookie': cookie}).encode(),
    headers={'Content-Type': 'application/json'},
    method='POST',
)
print(urllib.request.urlopen(req).read().decode())
"
```

(A plain `curl -d` would need the cookie text hand-wrapped into JSON first, which risks
mangling it — this reads the file and does that wrapping for you.) Then delete the file:

```bash
rm scripts/live_cookies.txt
```

**Either way, never paste the cookie into a chat, or leave it sitting in a file in this
repo longer than it takes to use it** — it opens the whole Google account, exactly like
`scripts/familylink_list.py`'s own warning.

---

## 4. Check it worked

```bash
curl http://localhost:8004/health
# {"status":"ok","provider":"familylink","children":1,"cookie_valid":true}

curl http://localhost:8004/admin/status
```

`cookie_valid: false` means the cookie expired or was never valid — Admin's module
status panel (ADR-0043) shows the same thing as a warning once this container is
running, with no extra configuration: "Connexion Family Link expirée : collez de
nouveaux cookies."

Try an actual grant (this **does** write to the real account — pick a low-stakes app
or device you can verify, same caution as the spike):

```bash
curl -X POST http://localhost:8004/grant \
  -H "Content-Type: application/json" \
  -d '{"reward_id": "test-1", "child": "child1", "device": "Tablette", "app": "Minecraft", "minutes": 10}'
```

A repeat with the same `reward_id` is a no-op, not a second grant.

---

## 5. Tell the backend to use it

Everything above makes the module itself work; this is the step that actually connects
it to the kiosk. In `.env`, next to the backend's own settings (see `.env.example`'s
"Family Link automatic grant" section):

```bash
FAMILYLINK_PROVIDER_URL=anything-non-empty
```

In the compose stack the exact text doesn't matter — compose substitutes the real
in-network address (`http://kids-tada-familylink:8004`) for you, the same way
`DOCUMENTS_PROVIDER_URL` already works for the document classifier. Then restart the
backend so it picks up the change:

```bash
sudo docker compose up -d kids-tada-backend
```

**That's it** — the next reward a child claims on the kiosk is granted for real,
immediately, with no parent step in between, as long as the module stays healthy
(`GET /health` → `cookie_valid: true`). Leave `FAMILYLINK_PROVIDER_URL` empty (the
default) to keep ADR-0046 step 1's original, fully manual behaviour even with the
module installed and configured — useful while you're still testing it with the `curl`
calls in step 4 above, before trusting it with a real claim.

---

## 6. Manage the daily limits from Admin

Admin → Principal → Incitations → **📱 Temps d'écran Family Link** shows, for each child with a
`FAMILYLINK_CHILD_N_*` block, the same weekly schedule as the Family Link app:

- **Limite quotidienne**: the daily limit on/off switch.
- **One line per weekday**, Monday first:
  - the minutes allowed that day, editable; **0 min** means the child only uses the time they earn;
  - the **bedtime** (🌙 coucher, from → to), editable in 15-minute steps;
  - the **school time** (🏫 école), shown only: change it in the Family Link app.

**Enregistrer dans Family Link** writes only the days you changed. It then re-reads the schedule
(at once, then 3 and 5 seconds later), because Google can answer "OK" to a write that did
nothing. Only a change that shows in that re-read is reported as saved.

**If the connection to Google is broken** (for example an expired cookie), the screen shows the
**last schedule it synced, with its date**, read-only, and says why. It updates again once
the cookie is renewed (step 3).

Family Link's weekly limit applies to the **child**, on all their supervised devices: there is
no device to pick.

---

## Renew the cookie (when it expires)

The kiosk's **⚙️** turns orange with **📱⚠️**, and Admin says *Connexion Family Link expirée*.
Renewing takes about 2 minutes, **on the Windows PC**, in PowerShell, from the repo folder:

1. Close every Edge window, then start one for the export:
   ```powershell
   & "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --remote-debugging-port=9222 --user-data-dir="$env:TEMP\edge-familylink-debug"
   ```
2. In that window, sign in at <https://familylink.google.com> with the parent account.
3. Export the cookie (writes `scripts\live_cookies.txt`):
   ```powershell
   python scripts/export_live_cookies.py
   ```
4. Send it to the NAS (replace `<nas-ip>`); it prints `{"status":"saved"}`:
   ```powershell
   python -c "import json,pathlib,urllib.request; c=pathlib.Path('scripts/live_cookies.txt').read_text(encoding='utf-8'); r=urllib.request.Request('http://<nas-ip>:8004/admin/cookie', data=json.dumps({'cookie': c}).encode(), headers={'Content-Type': 'application/json'}, method='POST'); print(urllib.request.urlopen(r).read().decode())"
   ```
5. Delete the file, which opens the whole Google account:
   ```powershell
   Remove-Item scripts\live_cookies.txt
   ```
6. **Close that Edge window** (don't sign out). From now on the module refreshes the Google
   session itself every 10 minutes ([ADR-0052](../adr/0052-familylink-session-kept-alive.md));
   a browser still open on the same session would compete with it.

To see how long a cookie lasts: Admin → Incitations → Family Link → **🕘 Session Google**
(the session journal, [ADR-0052](../adr/0052-familylink-session-kept-alive.md)) — each
session's age, how many times Google *really* renewed it (a new `__Secure-1PSIDTS`), and
what happened before it ended.

### Renew with Firefox instead (try this first)

A session exported from Edge died about 2 hours after the paste on the NAS (December 2026):
Google answered every refresh with `SIDCC` cookies only and never a new `__Secure-1PSIDTS`,
which is what a session tied to the PC's browser looks like. Firefox doesn't tie Google's
session to the PC, so its export should be refreshable. The journal will say whether it is.

1. In Firefox, open a **private window** (Ctrl+Shift+P) and sign in at
   <https://familylink.google.com> with the parent account.
2. Press F12 → **Network** tab, then reload the page (F5). Click the first request to
   `familylink.google.com` → **Headers** → **Request Headers** → right-click **Cookie** →
   **Copy Value**.
3. In PowerShell, from the repo folder, save it and send it (step 4 above):
   ```powershell
   Get-Clipboard | Set-Content -Encoding utf8 scripts\live_cookies.txt
   ```
   then the `python -c …` command of step 4, then delete the file (step 5).
4. **Close the private window** without signing out: Firefox forgets the session, Google
   keeps it, and only the module uses it from then on.

In Admin, the next day: if the journal shows *vraiment renouvelée* above 0 and the
session still alive, Firefox is the way; if not, its 💡 hint says what it saw.

The kiosk's ⚙️ goes back to normal within a few minutes. It can't be done from a phone:
Google's cookies can only be exported from a desktop browser. The kiosk only points here.

## Troubleshooting

| Symptom | Cause |
|---|---|
| `/health` says `"cookie_valid": null` | No cookie pasted yet — do step 3. |
| `/health` says `"cookie_valid": false` | The cookie expired or was invalid to begin with. Sign in again and paste a fresh one (step 3). How long a cookie survives in practice is still an open question (ADR-0046 Q4) — expect to repeat this every few weeks to months. |
| `POST /grant` returns **422** | `child`, `device` or `app` doesn't match a configured `FAMILYLINK_CHILD_N_*` block — check the id/label spelling against `.env`. |
| `POST /grant` returns **502** | Either the cookie is expired (see above) or the Family Link API itself rejected the call — check the container's logs (`docker compose logs kids-tada-familylink`). |
| An app reward's limit **wasn't restored at midnight** | Check the logs for a restore failure; it retries every `FAMILYLINK_RESTORE_CHECK_SECONDS` (default 15 min) and once more on the next container start, so a transient failure recovers on its own. |
| Admin's module card never appears | `familylink` isn't in `COMPOSE_PROFILES`, or the container isn't running — `docker compose ps`. |
| Claiming a reward on the kiosk never auto-grants, even though `curl POST /grant` works fine | `FAMILYLINK_PROVIDER_URL` isn't set on the backend (step 5), or the backend hasn't been restarted since it was. |
| A reward auto-granted even though you expected it to stay manual | `FAMILYLINK_PROVIDER_URL` is set — leave it empty to keep every reward fully manual while still being able to test the module directly. |

Nothing here can affect the kiosk's chores or coins — this module is entirely separate,
and a failed or skipped grant always falls back to Admin's manual list rather than
blocking or losing anything.
