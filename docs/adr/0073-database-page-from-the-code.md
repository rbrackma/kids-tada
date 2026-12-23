# ADR-0073: A Database Page, Written From the Code

**Date:** 2026-12-23
**Status:** Accepted

**See also:** [the page](../../doc-as-code-database/) · [Security](../security.md) ·
[ADR-0069](0069-passwords-in-the-database-are-encrypted.md) and
[ADR-0071](0071-school-logins-entered-in-admin.md) (what is encrypted)

## Context

The specifications say what Kids-TaDa does, the architecture page how it is built. Nothing said what it keeps: 60
tables in 8 database files. A parent who wonders whether a stolen file gives a password away had to read the code.

## Decision

- **A third page,** `doc-as-code-database/`, beside the other two and linked from the same places: the kiosk's
  « Aide », Admin's menu, the README.
- **It opens with the parents' question:** what is encrypted, with which key, and what a stolen file shows.
- **One diagram per subject** (tasks, screen time, Pronote…), not one of 60 tables. Clicking a table shows its columns.
  Mermaid can't make these diagrams clickable, so the page does it.
- **Written by a script.** `scripts/database_docs.py` reads the tables from the models. What they are *for* is in
  `descriptions.toml`, in plain words.
- **A test keeps it true.** The backend's tests fail when a table or column isn't explained, or when the page is out
  of date. They also fail when a column's name sounds like a password and it isn't encrypted, in any module.
- **Links SQLite doesn't know about are drawn dashed:** between two files, or never declared in the models.

## Alternatives

- **By hand, like the other two pages:** wrong after the first new column.
- **A tool that reads a real database** (SchemaSpy, tbls): shows columns, not what they mean, and misses the links
  between files.

## Consequences

- A new column needs one more line: what it is for. Then `python scripts/database_docs.py`.
