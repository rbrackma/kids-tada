# ADR-0021 — Kiosk Offline Resilience

**Status:** Accepted
**Date:** 2026-09-09

## Context

The kiosk (Screen app) is a browser tab left open on a wall-mounted display,
polling the backend continuously. Two distinct failures both left it
unusable:

1. If the LAN/NAS itself is unreachable, a hard refresh has nothing to load —
   the browser shows its own offline error before any of this app's own code
   ever runs.
2. Even when the page itself loads, every child panel silently kept its last
   in-memory state on a failed poll with no indication anything was wrong —
   fine for a brief blip, but on a hard refresh (memory gone) or a longer
   outage, it either goes blank or keeps showing numbers with no hint they
   might be minutes or hours old.

## Decision

Two independent layers, addressing each failure:

- **App shell (`frontend/apps/screen/public/sw.js`):** a minimal service
  worker, network-first for same-origin GET requests, falling back to the
  last cached response — and to the cached `index.html` for a failed
  navigation — when the network is unreachable. Deliberately ignores
  cross-origin requests (the backend API) entirely; this only exists to keep
  a hard refresh from failing outright.
- **API data (`App.tsx`'s `saveCache`/`loadCache`):** every successful poll
  (children config, and each child's tasks/bonuses/rewards) is mirrored into
  `localStorage` with a timestamp. Component state hydrates from this cache
  in its `useState` initializer, so a fresh mount (i.e. any reload) shows the
  last known data immediately instead of blank panels while a fetch that may
  never resolve is still in flight. A `stale` flag — true from the moment
  data is known to be either cache-hydrated or from a failed poll, cleared
  only by the next successful one — drives a persistent per-child "⚠️ Pas à
  jour depuis HH:MM" badge, so stale data is never presented as if it were
  live.

The existing top-level "Problème réseau" badge (health-checked every 60s)
now also runs its check once immediately on mount, rather than waiting for
the first interval tick — otherwise a refresh during an outage showed no
top-level signal at all for up to 60 seconds, even though the per-panel
badges already knew.

## Consequences

- Countdown state (ADR-0020) is deliberately *not* cached this way — it's a
  live, second-by-second mechanic tied to a real deadline; showing a stale
  cached countdown after a reload would be actively misleading, so it's
  simply absent until a live poll succeeds again.
- `localStorage` failures (private browsing, quota) are swallowed —
  offline resilience is a nice-to-have layered on top of the live path,
  never allowed to break it.
- Every screen still reads from the *same* backend as before; nothing here
  changes what's authoritative, only what's shown while that source is
  temporarily unreachable.
