---
name: kiosk-cache-safe-changes
description: Use whenever you add, rename or change a field in data the screen kiosk (frontend/apps/screen) shows — homework, tasks, bonuses, rewards, screen time, timetable, grades, documents, config — or touch the kiosk's localStorage cache (saveCache/loadCache, ChildPanelCache). Stops a deploy from blacking out wall screens that still hold data cached by the previous version.
---

# Kiosk: cache-safe data changes

## Why this exists

The kiosk mirrors every successful poll into `localStorage` (`kiosk_cache_*`, see
"Local cache" in `frontend/apps/screen/src/App.tsx`) and, on the next page load, renders
that cached copy **before** any fresh data arrives. That cache was written by the
*previous* version. A field added in the new version is therefore `undefined` on the first
render after a deploy.

This has blacked out the wall screen twice:
- `folders` / `hints` on documents → fixed with `documentsFromCache`.
- `links` on homework (#82, v1.77.0) → `HomeworkLinkBadges` read `links.length` on cached
  items, React unmounted the whole tree, the kiosk showed only its dark background.
  Fixed with `homeworkFromCache`.

A fresh browser (dev machine, CI, Claude's browser pane) has **no** cache, so the bug never
shows up there. It only hits the real kiosk.

## Rules when you add or change a field the kiosk displays

1. **Normalise the cached shape.** Every cached view is read through a `xxxFromCache()`
   function that fills in defaults for every field (`documentsFromCache`,
   `homeworkFromCache`). When you add a field to a view type (`HomeworkItem`, `DocumentItem`,
   …), add its default there in the same change. If the view has no `FromCache` function
   yet, create one and use it in `ChildPanel`'s `useState(() => …)` instead of
   `initialCache?.data.x ?? EMPTY_X`.
2. **Treat new fields as optional at the edges.** Components that read a new field take it
   as optional with a default (`{ links = [] }: { links?: string[] }`). Backend types use
   `field?: T` and the fetch mapper does `field ?? default` — the backend can also lag the
   kiosk (rolling Watchtower updates).
3. **Never rename or change the type of a cached field in place.** Add a new field, or
   bump the cache key (e.g. `child_v2_${childId}`) so old entries are simply ignored.
4. **Keep `KioskErrorBoundary` around `<App />`** in `main.tsx`. It is the safety net
   (clears `kiosk_cache_*` and reloads once), not the fix — still do 1–3.

## Verify before you open the PR

Reproduce an "old kiosk" in the browser, not just a fresh load:

1. Start the screen app (`.claude/launch.json` → `screen`, port 12345) or open the
   deployed kiosk, and let it load once so the cache is filled.
2. In the console, strip the new field from the cache to mimic the previous version, e.g.:
   ```js
   const k = 'kiosk_cache_child_child1'
   const c = JSON.parse(localStorage.getItem(k))
   c.data.homework.items.forEach(i => delete i.links)   // ← your new field
   localStorage.setItem(k, JSON.stringify(c)); location.reload()
   ```
   (If nothing is cached yet, write a minimal entry by hand: `{ savedAt, data: { … } }`
   in the `ChildPanelCache` shape, plus `kiosk_cache_config` with one child.)
3. The kiosk must render the panel straight away — no dark screen, and no
   "Oups, l'écran a planté" boundary screen. `document.getElementById('root').innerHTML`
   must not be empty.
4. Clean up: remove the `kiosk_cache_*` keys you wrote.

Mention in the PR description that the stale-cache check was done.
