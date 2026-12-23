# Enable homework

Homework is **optional** and off by default. Switching it on means running one extra
container — a *homework provider module* — and pointing the backend at it.

Related reading:

- [ADR-0022](../adr/0022-pluggable-homework-provider-module.md) — why homework is a module in its own container
- [ADR-0023](../adr/0023-homework-on-the-kiosk.md) — what the kiosk shows, and what a tick is worth
- [ADR-0024](../adr/0024-homework-undo.md) — undoing a mistaken tick
- [ADR-0026](../adr/0026-timetable-on-the-kiosk.md) — the timetable strip above homework, today + next school day
- [ADR-0028](../adr/0028-grades-on-the-kiosk.md) — grades ("Mes notes") at the very top, admin-filtered and coin-earning
- [Homework & Timetable Modules diagram](../../doc-as-code-architecture/#homework-modules) — the contract and the Pronote implementation, clickable
- [Deploy on Synology NAS](deploy-on-synology-nas.md) — the surrounding deployment this plugs into
- [Add an extra child](add-an-extra-child.md) — the `CHILD_N_*` blocks these settings must line up with

---

## Before you start

You need a **Pronote account reached through EduConnect**. The bundled module
(`modules/pronote`) implements exactly one path: the Atrium Sud ENT (PACA) delegating
to EduConnect. If your school uses a different ENT, or a different country's system
entirely, see [Using a different school system](#using-a-different-school-system) at the
bottom — the kiosk side is already generic, it is only this module that is French.

Three things to have to hand:

| | |
|---|---|
| The Pronote URL | The address you normally log in at, e.g. `https://0000000a.index-education.net/pronote/eleve.html` |
| An EduConnect identifiant | Format `p.nomXX` — **not** a local Atrium account, and not FranceConnect |
| Its password | You enter it in Admin; it is kept encrypted on the NAS ([Security](../security.md)) |

> **Which profile?** `eleve` for a student's own account, `responsable` for a parent
> account. This matters: it is a real field in EduConnect's login form, and the wrong
> value fails the login.

---

## 1. Configure

The settings are in `.env`; the logins are not. You enter those in Admin, in step 3.

### The module

Nothing to set. One optional line, how often it asks the school (in seconds):

```bash
PRONOTE_SYNC_INTERVAL_SECONDS=1800
```

Children who aren't connected simply have no homework section on the kiosk.

### The backend: what gets shown, and what it pays

```bash
# Empty disables homework entirely. compose.yml overrides this for the stack;
# set it to http://127.0.0.1:8001 only for local dev.
HOMEWORK_PROVIDER_URL=

# Floor of the always-visible window. 1 = "up to and including tomorrow".
HOMEWORK_BASE_HORIZON_DAYS=1
# How many days PAST that window a child may reveal for themselves.
HOMEWORK_MAX_EXTRA_DAYS=7

HOMEWORK_COIN_VALUE=1

# Grades ("Mes notes", ADR-0028). Reuses HOMEWORK_PROVIDER_URL above — same
# module, no separate URL. What counts as "good enough to show" is set in
# Admin, not here (a household-wide slider, not an env var).
GRADE_COIN_VALUE=1
```

**`HOMEWORK_BASE_HORIZON_DAYS` is a floor, not the whole rule.** When nothing is due
inside it, the window stretches to the next day that *does* have homework. That is what
makes "next day's homework is always shown" true on a Friday, when the literal next day
is a Saturday with nothing on it — no school calendar or holiday table needed. Full
reasoning in [ADR-0023](../adr/0023-homework-on-the-kiosk.md).

---

## 2. Start it

### On the NAS

```bash
sudo docker compose build kids-tada-school-pronote && sudo docker compose up -d
```

This brings up the new `kids-tada-school-pronote` service (port `8001`, volume
`kids-tada-school-pronote-data`) and restarts `kids-tada-backend` with the homework settings.
`compose.yml` sets `HOMEWORK_PROVIDER_URL=http://kids-tada-school-pronote:8001` for you —
inside the compose network the module is reachable by its container name, not on the host's
loopback.

**No database migration is needed** for a first install — the tables are created at
startup.

> ⚠️ **Upgrading a deployment that already ran an earlier homework build?** This project
> has no migration tool: `create_all` adds new *tables* but never new *columns*. If
> `homework_completions` already exists from before
> [ADR-0024](../adr/0024-homework-undo.md), it is missing two columns and every request
> touching it will return 500 until they are added.
>
> **Easiest:** open Admin. A **🗄️ Base de données** section appears whenever the
> database is behind the code, lists the exact statements, and applies them on one
> click ([ADR-0025](../adr/0025-additive-schema-repair.md)). It is invisible when
> there is nothing to do.
>
> **By hand**, if you prefer — note the backend image has no `sqlite3` CLI, so drive it
> through Python, and take a backup first:
>
> ```bash
> sudo docker cp kids-tada-backend:/app/data/kids-tasks.db ./kids-tasks.db.bak
> sudo docker exec kids-tada-backend python -c "
> import sqlite3
> con = sqlite3.connect('/app/data/kids-tasks.db')
> con.execute('ALTER TABLE homework_completions ADD COLUMN undone_at DATETIME')
> con.execute('ALTER TABLE homework_completions ADD COLUMN times_awarded INTEGER NOT NULL DEFAULT 0')
> con.commit()
> print('done')
> "
> ```
>
> If the table is empty, dropping it is equivalent and simpler — it will be recreated
> correctly on the next start.

### Locally

Two processes, from two directories — see [Test locally](test-locally.md) for the
surrounding setup:

```bash
cd modules/pronote && PYTHONPATH=. python -m uvicorn app.main:app --port 8001
```

```bash
cd backend && python -m uvicorn app.main:app --port 8000
```

with `HOMEWORK_PROVIDER_URL=http://127.0.0.1:8001` in `.env`.

---

## 3. Connect each child

1. Open **Admin → École → Devoirs**. Under **Connexion**, tap **Connecter** next to the child.
2. Fill in the Pronote address, whose account it is, the identifiant and the password.
3. Tap **Connecter**. The login is tried at the school right away, which takes a few seconds. If it is refused, Admin
   says so and keeps nothing.

The password is then kept encrypted and never shown again. To change it, use **Changer l’identifiant**; to erase it,
**Déconnecter**. How it is protected: [Security](../security.md).

> **Coming from an older set-up?** Logins in `PRONOTE_CHILD_N_*` lines of `.env` are moved here by themselves at the
> first start. Admin then asks you to delete those lines.

To check the module itself:

```bash
curl http://localhost:8001/health
# {"status":"ok","provider":"pronote","children":1}
```

Then open **Admin → École → 🏫 Devoirs** and press **Synchroniser maintenant**. You should
see the child with their class, an `OK` badge and a homework count. That first sync also
seeds the subject colours from Pronote's own palette, so the kiosk is colour-coded
without you configuring anything.

The kiosk shows homework as a strip above the chores, with a **Tout voir** panel behind it.

**A tap on a homework row does not tick it.** It opens that item large, with its full text, and two
buttons: **✕ Fermer** (goes back, ticks nothing) and **✅ Terminé** (ticks it in Pronote and pays the
coin). This is so a child reads what they are ticking, and a stray tap on the wall screen costs nothing
([ADR-0023](../adr/0023-homework-on-the-kiosk.md#amendment-2026-09-21-a-tap-opens-the-homework-it-does-not-tick-it)).

---

## 3bis. The timetable strip (automatic — no extra config)

Once step 3 shows an `OK` sync, a second strip appears **above** the homework strip — the very
top of the screen: today's periods and the next school day's, side by side, each a small
colour-coded chip per lesson (same colours as homework, from **Couleurs par matière**). It needs
no configuration of its own — it reuses the same login, the same sync,
and the same subject-colour table homework already set up. See
[ADR-0026](../adr/0026-timetable-on-the-kiosk.md) for the full design.

It is read-only: nothing to tick, no coins, no panel to open — the point is a glance fast enough
to tell which books to pack.

> **Older module images.** The timetable strip needs a module build that advertises
> `read_timetable` in `GET /provider`'s `capabilities`. Rebuild `kids-tada-school-pronote`
> (`sudo docker compose build kids-tada-school-pronote && sudo docker compose up -d`) if the strip does not
> appear even though homework works fine — an older image simply never gained the capability,
> and the kiosk correctly hides the section rather than erroring.

---

## 3ter. Grades (automatic — one setting to check)

A third strip can appear **above the timetable, at the very top of the screen**: a new grade from
"Mes notes", but only one an admin has said counts as good. See [ADR-0028](../adr/0028-grades-on-the-kiosk.md)
for the full design.

Open **Admin → École → 🌟 Notes** and check the grading scale matches the school's (France's
usual 0–20 is the default; one tap sets Germany's 6–1) and that the range worth a coin fits it — 16–20 by
default. The scale asks for the **worst** and the **best** grade, so it also works where 1 is the best.
That range is *both* the display filter and the coin range: a grade outside it never appears on
the kiosk at all.

The strip only ever shows up when there is something new to see — tapping a grade acknowledges it
(awards `GRADE_COIN_VALUE` coins) and removes it for good, and once nothing is left the whole strip
disappears. There is no "Tout voir" panel and, unlike homework, **no undo** — a mistaken tap is
corrected with Admin's existing manual coin-adjustment tool (**🪙 Ajuster les pièces**).

> **Older module images.** Same story as the timetable: the module needs to advertise
> `read_grades`. Rebuild `kids-tada-school-pronote` if the strip never appears even though grades genuinely exist
> in "Mes notes" and are inside the admin's configured range.

---

## 4. Tune it (optional)

In **Admin → École → 🏫 Devoirs**:

- **Couleurs par matière** — override any subject's colour, and give it a shorter display
  name (`HG SECTION - ALLEMAND` → `Histoire-Géo`). The kiosk uses the override everywhere.
- **Années scolaires** — rename a year, or mark which one is current. Past years are kept,
  never deleted.
- **Connexion** — per-child status, when it last synced, how many ticks are still waiting
  to reach Pronote, and the error text if a sync failed.

- **Devoirs faits en avance** — how many extra coins such homework gives: from none to 20, one to
  begin with. With none, the child can still take work forward with "Prendre de l'avance".

---

## Undoing an accidental tick

A kiosk is a touchscreen at child height, so mis-taps happen — and a tap awards coins,
hides the homework, *and* ticks it in Pronote. Two ways back, either of which fixes all
three ([ADR-0024](../adr/0024-homework-undo.md)):

**From Admin.** **📚 Module devoirs → Devoirs cochés** lists recent ticks with an
**↩ Annuler** button. It takes the coins back, puts the homework back on the kiosk's
to-do list, and un-ticks it in Pronote so the school's own view matches.

**From Pronote.** Un-tick it on the Pronote website as you normally would. The module
picks that up on its next sync, and the kiosk reverses the coins by itself — no Admin
step needed.

Either way the completion is never deleted: the coins come back as a *negative* entry,
so the history stays readable, and the reason (`homework_undo` vs
`homework_undo_upstream`) records which route was used.

> **Doing the homework afterwards still pays.** A mis-tap should not cost a child the
> coins for actually doing the work, so the item can be completed again for full value.
> It caps at two payouts, which stops undo/redo becoming an unlimited coin tap.

> ⚠️ **Undo needs the module running**, because it un-ticks upstream too. With the
> module down the Admin button says so rather than reversing only locally and leaving
> Pronote disagreeing.

---

## Troubleshooting

| Symptom | Cause |
|---|---|
| Admin says **"Module injoignable"** | The `kids-tada-school-pronote` container isn't running, or port `8001` isn't reachable. `sudo docker compose ps` / `logs kids-tada-school-pronote`. |
| Child shows **no homework section at all** | They aren't connected in **Admin → École → Connexion**. The backend asks the module which children it covers and hides the section for the rest. |
| Status **Erreur**, "probably wrong login information" | Usually genuinely wrong credentials — but check you are using an **EduConnect** identifiant (`p.nomXX`), not a local Atrium account, and that the kind of account (child or parent) is the right one. |
| Homework appears, ticks **don't stick** | The module is reachable but Pronote isn't. Ticks queue (`pending_sync` in Admin) and retry on the next sync. |
| A tick shows **"Ça n'a pas marché"** on the kiosk | The module itself was unreachable at that moment, so nothing was recorded. Tapping again is the right move. |
| Coins **went down** without anyone touching the kiosk | Expected if that homework was un-ticked in Pronote — the reversal is automatic (see [Undoing an accidental tick](#undoing-an-accidental-tick)). Admin → École → 🏫 Devoirs → Devoirs cochés shows what was reversed and when. |
| **Annuler** fails in Admin | The module is unreachable, so the upstream tick cannot be cleared. Nothing is reversed locally either, deliberately — retry once the container is back. |
| Re-completing homework awards **no coins** | It has already paid out twice (the undo/redo cap). The tick still registers and still reaches Pronote; it just does not pay a third time. |
| Saturday shows **nothing to do** | Expected if nothing is due until Monday *and* Monday's items are already done. Otherwise the window should have stretched to Monday — check `HOMEWORK_BASE_HORIZON_DAYS` isn't set to `0`. |
| **No timetable strip**, but homework works fine | Either the module image predates `read_timetable` (rebuild `kids-tada-school-pronote`), or the child's synced window genuinely has no lessons at all — check **Admin → École → 🏫 Devoirs → Connexion** for a recent successful sync. |
| Timetable's **next school day column is empty** | Expected during a long holiday: nothing was found within the synced lookahead window. It resolves itself as soon as new lessons enter that window. |
| **No grades strip**, even though "Mes notes" clearly has one | Either the module image predates `read_grades` (rebuild `kids-tada-school-pronote`), or the grade is genuinely outside **Admin → École → 🌟 Notes**'s configured range — check the range before assuming a bug. |
| Grade **not numeric** never appears at all | Expected — "Absent", "Dispensé", "Non noté" and similar can't be compared against a threshold, so the sync never stores them (not a bug, and not something Admin can override). |
| Tapping a grade **awarded no coin** / **got a 409** | It had already been acknowledged (by a double-tap, or a previous session) or had just fallen out of the admin's range — either way it will not appear again; nothing to redo. |

Nothing here can affect chores or coins: homework failures are contained by design
([ADR-0022](../adr/0022-pluggable-homework-provider-module.md)).

---

## Using a different school system

The kiosk backend speaks a small, country-agnostic contract and knows nothing about
Pronote. Another system means a new container implementing the four required endpoints —
`GET /provider`, `GET /homework`, `POST /homework/{id}/completion`, `POST /sync` —
and pointing `HOMEWORK_PROVIDER_URL` at it. No backend or frontend change. `GET /timetable`
is a fifth, **optional** endpoint ([ADR-0026](../adr/0026-timetable-on-the-kiosk.md)): omit it
(and leave `read_timetable` out of `capabilities`) and the kiosk simply shows no timetable
strip — homework still works. `GET /grades` is a sixth, likewise **optional** endpoint
([ADR-0028](../adr/0028-grades-on-the-kiosk.md)): omit it (and leave `read_grades` out of
`capabilities`) and the kiosk simply shows no grades strip.

The contract, and what a new implementation must guarantee (chiefly a homework `id`
that is stable across sessions), is documented node by node in the
[Homework & Timetable Modules diagram](../../doc-as-code-architecture/#homework-modules).
