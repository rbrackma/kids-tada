# Enable the Family Link module

Family Link automation is **optional** and off by default. Three things to do: start one extra container, give it a
Google session, and say in Admin which account is whose. After that, tapping a screen-time reward on the kiosk grants
it for real in Family Link, with no parent step in between.

Related reading:

- [ADR-0046](../adr/0046-screen-time-rewards-and-family-link.md) — why this exists, the
  spike results, and what's still open
- [Family Link write spike runbook](../spikes/familylink-write-spike.md) — how the
  endpoints this module calls were confirmed to work
- [Add an extra child](add-an-extra-child.md)

---

## What "automatic" actually means here

Claiming a reward on the kiosk **always** works the same way it did before this module
existed: it lands in Admin's manual "à accorder" list first. With this module on, the backend then also
tries to grant it for real, immediately — and only on success does it mark the reward
granted right away, skipping the manual step. **A failed attempt for any reason** (cookie
expired, module down, Google rejects the call) **never blocks or undoes the claim** — the
reward simply stays in the manual list, exactly as if this module didn't exist (ADR-0046:
"the child is never denied a reward because Google changed something").

To keep granting by hand for one child, leave them on **— aucun —** in step 3.

**This is an unofficial, reverse-engineered API.** Google can change or break it
without notice — see the disclaimer at the top of ADR-0046.

---

## Before you start

You need:

- the Google account that **manages** the children in Family Link (the one you use in the Family Link app);
- a computer on the home network with [Firefox](https://www.mozilla.org/firefox/) and Python 3.9 or newer.

---

## 1. Start it

In `.env`, add `familylink` to `COMPOSE_PROFILES`. That is the only line:

```bash
COMPOSE_PROFILES=...,familylink      # keep what's already there
```

```bash
sudo docker compose up -d
```

Admin → Système → 🧩 Modules now shows Family Link under **À réparer**, because it isn't connected yet. That's
expected: **Réparer ici** leads to the right section at every step.

---

## 2. Give it a cookie

On the computer, from the repo folder:

```bash
python scripts/renew_familylink_cookie.py
```

It opens Firefox, you sign in to Google yourself, and it hands the session to the module, which keeps it encrypted on
its own volume. [What it does, step by step](#renew-the-cookie-when-it-expires).

**Never paste the cookie into a chat or a file**: it opens the whole Google account. It never goes in `.env`
([ADR-0071](../adr/0071-school-logins-entered-in-admin.md)).

---

## 3. Say which account is whose

Admin → Famille → 📱 Écrans → **📱 Family Link** has a button for every child. One marked *à relier* has no account yet: touch it and
follow the steps there; at the last one, tap the child's account. From Admin → Système → 👧 Enfants, **Family Link — à relier**
under a child leads to the same place. To change an account later: **👤 Compte parent**, at the top of the page.

No account to tap? Only children of your Google family are offered, each for one child. Add the child in the Family Link app
first, then touch **Relire les comptes**. A parent's own account can't be linked: Family Link doesn't limit it.

Kids-TaDa then finds their devices and apps by itself, and offers
them when you make a reward.

---

## 4. Check it worked

```bash
curl http://localhost:9999/api/modules/familylink/health
# {"status":"ok","provider":"familylink","children":1,"cookie_valid":true}

curl http://localhost:9999/api/modules/familylink/admin/status
```

With [a code on Admin](../security.md#a-code-on-admin), these two addresses answer only in a browser where Admin is open.

`cookie_valid: false` means the cookie expired or was never valid. Admin's Modules page and the kiosk's ⚙️ say so
too, with the way to repair it.

Try an actual grant (this **does** write to the real account — pick a low-stakes app
or device you can verify, same caution as the spike):

```bash
sudo docker exec kids-tada-familylink python -c "import urllib.request,json; r=urllib.request.Request('http://localhost:8004/grant', data=json.dumps({'reward_id':'test-1','child':'child1','device':'Tablette','app':'Minecraft','minutes':10}).encode(), headers={'Content-Type':'application/json'}); print(urllib.request.urlopen(r).read().decode())"
```

It runs inside the container, because giving time isn't possible from the home network.

A repeat with the same `reward_id` is a no-op, not a second grant.

---

## 5. Create the reward

Nothing more to switch on: the next reward a child claims on the kiosk is granted for real, as long as the module is
connected. The rule itself, and what the child and the parent see, with screenshots:
[Reward a finished list](reward-a-finished-list.md).

---

## 6. Manage the daily limits from Admin

Admin → Famille → 📱 Écrans → **📱 Family Link** shows, for each child linked to an
account, the same weekly schedule as the Family Link app:

- **Limite quotidienne**: the daily limit on/off switch.
- **The week**: set the week once with *Toute la semaine*, in two parts with *École / week-end*, or *Jour par jour*
  ([ADR-0082](../adr/0082-screens-one-page-per-system.md)). Nothing is sent before **Enregistrer**. A day
  without a bedtime in Family Link keeps its hours.
- **Per weekday**, Monday first:
  - the minutes allowed that day, editable; **0 min** means the child only uses the time they earn;
  - the **bedtime** (🌙 coucher, from → to), editable in 15-minute steps;
  - the **school time** (🏫 école), shown only: change it in the Family Link app.

**Enregistrer dans Family Link** writes only the days you changed. It then re-reads the schedule
(at once, then 3 and 5 seconds later), because Google can answer "OK" to a write that did
nothing. Only a change that shows in that re-read is reported as saved.

**If the connection to Google is broken** (for example an expired cookie), the screen shows the
**last schedule it synced, with its date**, read-only, and says why. It updates again once
the cookie is [renewed](#renew-the-cookie-when-it-expires).

**Limits per app:** under the hours, **Voir les applications et leurs limites** reads the child's apps from Family
Link. Choose a limit, or *Pas de limite*, then **Enregistrer dans Family Link**. Time earned today with a list is
shown under the app and kept. Blocking an app, or always allowing it, is changed in Family Link.

**To stop managing Family Link here:** on the same page, in **👤 Compte parent**, switch off
**Kids Tada gère les limites**. Kids-TaDa then changes nothing there and finished lists give no time there; your rules are
kept for when you switch it on again. To check: the limits disappear from this section, and it says under its title
**⏸ Sans Kids Tada** ([ADR-0070](../adr/0070-hand-a-screen-time-system-back-to-its-own-app.md)).

Family Link's weekly limit applies to the **child**, on all their supervised devices: there is
no device to pick.

---

## Renew the cookie (when it expires)

The kiosk's **⚙️** turns orange with **📱⚠️**, and Admin says *Connexion Family Link expirée*.
Renewing takes about 2 minutes, on a **computer** (Windows, Mac or Linux) on the home network,
with [Firefox](https://www.mozilla.org/firefox/) and Python 3.9 or newer installed. From the
repo folder:

```bash
python scripts/renew_familylink_cookie.py
```

(`python3` on a Mac or Linux.) It does the whole renewal and says what it's doing:

1. It asks for your Kids-TaDa Admin's address (for example `http://192.168.1.20:9999`), and
   checks that the Family Link module answers. If you set a code on Admin, it asks for it.
2. It opens Firefox **with an empty profile of its own**. Your everyday Firefox, if it's open,
   is untouched.
3. **You sign in** at familylink.google.com in that window, with the parent account, 2-step
   verification included. Nothing types into Google for you: an automated sign-in is blocked.
4. Once you're signed in, it reads the cookies from that profile, closes that Firefox
   **without signing out**, and deletes the profile. From then on only the module holds the
   session and refreshes it every 10 minutes
   ([ADR-0052](../adr/0052-familylink-session-kept-alive.md)).
5. It sends the cookie to the module and asks the module whether Google accepts it:
   `✅ Done` means it does.

It prints the cookie names only, never their values, and writes nothing to disk but that
temporary profile. If Firefox isn't found, give its path with `--firefox`. To skip the question, give the NAS's
address with `--nas 192.168.1.20`.

**Why Firefox, not Edge or Chrome:** those tie a Google session to the computer's security chip
(a *device-bound session*, the `__Secure-1PSIDRTS` cookie). A session copied out of them can't
prove it still has that chip, so Google ends it about 2 hours later however often the module
refreshes it: three Edge sessions tested in December 2026 all died at 130 minutes, and Google
never renewed one. Firefox doesn't bind the session to the device, and Google renewed a Firefox
session on its very first refresh. Whether that holds for days is what the session journal
below shows.

To see how long a cookie lasts: Admin → Famille → 📱 Écrans → 📱 Family Link → **👤 Compte parent** → **🕘 Session Google**
(the session journal, [ADR-0052](../adr/0052-familylink-session-kept-alive.md)) — each
session's age, how many times Google *really* renewed it (a new `__Secure-1PSIDTS`), and
what happened before it ended.

The kiosk's ⚙️ goes back to normal within a few minutes. It can't be done from a phone:
Google's cookies can only be read from a desktop browser. The kiosk only points here.

## Troubleshooting

| Symptom | Cause |
|---|---|
| `/health` says `"cookie_valid": null` | No cookie yet: do step 2. |
| `/health` says `"cookie_valid": false` | The cookie expired or was invalid to begin with. Sign in again and give it a fresh one ([Renew the cookie](#renew-the-cookie-when-it-expires)). How long a cookie survives in practice is still an open question (ADR-0046 Q4) — expect to repeat this every few weeks to months. |
| `POST /grant` returns **422** | The child isn't linked to an account (step 3), or the rule's device or app no longer exists: choose it again in the rule. |
| `POST /grant` returns **502** | Either the cookie is expired (see above) or the Family Link API itself rejected the call — check the container's logs (`docker compose logs kids-tada-familylink`). |
| An app reward's limit **wasn't restored at midnight** | Check the logs for a restore failure; it retries every `FAMILYLINK_RESTORE_CHECK_SECONDS` (default 15 min) and once more on the next container start, so a transient failure recovers on its own. |
| Admin's module card never appears | `familylink` isn't in `COMPOSE_PROFILES`, or the container isn't running — `docker compose ps`. |
| Claiming a reward never grants by itself | The child has no account (step 3), or **Kids Tada gère les limites** is switched off. Admin → Système → 🧩 Modules says what is missing. |
| A reward was granted, but you want to do it by hand | Leave that child on **— aucun —** under *Quel compte pour quel enfant ?* (step 3). |

Nothing here can affect the kiosk's chores or coins — this module is entirely separate,
and a failed or skipped grant always falls back to Admin's manual list rather than
blocking or losing anything.
