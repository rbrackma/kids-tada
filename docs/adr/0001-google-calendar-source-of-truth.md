# ADR-0001: Google Calendar as Source of Truth for Task Definitions

**Date:** 2026-08-31
**Status:** Superseded by ADR-0012
**Source:** [01-initial-architecture.md](../mindmap/01-initial-architecture.md)

## Context

This decision was based on an incorrect assumption that Google Tasks are linked to Google Calendar. Google Tasks has its own API and task-list model.

Options considered:
- Custom task admin UI (new tool to learn)
- Shared to-do app (task and scheduling separate)
- Google Calendar events (already in use)

## Decision

Superseded. See ADR-0012 for the Google Tasks source-of-truth decision.

```
Google Calendar = superseded external task source
```
