# Functional Specification — Kids Tada

> **This document is a static snapshot.** The living specification with interactive flow diagrams,
> race-condition analysis, and node-level detail is maintained in **[doc-as-code-specifications](../../doc-as-code-specifications/index.html)**.
> Serve it with `python3 scripts/serve-docs.py` from the repo root, then open <http://localhost:9998/doc-as-code-specifications/>.

**Version:** 1.0
**Date:** 2026-08-31
**Children:** Configured via `CHILD_N_*` environment variables (see `.env.example`)

---

## 1. Overview

A touchscreen display (Raspberry Pi) mounted in the home shows daily tasks for each child. Parents manage tasks through Google Tasks — no new admin tool to learn. The screen tracks completion, awards coins, and supports a reward system that parents approve.

---

## 2. Screen Layout

Landscape orientation, 10–13". Split vertically into two equal fixed columns.

```
┌──────────────────────────────────────────────────────┐
│  👦 CHILD 1              👦 CHILD 2                    │
│  🪙 24 coins            🪙 18 coins                │
│                                                    │
│  🌅 THIS MORNING        🌅 THIS MORNING             │
│  ☐  Brush teeth         ☐  Tidy room               │
│  ✓  Get dressed         ☐  Pack bag                │
│  ☐  Make bed            ☐  Feed the dog            │
│                                                    │
│  1 / 3 done             0 / 3 done                 │
└──────────────────────────────────────────────────────┘
```

- Both children's tasks are always visible.
- Column order matches the `CHILD_N_*` order in `.env`. Each child gets an equal-width column.
- Tapping a task in a column asserts that child's identity for the action.
- Completed tasks show a checkmark; tapping them again has no effect.

---

## 3. Task Completion Flow

1. Child taps an uncompleted task in their column.
2. Screen sends `POST /tasks/{occurrence_id}/complete` with `child_id`.
3. Server validates: task exists for today, `child_id` matches owner, not already completed.
4. Server marks task complete; awards configured coins (idempotent — ADR-0005).
5. Screen shows brief celebration animation (+N coins), updates coin count.

On network retry or double-tap, server returns `409` and screen updates UI without awarding again.

---

## 4. Google Tasks Integration

### Task-list Sources

Each child configures an explicit `CHILD_N_TASK_LIST_PREFIX` in `.env`. A Google Tasks list belongs to that child either through the list-title convention below (child-name segment matched, case-insensitive) or, for a list not yet renamed to it, whenever its title begins with the configured non-empty prefix, for example `Child 1 - `.

Multiple children may use task lists in the same Google account; the server lists that account once per sync cycle and maps its lists by prefix.

### List-title Convention (ADR-0019)

A Google Tasks list's title tells kids-tada which child it belongs to, which days of the week it's active, and what label to show as its section header on the kiosk and Admin:

```
DAYCODE - Childname - Label
```

For example: `LM-JV-- - Lina - En se levant le matin`.

- **`DAYCODE`** is exactly 7 letters, one per weekday **Monday through Sunday** in that order. Each position is that day's initial to mark the list active that day, or `-` to mark it inactive:

  | Day | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
  |-----|-----|-----|-----|-----|-----|-----|-----|
  | French  | L | M | M | J | V | S | D |
  | English | M | T | W | T | F | S | S |

  Either alphabet works, case-insensitively, and both can even be mixed across positions — kids-tada checks each position against both. `LM-JV--` and `MT-TF--` both mean "active Monday, Tuesday, Thursday, Friday."
- **`Childname`** matches the child, same rule as the plain-prefix fallback above.
- **`Label`** is free text shown as the section header (can itself contain " - ", e.g. `Devoirs - Maths`).

There is deliberately no time-of-day segment. Google Tasks has no per-task time field, so a list's own title is no longer where a schedule time lives — a task's own title can still carry one (e.g. "Se coucher à 19h25") when a precise time genuinely matters, exactly as before.

A list not in this shape (an older list, or a typo) still matches its child via the plain-prefix fallback and is still shown, every day — kids-tada just can't tell which days it should run on until it's renamed. See "Compliance Warnings" below.

### Task Convention

Parents create tasks in a matching list. The Google Tasks title becomes the task name. The integration reads task lists and tasks, and — as of ADR-0018 — also best-effort mirrors completion/undo onto the matching Google Task (see below).

### Compliance Warnings (ADR-0019)

A list matched only via the plain-prefix fallback (i.e. not in the DAYCODE convention above) is flagged so a parent knows to update it:

- **Kiosk:** a short, non-technical nudge at the bottom of the affected child's panel ("Demande à un parent de vérifier tes tâches").
- **Admin:** an explicit banner at the top of the page, one entry per non-compliant list, naming the exact current title, why it doesn't comply, and the exact title to rename it to.

The list keeps working (matched every day) either way — this is a nudge, not an outage.

### Sync Approach

There is no polling and no local cache: every `GET /children/{id}/tasks` and every completion/undo reads
Google Tasks live, for that one request. A parent's change in Google Tasks is visible on the next request —
in practice the next time the kiosk or Admin polls the backend. (A periodic sync job was planned early on;
it was never built, and the settings and dead code that implied otherwise were removed — see
[ADR-0044](../adr/0044-task-provider-seam.md).)

### State Separation (ADR-0003)

| Source | Contains |
|--------|----------|
| Google Tasks | Task title and task-list ownership |
| Our DB | Completion state, timestamps, coin transactions, reward history |

Completion/undo state (who, when, whether a coin was awarded) always lives in our DB first — Google Tasks is never read back for it. As of ADR-0018, completing or undoing a task also best-effort PATCHes the matching Google Task's `status` (`completed`/`needsAction`) so a parent's own Google Tasks view matches the kiosk; this write is one-way and non-blocking — a failure never affects the local completion, undo, or coin ledger, and kids-tada does not attempt to reset a task back to `needsAction` the next day (see ADR-0018 for why).

---

## 5. Coin System

- Each completed task occurrence awards `coin_value` coins (default: 1).
- Coins are stored in our database.
- Idempotent: one award per `(child_id, task_occurrence_id)` — see ADR-0005.
- Occurrence ID is derived from the Google Tasks task ID and local occurrence date.
- Parents can manually adjust coin balances from the admin page.

---

## 6. Reward System

### Catalog (default, editable by parents)

| Reward | Coins |
|--------|-------|
| 🍦 Ice cream | 5 |
| 🎮 30 min gaming | 10 |
| 🎬 Choose the movie | 15 |
| 🍕 Choose dinner | 20 |
| 🎁 Small gift | 30 |
| 🎢 Special outing | 100 |

### Redemption Flow

1. Child taps a reward on the screen.
2. Coins are placed **on hold** (reserved, not deducted).
3. Screen shows: "Request sent to parents ✓ — 10 coins on hold."
4. Parent sees pending request in admin page and approves or denies.
5. Approved → coins deducted. Denied → coins released.

Parents never lose visibility or control over the coin economy.

### Screen-time rewards (ADR-0046)

Screen time is earned by **finishing a whole group of tasks**, not bought with coins. A
step-by-step walkthrough, with Admin and the kiosk side by side:
[Reward a finished list](../how-to/reward-a-finished-list.md).

- **Group** = exactly **one task list** of the child (a Kids-TaDa list, or a Google Tasks list,
  ADR-0063). It is the same thing the kiosk shows as one section, shown only on the weekdays
  the list is active.
- **Rule** (set by a parent in Admin → Famille → 📱 Écrans → 🎯 Liste finie = temps d'écran):
  *provider* + *child* + one or more *lists* + *minutes* + *device* (or Steam account) + optional *app*. Example: "Google Family
  Link — when Lina has finished *Après l'école*, Lina gets 20 min on Minecraft (Tablette)".
- **Provider** = the system the time is granted in: **Google Family Link**, **Steam**
  (ADR-0048) or **Microsoft Family Safety** (Windows PCs, ADR-0066), chosen on each rule.
- **Combined reward** (ADR-0066) = linked rules: the same finished lists give time in several
  providers, each with its own minutes. One card and one tap on the kiosk; each part is then
  granted, held or left to a parent on its own. The PC and Steam are the typical pair.
- **Finished** = the list has at least one task today and every one of them is ticked today.
  A list not shown today can't be finished today.
- **Flow:**
  1. The child ticks the last task of the list → a 📱 card appears under that section.
  2. The child taps it to claim.
  3. It appears in Admin under **À accorder**, with its provider.
  4. With the provider's module running, Kids-TaDa grants the time itself. Otherwise (or if
     that fails) the parent gives it **by hand** in the provider's app, then taps
     **✓ Accordé**. Either way the kiosk card shows it is on.
- **Limits:**
  - one reward per rule per day;
  - an unclaimed reward disappears if the list becomes unfinished (a task undone or added),
    and comes back if it is finished again the same day;
  - a claimed reward is never taken back;
  - an unclaimed reward expires at the end of the day;
  - a claimed, not-yet-granted reward stays in Admin until granted, however old.
- **Connections:** when a provider's sign-in stops working, the kiosk's **⚙️** turns orange. Each
  provider has the same card there: its state, numbered steps, then a QR code (the sign-in for
  Steam, the guide for Family Link, Family Safety and Giphy).
- **Giphy is optional.** Never connected, the ⚙️ blinks until it is opened once on that screen, then no
  more. The key is pasted in Admin, tried at once, and never shown again.

---

## 7. Permissions

| Action | Child (own tasks) | Child (other's tasks) | Parents (admin) |
|--------|:-----------------:|:---------------------:|:---------------:|
| Complete own task | ✅ | ❌ | ✅ |
| Complete another child's task | ❌ | ❌ | ✅ |
| Complete shared family task | ✅ | ✅ | ✅ |
| View coin balances | ✅ | ✅ | ✅ |
| Adjust coins | ❌ | ❌ | ✅ |
| Approve/deny reward requests | ❌ | ❌ | ✅ |
| Manage reward catalog | ❌ | ❌ | ✅ |
| Claim own screen-time reward | ✅ | ❌ | — |
| Set screen-time rules, mark a reward granted | ❌ | ❌ | ✅ |

All permissions enforced server-side — see ADR-0008.

---

## 8. Screen Wake / Sleep

- PIR sensor (HC-SR501) on Raspberry Pi GPIO pin 18 (BCM).
- Motion detected → screen on (DPMS wake).
- No motion for 60 seconds → screen off.
- Screen is always fully loaded in background; wake is near-instant.

---

## 9. Admin Interface

**URL:** `http://<raspberry-pi-ip>:8000/admin` — home network only, no authentication required.

Features:
- Current coin balances and daily/weekly/monthly history for each child.
- Pending reward requests with approve / deny actions.
- Reward catalog management (add, edit, remove rewards and coin costs).
- Manual coin balance adjustment with reason note.
- Screen-time rules (provider, list, minutes, device, app) and the "to grant" list (ADR-0046).
- Task completion log.
- Screen settings: sleep timeout, default coin value per task.

---

## 10. Hardware (V1)

| Component | Spec |
|-----------|------|
| Raspberry Pi | RPi 4 (2 GB+) |
| Screen | 10–13" HDMI or DSI touchscreen, landscape |
| PIR sensor | HC-SR501 on GPIO 18 (BCM) |
| Network | Wi-Fi, home network |
| Display mode | Chromium kiosk, full-screen |

No camera. No NFC.

---

## 11. Architecture Diagram

```
Google Tasks lists (Account 1)  Google Tasks lists (Account 2)
         │                         │
         └────────────┬────────────┘
                      │ Google Tasks API (polling, every 5 min)
                      ▼
             ┌─────────────────┐
             │   FastAPI       │
             │   Server        │
             │   SQLite DB     │
             └────────┬────────┘
                      │ REST API (home network)
             ┌────────┴────────┐
             ▼                 ▼
      📺 Screen app      📱 Admin app
      (kiosk, RPi)       (browser, parents)
             │
          ┌──┴──┐
          │ PIR │ GPIO 18
          └─────┘
```
