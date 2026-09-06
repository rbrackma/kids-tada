# ADR-0004: Per-Child Google Calendars

**Date:** 2026-08-31
**Status:** Superseded by ADR-0012
**Source:** [01-initial-architecture.md](../mindmap/01-initial-architecture.md)

## Context

This decision depended on per-child Google Calendar IDs, which are no longer used.

1. Parse child name from event title (fragile, requires naming conventions)
2. Use Google Calendar extended properties on each event (requires API writes to set up)
3. Dedicated calendar per child (calendar ID → child identity)

## Decision

Superseded. See ADR-0012 for mapping Google Tasks list-title prefixes to children.

