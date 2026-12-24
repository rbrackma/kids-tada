# ADR-0075: Plain HTTP at Home, and a Tunnel for Those Who Want More

**Date:** 2026-12-23
**Status:** Accepted

**See also:** [How to encrypt what crosses your Wi-Fi](../how-to/encrypt-home-traffic.md) · [Security](../security.md) ·
[ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md) (the optional code of Admin) ·
[ADR-0084](0084-https-at-home-with-lets-encrypt.md) (how HTTPS could work, proposed)

## Context

Passwords are encrypted in the databases (ADR-0069, ADR-0071), and travel over HTTPS to the school or Giphy. One stretch
is open: from the parent's phone to the NAS, over `http`. Somebody on the home Wi-Fi who records traffic can see a
password while it is typed in Admin, and everything the kiosk shows.

## Decision

- **Kids-TaDa stays on `http` at home, and says so** in the FAQ and the security guide. This risk is accepted.
- **Whoever wants it closed uses a tunnel** (Tailscale, WireGuard) between their phone and the NAS. It encrypts every
  port at once, and needs no certificate and no change in Kids-TaDa.

## Why not HTTPS now

| Option | Why not |
|---|---|
| **Synology's reverse proxy with a certificate** | The pages called the backend and modules on ports 8000 to 8008, and each would have needed its own HTTPS port. Solved since by [ADR-0084](0084-https-at-home-with-lets-encrypt.md), step 1; the certificate remains |
| **A public certificate (Let's Encrypt)** | Needs a name on the internet for a NAS that shouldn't be on it, and a renewal every few months. When a renewal fails, the kiosk goes blank |
| **A home-made certificate** | Every phone and tablet must be told to trust it, or shows a warning. Teaching a family to tap through security warnings is worse |
| **A shared key in the page** | The page carrying the key arrives over the same `http`. Who can read the password can read the key, or change the page |

## What would make HTTPS practical

One address for everything, so that one certificate is enough. Built on 2026-12-24, and the module ports are closed
(ADR-0084, step 1). What is left is the certificate.

## Consequences

- Without a tunnel, a password can be seen on the Wi-Fi during the seconds it is typed.
- With a tunnel, the browser still says « Not secure »: it doesn't know about it.
- The how-to for a proxy in the Synology guide is gone: the pages could not work that way.
