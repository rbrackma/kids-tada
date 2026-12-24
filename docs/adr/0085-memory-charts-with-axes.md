# ADR-0085: Memory Charts a Parent Can Read

**Date:** 2026-12-24
**Status:** **Accepted** and built: proposal 1, on a page of its own, and how long the figures are kept.

**See also:** [ADR-0054](0054-memory-measured-before-alerts.md) (what is measured, and the alerts to come) ·
[ADR-0065](0065-admin-dashboard-themed-tabs.md) (Admin on a phone and a computer)

## Context

Admin → Système → 🧩 Modules showed, on each card, a small line of the highest memory of each day. It had no axis, no date and no
number, so it couldn't answer what a parent asks:

1. Is the NAS running out of memory?
2. Since when, and was it once or every night?
3. Which part of Kids-TaDa is growing?

The figures were also deleted after 30 days, too soon to see something that grows slowly.

## Built: how long the figures are kept

- **90 days by default**, also for a household that had 30. The parent types another number under the charts, from 7 days to 10 years.
- **Choosing fewer days deletes the older figures** at the next measurement. Admin asks first.
- **What it costs**, with nine figures every 10 minutes: about 19 MB in the database for 90 days, 77 MB for a year.

## Decision: one question per chart (proposal 1)

![A large chart of the memory available on the NAS, then a small chart per container, on a computer and on a phone](assets/0085/memory-one-question-per-chart.png)

*The drawing the choice was made from, with invented figures. The limit of the alert isn't drawn yet: there is no alert.*

A page of its own, **Système → 📈 Mémoire**:

- **On top, at first, the memory available on the NAS**, in GB from 0 to all there is, with dates below. The line is the average, the pale band
  goes from the lowest to the highest. A dashed line will show the limit of the alert, once there is one (ADR-0054, step 2).
- **Amended 2026-12-24: the top chart shows what is used, not what is left.** « Available » made the reader do the sum. Now
  the top of the chart is the NAS's maximum, one line is everything in use (all there is, less what is available) and the
  orange part is Kids-TaDa, its containers added up. The two screens' web servers and Watchtower aren't measured, so they are
  not in that part. The stored figures are the same, so the past is redrawn too.
- **Below, one small chart per container**, all on the same scale, so a big one looks big. One that grows comes first and says by how
  much: the last fifth of the line against the first, from 20 MB and 15 % on.
- **24 h, 7 days, 30 days, 90 days:** one row of buttons for every chart, none longer than what is kept. *All* appears when the parent
  keeps another number of days.
- **Touch or point at a chart**, or use the arrow keys, to read the date and the exact figures. A table gives the average, the lowest and
  the highest of each.
- **A gap in a line** means that nothing was measured: the module or the NAS was off.
- **On the Modules cards** the little line is gone. The two numbers stay and lead to the charts.

## How it is built

- **Admin draws the charts itself** (SVG, `frontend/apps/admin/src/modules/chart.tsx`), without a chart library: a line and a band. The same piece can
  later serve the statistics of [ADR-0064](0064-family-stats-over-time.md).
- **`GET /memory/history?days=90`** answers with 200 points per container at most, whatever the period: lowest, average, highest. It asks
  for Admin's code like the others. The database does the sums.
- **Old figures get thinner:** after 90 days, one line per hour (`memory_hours`) instead of six, with the lowest, the average and the
  highest, so a short peak is still seen.

## Not chosen

### Proposal 2: where the memory goes

![One stacked chart: DSM and Plex, the backend, the modules, and what is left](assets/0085/memory-where-it-goes.png)

*Drawing with invented figures.*

One chart that adds everything up. It shows at a glance that most of the memory isn't Kids-TaDa's. But a container that grows slowly
is hard to see in it, and the NAS's total memory must be measured too. It could still become a second view.

### Proposal 3: the real Grafana

| | |
|---|---|
| **For** | Every kind of chart, ready made |
| **Against** | Grafana and a database for it (Prometheus) are two more programs in the memory they watch, on a NAS with 4 GB. It has its own login, its own port beside [the one address](0084-https-at-home-with-lets-encrypt.md), its own language and look, and nothing for a phone |

Not recommended. Somebody who already runs Grafana could be given the figures one day: that needs one address, not a container.

## Consequences

- The database grows with the number of days. The parent chooses.
- An Admin page opened before the update goes on working until it is reloaded.
