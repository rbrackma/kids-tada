# ADR-0010 — Strict Mode: 30-second Confirmation Lock

**Status:** Accepted  
**Date:** 2025-07-14

## Context

Children can rapid-tap all task buttons to collect coins without actually completing the tasks.
The kiosk is designed to make completing tasks rewarding, but the interaction needs to be intentional.

## Decision

Add a **Strict Mode** feature:

- An admin toggle enables/disables strict mode (stored in `localStorage('strict_mode')`).
- In strict mode, tapping a task card does **not** immediately complete it.
- Instead, a confirmation overlay appears showing the task name and a **countdown from 30 seconds**.
- The "Confirm completion" button is **disabled** while the countdown runs.
- After 30 seconds, the button unlocks and the child can tap it to confirm.
- If the child dismisses the overlay, the task remains incomplete — no coin awarded.

## Rationale

- 30 seconds is enough to deter rapid-fire tapping but short enough not to be punitive.
- The countdown is per-task: only one task lock runs at a time.
- Strict mode is opt-in — parents enable it when they want more intentional behaviour.
- No server changes needed: the delay is purely client-side. The actual completion POST is unchanged.

## Implementation

- `admin App.tsx`: toggle in Settings section, writes `localStorage.setItem('strict_mode', 'true')`.
- `screen App.tsx`:
  - `const [strictMode, setStrictMode] = useState(() => localStorage.getItem('strict_mode') === 'true')`.
  - `window.addEventListener('storage', ...)` keeps in sync when admin changes it.
  - Per-task state: `pendingTaskId: string | null`, `countdown: number`.
  - `useEffect` decrements countdown every second; at 0, sets `confirmReady: true`.
  - `handleComplete` only called after explicit confirm tap.

## Consequences

- Race condition eliminated: a single task can only have one confirmation in-flight at a time (pendingTaskId lock).
- Strict mode can be toggled mid-session without page reload (storage event listener).
- Strict mode state is local to the browser — not persisted in DB (acceptable for an opt-in parent setting).

## Addendum (2026-12-23): the household's setting, and its own number of seconds

The switch never reached a real kiosk. `localStorage` belongs to one address, port included, so what Admin (`:9999`) wrote
was invisible to the kiosk (`:12345`), whatever the device.

- The setting is now in the database (`confirm_delay_settings`), changed in Admin → Système → Réglages and read by the
  kiosk from `GET /config` (`confirm_seconds`, 0 when off), within a minute.
- The wait is chosen: 5 seconds to 2 minutes in Admin, 3 to 300 in the API. It starts at 30.
- It starts off, also for a browser where the old switch was on: that one never did anything.
- Only tasks ask. Homework, bonuses and rewards don't.

## Addendum (2026-12-24): each child has their own

- The switch and the wait are under each child in Admin → Système → 👧 Enfants, not in the settings any more. One child can tick
  too fast while another is old enough not to be asked.
- `child_confirm_delays` holds one row per child (`PUT /admin/household/children/{id}/confirm-delay`); `GET /config` gives each child
  their own `confirm_seconds`.
- A child nobody chose for yet has what the household had before (`confirm_delay_settings`, never written any more), so an update
  changes nothing by itself. A child added since starts without strict mode, whatever that was.
