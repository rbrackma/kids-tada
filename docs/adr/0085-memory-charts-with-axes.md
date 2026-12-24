# ADR-0085: Memory Charts a Parent Can Read

**Date:** 2026-12-24
**Status:** **Proposed** for the charts. **Built:** how long the figures are kept, 90 days unless the parent chooses otherwise.

**See also:** [ADR-0054](0054-memory-measured-before-alerts.md) (what is measured, and the alerts to come) ·
[ADR-0065](0065-admin-dashboard-themed-tabs.md) (Admin on a phone and a computer)

## Context

Admin → Système → 🧩 Modules shows, on each card, a small line of the highest memory of each day. It has no axis, no date and no
number, so it can't answer what a parent asks:

1. Is the NAS running out of memory?
2. Since when, and was it once or every night?
3. Which part of Kids-TaDa is growing?

The figures were also deleted after 30 days, too soon to see something that grows slowly.

## Built: how long the figures are kept

- **90 days by default**, also for a household that had 30. The parent types another number in the same place, from 7 days to 10 years.
- **Choosing fewer days deletes the older figures** at the next measurement. Admin asks first.
- **What it costs**, with nine figures every 10 minutes: about 19 MB in the database for 90 days, 77 MB for a year.
- **The database does the sums**, so the page stays quick: 0.3 seconds for 90 days on a computer, instead of 1.1.

## Proposal 1: one question per chart (recommended)

![A large chart of the memory available on the NAS, then a small chart per container, on a computer and on a phone](assets/0085/memory-one-question-per-chart.png)

*Drawing with invented figures.*

A page of its own, **Système → 📈 Mémoire**:

- **On top, the memory available on the NAS**, in GB from 0 to all there is, with dates below. The line is the usual figure, the pale band
  goes from the lowest to the highest. The dashed line is the limit of the alert, once there is one (ADR-0054, step 2).
- **Below, one small chart per container**, all on the same scale, so a big one looks big. The one that grows comes first and says by how much.
- **24 h, 7 days, 30 days, 90 days, all:** one row of buttons for every chart.
- **Touch or point at a chart** to read the date and the exact figures. The same figures are there as a table.
- **On the Modules cards** the little line goes. The two numbers stay and lead to the chart.

## Proposal 2: where the memory goes

![One stacked chart: DSM and Plex, the backend, the modules, and what is left](assets/0085/memory-where-it-goes.png)

*Drawing with invented figures.*

One chart that adds everything up. It shows at a glance that most of the memory isn't Kids-TaDa's. But a container that grows slowly
is hard to see in it, and the NAS's total memory must be measured too. It could become a second view of proposal 1.

## Proposal 3: the real Grafana

| | |
|---|---|
| **For** | Every kind of chart, ready made |
| **Against** | Grafana and a database for it (Prometheus) are two more programs in the memory they watch, on a NAS with 4 GB. It has its own login, its own port beside [the one address](0084-https-at-home-with-lets-encrypt.md), its own language and look, and nothing for a phone |

Not recommended. Somebody who already runs Grafana could be given the figures one day: that needs one address, not a container.

## How proposal 1 would be built

- **The charts are drawn by Admin itself** (SVG), without a chart library: two shapes, a line and a band. The same piece can later serve
  the statistics of [ADR-0064](0064-family-stats-over-time.md).
- **One new address**, `GET /memory/history?days=90`, answers with about 200 points per container whatever the period: lowest,
  usual, highest. It asks for Admin's code like the others.
- **Old figures get thinner:** after 90 days, one line per hour instead of six. A year then takes about a third of the room, and a
  peak is still seen, because the highest and the lowest are kept.
- **Texts** in French, English and German; colours that people who see colours differently can tell apart.

## To decide

1. Proposal 1, 2, or 1 with 2 as a second view?
2. A page of its own, or at the top of 🧩 Modules?

## Consequences

- The database grows with the number of days. The parent chooses.
- Until a proposal is chosen, the little line stays, now over up to 90 days.
