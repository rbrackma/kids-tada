# ADR-0025: Additive Schema Repair from Admin

**Date:** 2026-09-11
**Status:** Accepted

**See also:** [ADR-0024](0024-homework-undo.md) (the change that made this urgent) ·
[ADR-0002](0002-server-intermediary-pattern.md) (the trusted-network assumption this
has to respect) · [Enable homework](../how-to/enable-homework.md)

## Context

This project has never had a migration tool. `Base.metadata.create_all()` runs at
startup, which creates any table that does not exist yet — and that has been enough,
because every schema change so far has been a *new table*.

[ADR-0024](0024-homework-undo.md) broke that streak: it added two columns to
`homework_completions`, a table that already exists on any deployment running the
previous release. `create_all()` will never add them. The failure is not subtle — the
ORM selects a column SQLite does not have and every request touching that table returns
500:

```
sqlalchemy.exc.OperationalError: no such column: homework_completions.undone_at
```

This is not hypothetical. It happened during development, on a dev database, within
minutes of adding the columns.

The manual fix is two lines of SQL, but it has to be run inside the container, against
a database in a Docker volume, over SSH, by someone who happens to know that is what the
500s mean. The symptom ("homework is broken after the update") gives no hint of the
cause.

## Decision

Add a **bounded, additive** schema repair, exposed in Admin: the backend compares the
columns its own models declare against the columns the live database has, and issues
`ALTER TABLE ... ADD COLUMN` for the difference.

The constraints are the whole design:

- **It only adds columns.** Nothing is dropped, renamed, retyped or reordered, so it
  cannot destroy data. A column in the database that the models no longer declare is
  left alone.
- **The DDL comes from the project's own SQLAlchemy metadata, never from the request.**
  This matters more than it might look: the Admin app has no authentication
  ([ADR-0002](0002-server-intermediary-pattern.md) assumes a trusted home network). An
  endpoint accepting arbitrary SQL would be a remote-code-execution hole on the LAN. The
  worst an unexpected caller can do here is make the database match the code the server
  is already running — or nothing at all, since it is idempotent.
- **`NOT NULL` with no usable default is refused, not guessed.** SQLite cannot add such
  a column (there would be no value for existing rows), and inventing one is a migration
  decision. Those are reported as *blocked* so a human sees them rather than a silent
  partial success.
- **Missing tables are ignored** — that is `create_all()`'s job and it runs at every
  startup anyway.

The Admin section renders **only when the database is actually behind**, and shows the
exact statements before running them. When everything matches it is invisible, because
this is plumbing rather than something a parent should have to think about.

## Consequences

- The common upgrade case ("a release added a field") is now self-service, with the
  cause named, instead of a 500 whose meaning has to be inferred.
- This is explicitly **not** a migration tool and does not close
  [node 7](../../doc-as-code-architecture/#tech-architecture) of the architecture
  diagram. Type changes, new constraints, backfills and data migrations all still need
  Alembic or an equivalent. If a change ever needs one of those, the *blocked* list is
  where it will surface.
- Running it is safe but the database is still the household's only copy of its coin
  history, so the confirmation dialog recommends a backup. The operation is additive and
  reversible in the sense that it never removes anything — but "additive" is not the same
  as "impossible to regret".
- The Pronote module has its own SQLite database with the identical `create_all`
  limitation, and does **not** have this yet. Its schema has not changed since it
  shipped, so nothing is broken today; if one of its tables gains a column, the same
  repair belongs there.
