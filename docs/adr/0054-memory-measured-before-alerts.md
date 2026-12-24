# ADR-0054: Memory — Measured First, Alerts Later

**Date:** 2026-12-13
**Status:** **Accepted** for step 1 (measure, built); step 2 (alerts on the kiosk's ⚙️)
**proposed**, waiting for a few weeks of real figures.

**See also:** [ADR-0043](0043-admin-modules-panel-and-tabs.md) (Admin's module panel) ·
[ADR-0048](0048-steam-playtime-rewards.md) (the kiosk's ⚙️ and its connection dialog) ·
[ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md) (what a child's screen may show)

## Context

The NAS has 4 GB for DSM, Plex and every kids-tada container. A measurement on 2026-12-13
found 1.9 GB available and 750 MB of swap in use; the backend alone grew to ~210 MB before
#101. Memory, not CPU, is what can run out: CPU stayed at 2–5 % of one core.

Watchtower only updates images; it cannot watch resources. Tools that can (Netdata,
cAdvisor, Prometheus) would cost more memory than the thing they watch.

Nobody knows yet what a "too high" figure is for each container. A limit picked today would
be a guess, and a guessed alert that fires for nothing teaches everyone to ignore the ⚙️.

## Decision

### Step 1 — measure only (built)

- **Every container reads its own figure from inside**, with no access to Docker: the
  resident memory of its process, from `/proc/self/status`. Each module answers
  `GET /memory` → `{"memory_mib": N}` and adds the same key to `/health`. `/memory` exists
  because `/health` is not cheap everywhere: Family Link's and Steam's call Google and Steam.
- **The backend writes it down** every `MEMORY_SAMPLE_SECONDS` (default 600; 0 switches it
  off): its own figure, each module's that answers, and the NAS's available memory
  (`MemAvailable` in `/proc/meminfo`, which inside a container still describes the whole
  NAS — the figure that matters most, since DSM and Plex count too). One row per figure in
  the backend's database (`memory_samples`), kept 90 days unless the parent chooses
  another number in Admin ([ADR-0085](0085-memory-charts-with-axes.md); it was 30 days).
- **Admin's module panel shows it**: on each card, the latest figure, the usual one (median
  over 7 days), the 7-day highest, and a small line of each day's highest over 90 days at most (clearer charts are proposed in ADR-0085); above
  the cards, the NAS's available memory and its 7-day lowest. `GET /memory` serves this.
- **No alert, no colour.** The figures exist so step 2's limits come from this NAS.

Containers without a `/health` (the kiosk and Admin nginx images, Watchtower, the scan
module) are not measured; they are small (7–20 MB each).

### Step 2 — alerts on the kiosk's ⚙️ (proposed)

Decided with the parent so far:

- **Memory only.** No CPU alert.
- **Shown on the kiosk's ⚙️**, where everyone looks: the button turns orange, and the dialog
  says which container (or the NAS), how much, and since when.
- **The alert guides its own fix**: where the limit is set (the `.env` key), what the usual
  figure for that container has been, a suggested better limit from the history, and how to
  clear it (a restart command for the container, or raising the limit).

Still open, to settle once step 1 has run for a few weeks:

- The limits. Likely two kinds: the NAS has less than N MB available for 10 minutes; a
  container stays above a multiple of its own usual figure for 10 minutes.
- Where a parent changes a limit: `.env` only, or also from Admin.

## Consequences

- One more scheduled job and one table in the backend; a few KB a day.
- A module image from before this change answers 404 on `/memory`: it is simply not
  measured until Watchtower updates it.
- The measured figure is the process's resident memory, as `ps` shows it — close to, but not
  the same as, what DSM's Container Manager shows (which counts page cache too).
