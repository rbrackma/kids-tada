# ADR-0006: Split-Screen Column Authorization

**Date:** 2026-08-31
**Status:** Accepted
**Source:** [03-functional-spec.md](../mindmap/03-functional-spec.md)

## Context

The screen is shared — both children see both task lists simultaneously. When a child taps a task, the server needs to know who is performing the action to enforce ownership and award coins to the correct child.

Options considered:
- Facial recognition (complex, privacy concerns, hardware cost)
- NFC badges (additional hardware, UX friction) — **rejected, not used**
- PIN entry (friction for young children)
- Spatial layout: tapping a column asserts identity

## Decision

The screen is divided into fixed vertical columns — one per child. Tapping any task in a column asserts the identity of the child assigned to that column. The server validates the asserted identity against the task's owner before completing the task or awarding coins.

```
┌────────────────────────────────────┐
│  👦 Child 1       👦 Child 2       │
│  (left)           (right)          │
│                                    │
│  ☐ Brush teeth    ☐ Tidy room     │
│  ☐ Get dressed    ☐ Pack bag      │
│  💰 24 coins      💰 18 coins     │
└────────────────────────────────────┘
```

Column assignment and colours are driven by the `CHILD_N_*` order in `.env`.

## Consequences

- No additional hardware required.
- A child tapping another column is rejected server-side — they gain no coins (ADR-0008).
- The layout is permanent; children learn which side is theirs.
- Physical separation provides informal deterrence without explicit authentication.
- No NFC hardware anywhere in this system.
