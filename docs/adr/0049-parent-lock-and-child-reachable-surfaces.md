# ADR-0049: Parent Lock, Closed Module Ports, and a Safe "Renew" QR on the Kiosk

**Date:** 2026-12-12
**Status:** **Proposed — future improvement, not built.** Written down at the household's
request; judged too large to do alongside the Steam module (ADR-0048).

**See also:** [ADR-0075](0075-no-https-at-home-a-tunnel-instead.md) (plain `http` at home, the risk accepted) ·
[ADR-0043](0043-admin-modules-panel-and-tabs.md) (Admin has no authentication, by
design so far) · [ADR-0046](0046-screen-time-rewards-and-family-link.md) (Family Link module) ·
[ADR-0048](0048-steam-playtime-rewards.md) (Steam module)

## Context

The household wants the **kiosk** to show when a provider's sign-in has expired (Steam's token,
Family Link's cookie), and to make renewing it as easy as possible: tap the icon on the kiosk, get
a QR code, and the parent's phone lands where the renewal happens.

The concern is a **"child QR redirection" backdoor**. A child may run the kiosk on their own phone
(through Family Link). The child scans or opens that QR code, lands in Admin, and since Admin has
no login, can change anything.

What a check of the current deployment (December 2026) showed is that **the QR code is not what
creates the hole**. From any device on the home Wi-Fi, today, with no QR at all:

| Port | What answers | What a child could do |
|---|---|---|
| `:9999` | Admin | Everything Admin can: coins, rules, rewards, Steam limits |
| `:8000` | Backend API, 73 routes, none authenticated | The same, without the page |
| `:8005` | Steam module (`POST /grant`, `PUT /people/{child}/today`, `/admin/*`) | Give themself unlimited Steam time today; replace the parent's sign-in |
| `:8004` | Family Link module (`POST /grant`, `/admin/cookie`) | Grant themself screen time; break the cookie |
| `:8001`–`:8003` | Pronote, classify, storage modules | Read school data; file or trash scans |

So hiding or obfuscating the Admin link would be security by obscurity. Parent actions need a
**parent secret**. The kiosk QR can then simply *point* to the renewal page, carrying no secret.

## Proposal (three layers)

### Layer 1: close the module ports (small, high value)

- Stop publishing the module ports to the LAN: Steam, Family Link and Pronote first. The backend
  reaches them inside the compose network by container name; nothing else needs them.
- Move the Steam QR sign-in page (`/admin/login`) and Family Link's cookie paste behind the
  backend, under the parent lock (layer 2).
- **Steam:** after a QR sign-in, accept it only if the account is an **adult** (role 1) of the
  family that contains the configured children. Otherwise a child approving with their own Steam
  app could replace the parent's sign-in.
- Classify and storage are called directly by Admin today, so they need a backend proxy first: a
  second step.

### Layer 2: a parent lock on Admin and the parent-only API (the real fix)

- **The secret:** a parent PIN of 6 or more digits (or a passphrase), stored **hashed** in `.env` by
  a small script. It is never set from a UI, so a child can't set it first.
- **Unlocking:** `POST /auth/login` checks it and returns a signed token, valid 30 days, one per
  device.
  - Admin keeps it in its own `localStorage`, which is per origin, port included, so the kiosk
    page can never read it.
  - Admin sends it as an `Authorization` header.
- **Route audit:** all backend routes are sorted into **kiosk** (open: read today's tasks, tick a
  task, claim a reward or bonus, the documents strip…) and **parent** (everything else, which
  answers 401 without the token). A test fails when a new route is added without being sorted.
- **Brute force:** 5 wrong attempts lock the PIN for 15 minutes.

### Layer 3: the expiry icon and the "renew" QR on the kiosk

- A kiosk-safe endpoint (`GET /kiosk/alerts`) returns only `ok | expiring | expired` per provider:
  never a token, an account name or a URL.
- When one isn't `ok`, the kiosk header shows a small **🎮⚠️** or **📱⚠️**. Tapping it shows *"Demande
  à Papa ou Maman de scanner"* and a QR code.
- The QR code is a **plain deep link** to Admin's renewal page (`…:9999/#renew/steam`), with no
  secret in it. A child who scans it lands on the PIN screen and gets no further.
- **Steam renewal:** after the PIN, a button opens the Steam app on the parent's phone to approve
  the sign-in, which is a second barrier. To check: that Steam's `s.team/q/…` link opens the Steam
  app on a phone. If it doesn't, fall back to showing the QR, for scanning from another screen.
- **Family Link renewal can't be one tap:** Google cookies can only be exported from a desktop
  browser. The QR code leads to Admin's Family Link page with the steps to do on the PC.
- Kiosk cached data must stay cache-safe (`.claude/skills/kiosk-cache-safe-changes`).

### A skill to keep it that way

`.claude/skills/child-reachable-surfaces`, to load whenever a change touches anything a child's
device can reach: a kiosk link or QR code, a new endpoint, a published port, a module's admin page.
Its checklist:

- **No secret in a link or QR code.** A QR code is a pointer; the parent proves who they are on
  arrival.
- **Every parent action goes through the parent lock.** A new route is classified kiosk or parent,
  and the test enforces it.
- **No module port is published to the LAN.**
- **A test proves the kiosk side gets 401** on parent routes.
- **The scenario is written out:** "the child scans the QR code / opens the URL / guesses the
  port: what do they see, and what can they change?"
- **Third-party sign-ins** (Steam, Google) check that the account belongs to a parent.

## Built since (December 2026)

- **Layer 1, partly:** the Steam module keeps a QR sign-in only if it's an adult of the
  children's family (ADR-0048, "renewing the sign-in from the kiosk"). Module ports are still
  published.
- **Layer 3, for Steam:** the kiosk's ⚙️ with the state and the renewal QR code. It's safe without
  the parent lock, because completing it needs a parent's Steam app *and* passes the adult check,
  and the kiosk never links into Admin. Family Link renewal on the kiosk is not built (its cookie
  can't be renewed from a phone).
- **The one change a child's screen may make:** the database update after a new version
  ([ADR-0025](0025-additive-schema-repair.md), "From the kiosk"). It only adds what the running
  code declares, deletes nothing and does nothing when pressed twice, so a child pressing it
  does what the parent would have done.

## Consequences (if built)

- Admin asks for a PIN once per device every 30 days.
- The kiosk stays login-free.
- The household's biggest real exposure today (module ports, an unauthenticated API) is closed
  regardless of the QR feature.
- Layer 2 is the largest piece: every Admin `fetch` goes through one wrapper, and all routes are
  audited.

## Until then: the known risk

With ADR-0048 deployed, a child on the home Wi-Fi who finds port `8005` can raise their own Steam
time. The only protection today is that nobody tells them the port. The quickest partial fix is
layer 1, which can be done on its own.
