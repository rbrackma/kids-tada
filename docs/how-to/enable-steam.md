# Enable the Steam module

Steam automation is **optional** and off by default, exactly like
[Family Link](enable-familylink.md). Once it is on, a child who claims a Steam screen-time reward on
the kiosk gets the minutes in Steam at once, with no parent step in between.

Before this: [Set up a Steam Family](set-up-steam-family.md). You need one parent account with
the **Steam mobile app**, the children as *Child* members, and a daily playtime limit.

Related reading:

- **[How the Steam connection works](steam-connection-explained.md)**: what you'll see on your phone, with screenshots, and what Kids-TaDa keeps. Read this first.
- [ADR-0048](../adr/0048-steam-playtime-rewards.md): why it works this way, and the spike results
- [Steam spike runbook](../spikes/steam-playtime-spike.md): how each call was checked against a real family
- [Add an extra child](add-an-extra-child.md)

---

## What a Steam reward does

A rule's minutes go to the **child's whole Steam account, for today**. Steam can't limit time per
game, so the *Jeu* a rule names is only a label: the kiosk card says "30 min de jeu Steam
(Minecraft)", with a 🎮. The module:

1. reads the limit that applies to the child today (an earlier reward today included, so two
   rewards add up);
2. raises it by the reward's minutes until midnight;
3. reads it back, and only reports success if Steam really shows the new limit.

How step 2 is done is set by `STEAM_GRANT_METHOD` in `.env` (without it, `temporary`), from the spike's results (see the ADR):

| Method | What it writes | At midnight |
|---|---|---|
| `temporary` (default, verified on a real family) | Steam's own one-day override, the same thing Steam writes when you approve a child's "more time" request | Steam drops it by itself |
| `weekly` (fallback, not verified here) | Raises today's entry in the weekly schedule | The module puts the original back |

**On a day with no allowed hours** (Steam's *None*), extra minutes would be useless, so the module
doesn't grant on its own. The reward appears in Admin's **À accorder** as **Décision requise**:

- **Autoriser quand même aujourd'hui** adds the minutes *and* opens today's hours, until midnight
  only;
- **Refuser** declines it.

The child's kiosk card shows *Papa ou Maman décide…*, then your answer.

**If anything fails** (module down, sign-in expired, Valve changed the API), the claim still
stands. The reward stays in Admin's **À accorder** list, for you to grant by hand. This is an
undocumented Steam API: Valve can break it without notice.

---

## 1. Start the module

In `.env`, add `steam` to `COMPOSE_PROFILES`. That is the only line:

```bash
COMPOSE_PROFILES=...,steam            # keep what's already there
```

```bash
sudo docker compose up -d
```

Admin → Système → 🧩 Modules now shows Steam under **À réparer**, because it isn't connected yet: **Réparer ici**
leads to the right section.

## 2. Sign in with a QR code

Admin → Famille → 📱 Écrans → 🎮 Steam → **Se connecter (QR code)** opens a page.
Click **Afficher le QR code**.
[How the Steam connection works](steam-connection-explained.md) shows every screen you'll meet,
including the one-time Steam Guard setup if your Steam app doesn't have it yet. Then on your
phone, in the **Steam mobile app** signed in as the **parent** account: **Steam Guard** tab (the
shield) → **scan a QR code** → **Approve**.

The page says *Connecté* and shows how long the sign-in lasts (about 200 days). That's all:

- **No password or cookie is involved.** Steam gives the module a sign-in of its own (it
  appears as "Kids-TaDa", a mobile device, in your account's authorized devices). Only that type
  of sign-in can be renewed without a browser, which is why there's no cookie export, unlike
  Family Link.
- **It's stored only on the module's volume, encrypted,** never in `.env` and never in the backend.
- **To cut it off:** Steam → Account details → *Manage Steam Guard* → *Sign out of all other
  devices*, or change the password.

> **Family PIN.** Not needed in the spike: Steam accepted the change without it. If a future
> Steam change makes grants fail with *EResult 15*, store the PIN once (it never appears in a
> reply or a log):
> ```bash
> sudo docker exec kids-tada-steam python -c "import urllib.request,json; r=urllib.request.Request('http://localhost:8005/admin/pin', data=json.dumps({'pin':'…'}).encode(), headers={'Content-Type':'application/json'}); print(urllib.request.urlopen(r).read().decode())"
> ```

## 3. Say which account is whose

Admin → Famille → 📱 Écrans → **🎮 Steam** has a button for every child. One marked *à relier* has no account yet: touch it and
follow the steps there; at the last one, tap the child's account. From Admin → Système → 👧 Enfants, **Steam — à relier**
under a child leads to the same place. To change an account later: **👤 Compte parent**, at the top of the page.
Steam only gives numbers, so each account has **À qui ?**, a link to its profile.

No account to tap? Add the child to your Steam Family first, then touch **Relire les comptes**; it can take a minute. The limits shown
afterwards must match the ones in Steam.

## 4. Try a grant by hand

This **does** change the child's limit today (+5 minutes, until midnight):

```bash
sudo docker exec kids-tada-steam python -c "import urllib.request,json; r=urllib.request.Request('http://localhost:8005/grant', data=json.dumps({'reward_id':'test-1','child':'child1','minutes':5}).encode(), headers={'Content-Type':'application/json'}); print(urllib.request.urlopen(r).read().decode())"
# {"reward_id":"test-1","granted":true,"base_minutes":60,"new_minutes":65}
```

The same `reward_id` again is a no-op.

## 5. Create the reward

In Admin → Famille → 📱 Écrans → **🎯 Liste finie = temps d'écran**, create a rule with the provider
**Steam** (the whole story, with screenshots: [Reward a finished list](reward-a-finished-list.md)):

- *Compte*: a label, e.g. "PC".
- *Jeu*: optional, a label only, e.g. "Minecraft".

---

## 6. Manage playtime from Admin (no Steam app needed)

Admin → Famille → 📱 Écrans → **🎮 Steam** shows, for each child linked to Steam,
the same settings as the **Playtime Limits** page of Steam's family management, and changes them:

- **Limiter le temps de jeu**: Steam's *Set playtime limits* switch.
- **The week**: set the week once with *Toute la semaine*, in two parts with *École / week-end*, or *Jour par jour*
  ([ADR-0082](../adr/0082-screens-one-page-per-system.md)). Nothing is sent before **Enregistrer**.
- **For each day** (shown Monday first; Steam starts on Sunday):
  - the **allowed hours**, as Steam calls them: *Toute la journée* (All day), *Aucune* (None),
    or a range *De … à …* in half hours;
  - the **time limit** (*Pas de limite*, or 15 min to 12 h).

  **Enregistrer dans Steam** writes them, then reads them back. A day set in Steam with several
  ranges shows as *Plusieurs plages* and is never flattened when you save another day.
- **Aujourd'hui**: what applies right now, **+15 min / +30 min / +1 h** for today only (Steam's
  one-day extra time, the same thing a reward writes), and **Retirer le temps en plus**.
  The same choices are under **Temps en plus** in *Temps d'écran aujourd'hui*, higher on the page. There, once
  today's hours are over, the extra time also opens Steam again until midnight.
- A warning when today's hours are **None**: the child can't play at all that day, so a Steam
  reward earned today can't be used.

**To stop managing Steam here:** on the same page, in **👤 Compte parent**, switch off
**Kids Tada gère les limites**. Kids-TaDa then changes nothing there and finished lists give no time there; your rules are
kept for when you switch it on again. To check: the limits disappear from this section, and it says under its title
**⏸ Sans Kids Tada** ([ADR-0070](../adr/0070-hand-a-screen-time-system-back-to-its-own-app.md)).

These controls exist in Admin only, never on the kiosk. Steam's own page keeps working: both edit
the same settings, and **↻ Rafraîchir** shows what's in Steam right now.

---

> ⚠️ **Admin is open to everyone on your home network** until you set [a code](../security.md#a-code-on-admin).
> A child who finds it could raise their own Steam time. The module itself has no address on the network.

## When the sign-in runs out

Admin's module panel ("Temps de jeu (Steam)") warns **14 days before** the sign-in expires, and
again once it no longer works (a password change or "sign out everywhere" ends it early); the
kiosk's **⚙️** turns orange (🎮⚠️) at the same time. Tap it on the kiosk, or open `/admin/login`,
and scan a new QR code. Nothing else changes.

Either way, the module keeps a new sign-in **only if its account is an adult of the Steam Family
that holds the configured children**. Anyone else's approval (a child scanning the kiosk's QR code
with their own Steam app) is refused and never saved.

## Troubleshooting

| Symptom | Cause |
|---|---|
| `/health` says `"sign_in_valid": null` | Never signed in: step 2. |
| `/health` says `"sign_in_valid": false` | Expired or revoked. Sign in again (step 2). |
| The QR page says the code expired | It wasn't approved in time. Click the button again. |
| `/admin/family` or a grant fails with *EResult 15* | The account isn't an adult of this Steam Family, or the write needs the Family PIN (step 2). |
| `POST /grant` returns **422** | That child isn't linked to an account: step 3. |
| `POST /grant` returns **502** "reads X min, not Y" | Steam accepted the write but didn't apply it. Try another `STEAM_GRANT_METHOD`. |
| `base_minutes: null` in the grant answer | The child has no limit today, so there was nothing to raise. |
| A claim never grants by itself | The child has no account (step 3), or **Kids Tada gère les limites** is switched off. Admin → Système → 🧩 Modules says what is missing. |
| The child doesn't see the extra time | Ask them to restart Steam: a running client may only pick it up on its next start. |

## Local development

`.claude/launch.json` has a `steam` entry: it runs the module on `http://localhost:8005` with
`modules/steam/dev.env`, keeping the sign-in and database in `modules/steam/data/` (gitignored).
