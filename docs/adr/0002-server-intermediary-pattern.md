# ADR-0002: Server Intermediary Pattern

**Date:** 2026-08-31
**Status:** Accepted
**Source:** [01-initial-architecture.md](../mindmap/01-initial-architecture.md)

## Context

The child screen could call the Google Tasks API directly. However, this would require Google OAuth credentials on the Raspberry Pi, tightly couple the display to Google's API rate limits, and give the screen implicit write access to task data.

## Decision

All Google Tasks API calls happen exclusively on the server. The screen and admin app only talk to our backend — never to Google directly.

```
Google Tasks API → Server → Screen
Google Tasks API → Server → Admin app
```

The server maintains a local cache of task occurrences populated from Google Tasks polling.

## Consequences

- Google OAuth credentials exist only on the server.
- The screen continues displaying cached tasks during transient internet outages.
- A single sync loop serves both client apps.
- The screen hardware cannot modify Google Tasks by design — not just by convention.
- Adding other task providers in the future only requires server-side changes.
