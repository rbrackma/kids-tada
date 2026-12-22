# ADR-0017: Admin-Editable Giphy Keywords, Overriding .env at Runtime

**Date:** 2026-09-07
**Status:** Superseded by [ADR-0068](0068-giphy-connected-from-admin.md) (2026-12-23): the keywords are no longer in `.env` at all

## Context

Each child's celebration-GIF search terms live in `CHILD_N_GIPHY_KEYWORDS` in
`.env` (see `backend/app/services/gifs.py`, ADR for the daily download itself
predates this doc). A parent who wants to change a child's interests today has
to edit the NAS's `.env` file by hand and restart the backend container —
`.env` changes are never hot-reloaded (`.env.example`'s own header says so).

Worse, `.env` is bind-mounted **read-only** into the backend container
(`compose.yml`: `./.env:/app/.env:ro`), specifically so the app can't
accidentally corrupt a file that also holds Google OAuth file paths and the
Giphy API key. That means the backend has no way to persist a keyword change
back to `.env` even if it wanted to — any in-memory edit would vanish on the
next restart, and Watchtower (`compose.yml`) restarts these containers
automatically whenever a new image is published.

The Admin app already lets a parent manage other day-to-day settings (coin
bonuses, rewards, GIF keep/discard decisions) without touching `.env` at all,
by storing them in the SQLite DB instead. Giphy keywords should work the
same way.

## Decision

Add a `child_settings` table (`backend/app/models.py::ChildSetting`), keyed by
`child_id`, holding an optional space-separated `giphy_keywords` override.
This table lives in the same `kids-data` Docker volume as the rest of the
database — unlike `.env`, that volume is fully read/write and untouched by a
restart or redeploy.

Resolution logic (`backend/app/services/child_settings.py::effective_giphy_keywords`):
a missing row means "no override — use `CHILD_N_GIPHY_KEYWORDS` from `.env`";
a present row (even one holding an empty string, meaning a parent explicitly
cleared it) takes precedence. `.env` keeps acting as the initial/default
value for a newly configured child; the DB only ever holds an explicit
parent-made change.

The daily download job (`run_daily_gif_download`) and its per-child helper now
resolve keywords through this function instead of reading `ChildConfig.giphy_keywords`
directly, so an override takes effect on the very next scheduled run — no
restart required.

Three endpoints expose this to the Admin app (`backend/app/api/gifs.py`):

- `GET /children/{id}/giphy-keywords` — effective keywords + whether they're
  an override or the `.env` default.
- `PUT /children/{id}/giphy-keywords` — sets an override.
- `DELETE /children/{id}/giphy-keywords` — clears the override, reverting to
  the `.env` default.

The Admin app (`frontend/apps/admin/src/App.tsx::GiphyKeywordsManager`) shows
one editable text field per child, pre-filled with the effective keywords,
with a "reset to .env default" button that only appears once an override is
active.

## Consequences

- A parent can change a child's Giphy interests from the Admin app at any
  time, and it survives container restarts and Watchtower redeploys — no NAS
  file editing required.
- `.env` remains the place to configure a *new* child's starting keywords;
  the DB only stores deviations a parent has actively made, keeping `.env` the
  readable source of the original setup.
- No change to the read-only `.env` bind mount was needed — the fix works
  entirely through the already-writable `kids-data` volume, so the mount's
  existing safety property (the app can never corrupt `.env`) is preserved.
