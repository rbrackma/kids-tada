# ADR-0086: Disk Space of Each Part and Each Database

**Date:** 2026-12-24
**Status:** **Accepted** and built.

**See also:** [ADR-0085](0085-memory-charts-with-axes.md) (the same for memory) ·
[ADR-0043](0043-admin-modules-panel-and-tabs.md) (no container may use Docker) ·
[The database as code](../../doc-as-code-database/index.html) (every table and column)

## Context

A database grows with time. A parent couldn't see how much Kids-TaDa takes on the NAS, which database files there are, which module
writes to which, or whether one of them grows too fast.

## Decision

A page of its own, **Système → 💾 Données**, next to Mémoire:

![Free space on the NAS, a card per database file, and a bar per container, with invented figures](assets/0086/data-page.webp)

*Invented figures.*

1. **Free space on the NAS**, of the disk that holds the databases.
2. **The databases:** one card per file, with the module that made it, its size, how much it grew and a chart. Each card leads to
   its tables in the database documentation. Each chart has its own scale: the main database is a hundred times bigger than Steam's.
3. **Each part of Kids-TaDa:** the program, its database and its other files. For the main module, the
   celebration GIFs and the offline copies are counted apart, each with a link to where a parent can remove some (added the same day,
   when a household found 580 MB of « other files »).

**Système → 📏 Prérequis** (same day) lists what Kids-TaDa needs, next to the free memory and disk space of this NAS. The README has the same list.

The buttons show 30 days, 90 days, 1 year or everything.

## How it is measured

- **Each container counts its own files**, from inside. `GET /disk` answers with the size of each database file, of the rest of the
  data folder, and of the container without the folders of the NAS. Access to Docker would give the same figures, and full control of
  the NAS with them.
- `app/disk.py` is the same file in the backend and in every module. A test compares them.
- **The two web servers** have no Python: they write their size into `version.json` as they start.
- **The backend asks every 6 hours** and keeps one figure a day, the last (`disk_days`): about 25 short lines a day.
- **Kept 90 days by default**, like the memory. The parent types another number under the charts, from 7 days to 10 years
  (`memory_settings`, row `disk`).
  `MEMORY_SAMPLE_SECONDS=0` switches it off, together with the memory.

## What the figures don't say

- **The total is « at most ».** The images share their first layers (Linux, Python), which Docker keeps once and each container counts.
- **Not counted:** the scans and OneDrive folders (they are the household's own folders), Watchtower and the OneDrive engine (nothing
  can be asked of them), old images and the logs Docker keeps.
- A module that is off or doesn't answer has a gap that day.

## Not chosen

- **Access to Docker** for exact sizes: see ADR-0043.
- **The size of each table.** It needs an option that not every SQLite has. The documentation says what each table holds.
- **An alert.** First see what is normal, as for the memory.
