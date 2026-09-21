# ADR-0035: Container, Service and Volume Naming — `kids-tada-<role>`

**Date:** 2026-09-20
**Status:** Accepted

**Amended 2026-09-21 by [ADR-0042](0042-image-names-follow-container-names.md):** the images on GHCR are now named like their containers (struck through below), and the classifier's container, volume and image are `kids-tada-scanner-classifier`, not `kids-tada-classify`.

**See also:** [Upgrading from the old container names](../how-to/migrate-nas-deployment.md#upgrading-from-the-old-container-names) ·
[ADR-0022](0022-pluggable-homework-provider-module.md), [ADR-0030](0030-scan-to-nas-module.md),
[ADR-0032](0032-classify-service-and-filing.md) (the modules whose containers are renamed)

## Context

The containers were named for their job in one word — `backend`, `screen`, `admin`, `pronote`,
`scan`, `classify` — and Watchtower had no name at all, so Docker called it
`kids-tada-watchtower-1`. That was fine while this was the only thing on the machine. It is a
Synology NAS: it runs other Docker projects too, and `docker ps` showing `admin`, `backend` and
`scan` says nothing about whose they are and invites a collision the day another project picks
the same word.

The data volumes had a second, quieter problem. `compose.yml` named them `kids-data`,
`pronote-data` and `classify-data` without a `name:`, so Compose silently prefixed the *directory
name* — the real volume was `<directory>_kids-data`. Moving the deployment to another directory
started the backend on a new, empty database and orphaned the household's coins
([the guide](../how-to/migrate-nas-deployment.md) had to exist for exactly this).

## Decision

**One convention: `kids-tada-<role>[-<technology>]`.** The compose *service* has exactly the
same name as its container, so `docker compose logs X` and `docker logs X` never need
translating, and a container's hostname on the Compose network is its name.

| Old container | New container / service | Data volume |
|---|---|---|
| `backend` | `kids-tada-backend` | `kids-tada-backend-data` (was `kids-data`) |
| `screen` | `kids-tada-kiosk-ui` | — |
| `admin` | `kids-tada-admin-ui` | — |
| `pronote` | `kids-tada-school-pronote` | `kids-tada-school-pronote-data` (was `pronote-data`) |
| `scan` | `kids-tada-scanner-scansnap` | — |
| `classify` | `kids-tada-classify` | `kids-tada-classify-data` (was `classify-data`) |
| `kids-tada-watchtower-1` | `kids-tada-watchtower` | — |

The technology suffix appears where it is what distinguishes the container (`-pronote` — another
country's school system would be a sibling — and `-scansnap`), not everywhere.

**Volumes are named `<container>-data` and pinned with `name:`.** Their real name is then
exactly that, whatever directory the stack runs from, so moving a deployment can no longer
orphan its data. A test asserts each volume is declared, pinned, used, and named after the
container that mounts it.

**What is deliberately *not* renamed:**

- ~~**The images on GHCR** (`ghcr.io/rbrackma/kids-tada/backend`, `/screen`, `/admin`, …). They are
  published packages with their own visibility settings, and CI builds them under those names;
  renaming a container changes none of that.~~ *Amended (ADR-0042): they are renamed too, so an image
  and its container share one name.*
- **The feature profiles** (`scan`, `classify`). They name a *feature*, and
  `COMPOSE_PROFILES=scan,classify` already sits in households' `.env` files.
- **Ports** and the internal `provider` value of the homework API.

**Everything that refers to a name was moved with it, and is tested.** Names in a compose file
refer to each other in ways that fail *silently*, so `backend/tests/unit/test_compose.py` checks
that: every container is `kids-tada-*` and matches its service; **Watchtower's list is exactly
the app containers** (it matches by container name, so a missing one is a container that is never
updated again, with no error); `depends_on` targets exist; every `http://host:port` used between
containers names a real container that listens on that port; and the image names are unchanged.

**The documents switch no longer depends on a hostname a household typed.** The backend's
`DOCUMENTS_PROVIDER_URL` is now supplied by compose:
`${DOCUMENTS_PROVIDER_URL:+http://kids-tada-classify:8002}` — any non-empty value in `.env`
turns the feature on and compose fills in the current address; empty leaves it off. A `.env`
written before the rename (`http://classify:8002`) therefore keeps working rather than pointing at
a hostname that no longer exists and quietly hiding the strip. It mirrors how
`HOMEWORK_PROVIDER_URL` is already overridden in compose.

**Existing deployments migrate with a script that cannot lose data.**
`scripts/migrate-container-names.sh`, run once on the NAS before the first `up -d`, stops the old
containers gracefully (SQLite must not be copied while the backend has it open), copies each old
volume into its new one, and **verifies each copy by checksum**. It never deletes an old volume
(it prints the command), never overwrites a new volume that already has data (so re-running is
safe), stops rather than guess if an old volume name is ambiguous, and supports `--dry-run`.

## Consequences

**Good**

- `docker ps` on a shared NAS says whose containers they are, and names line up across
  `docker`, `docker compose`, Watchtower, the docs and the Admin app's own error messages.
- Volumes no longer depend on the directory. The trap in the old migration guide is closed for
  every deployment from here on.
- The silent-failure cases (Watchtower's list, a stale hostname, a volume renamed without its
  container) are now caught by a test instead of by a kiosk that stops updating.

**Costs and risks**

- **Every existing deployment needs the one-time migration**, and is down while it runs — the
  kiosk is offline from the moment the old containers stop until the new ones are up, which for a
  small database is about a minute, plus the copy.
- **The old volumes stay on disk** until the household removes them, on purpose. They cost only
  space, and they are the rollback.
- **Nothing here was run against a real Docker.** The migration script was exercised against a
  stand-in `docker` that keeps volumes as directories (dry-run, the verified copy, idempotence,
  refusing to overwrite, ambiguity, a deliberately corrupted copy, stop-before-copy), and
  `compose.yml` was parsed and checked, but neither has run on the NAS. The
  `${VAR:+word}` interpolation needs Docker Compose v2, which DSM 7.2's Container Manager ships;
  that was not confirmed on the household's machine.
- **Older ADRs and parts of the architecture diagrams still use the old names.** ADRs describe the
  system as it was when written and are left as they are. The diagrams were already behind the code
  (they show four containers and predate the homework, scanner and classifier modules); only the
  renamed volumes, the compose service label and Watchtower's list were corrected.
- **The names are longer to type.** `docker compose logs kids-tada-scanner-scansnap` is the price of
  a name that is unambiguous on a shared host.
