# ADR-0009 — Time-of-Day Task Contextual Highlighting

- **Status:** Superseded by ADR-0012
- **Date:** 2026-08-31

## Context

Google Tasks is the task source and this integration does not expose Calendar event timestamps. The time-of-day classification described below is therefore not a valid current contract.

## Decision

Superseded. A future time-of-day design must be based on a task source that provides the required timing data.

## Historical Design: Four-band contextual luminance

Divide the day into named bands and classify every task into one. The child's panel renders each band differently so the "right now" tasks jump out.

### Time bands (configurable in `.env`)

| Band | Hours (default) | Label | Icon |
|------|-----------------|-------|------|
| Matin | 06:00 – 12:00 | matin | ☀️ |
| Après-midi | 12:00 – 17:00 | après-midi | 🌤 |
| Soir | 17:00 – 21:00 | soir | 🌙 |
| Nuit | 21:00 – 06:00 | nuit | 💤 |

### Task classification rules

1. **Timed event** (`start.dateTime`): assigned to whichever band its start hour falls in.
2. **All-day event** (`start.date`): treated as belonging to the **current** band so it is always visible.

### Visual treatment per state

| State | Opacity | Border | Extra |
|-------|---------|--------|-------|
| Current band, incomplete | 100 % | 3 px solid child accent | Subtle pulse ring |
| Future band (today), incomplete | 65 % | 1 px dashed grey | Band label badge |
| Past band, incomplete | 100 % | 3 px solid `#f59e0b` (amber) | ⚠ badge |
| Completed (any band) | 35 % | None | Strikethrough |
| All-day | 100 % | 2 px solid child accent | No band label |

### Section headers in the panel

Tasks are grouped under their band header (☀️ Matin · 🌤 Après-midi · 🌙 Soir). Bands with no tasks are hidden. The current band header is visually emphasised (larger font, coloured background strip).

## Consequences

- Children immediately see which band is active and which tasks belong to it.
- Parents see the same grouping on the admin view (read-only).
- The server must return `start_time: str | None` (ISO8601) alongside each `TaskOccurrence`. All-day events return `null`.
- Band boundaries are configurable so the family can shift them (e.g. afternoon starts at 13:00 on weekends). *(Future work — hard-coded for now.)*

## Alternatives considered

- **Countdown timers per task** — Too stressful; gamification-negative for young children.
- **Single "Now" badge on one task** — Too prescriptive; children should choose order within a band.
- **No grouping, just colour dots** — Too subtle; pre-literate children need bold spatial separation.
