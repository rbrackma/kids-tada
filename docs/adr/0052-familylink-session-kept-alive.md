# ADR-0052: Keeping the Family Link Session Alive, and Renewing It from a Phone

**Date:** 2026-12-13
**Status:** **Accepted** for part 1 (built); part 2 **proposed**, pending a test on the parent's
phone.

**See also:** [ADR-0046](0046-screen-time-rewards-and-family-link.md) (the Family Link module and
its cookie) · [ADR-0048](0048-steam-playtime-rewards.md) (the kiosk's ⚙️, and Steam's parent-only
QR sign-in, the model for part 2) · [ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md)
(what a child's screen may do) · [Enable Family Link](../how-to/enable-familylink.md)

## Context

The module talks to Google with a copy of the parent's browser cookies (ADR-0046). In practice a
pasted cookie stopped working after about **30 minutes**, and renewing it takes a Windows PC,
PowerShell and a debug Edge window. That isn't sustainable.

Two causes, likely both at play:

- **The module never refreshed the session.** A browser signed in to Google swaps its
  `__Secure-1PSIDTS` / `__Secure-3PSIDTS` cookies for fresh ones every 10–20 minutes, by calling
  `accounts.google.com/RotateCookies`, and keeps what Google sends back. The module only *read*
  its copy, which goes stale, and Google drops it. Projects that drive Google web apps the same
  way (gemini-webapi, notebooklm-py) rotate for this reason and keep sessions for weeks.
- **Hardware-bound sessions.** Chrome 146 on Windows (2026) ties Google's session cookies to the
  PC's security chip ("Device Bound Session Credentials"): only that PC can renew them. A copy
  taken from such a browser can't be kept alive anywhere else. Whether the Edge used for the
  export does the same isn't known.

## Decision

### Part 1 — the module rotates the session itself (built)

- **Every `FAMILYLINK_COOKIE_ROTATE_SECONDS` (default 600, `0` turns it off)** the module calls
  `RotateCookies` with the cookies it holds and writes the refreshed values back into its cookie
  file (`app/services/cookie_keeper.py`). Only values change; a cookie Google deletes is never
  written back empty. The file is replaced atomically.
- **Outcomes are logged with the cookie's age**, from the time it was pasted
  (`<cookie file>.pasted-at`): *Google session refreshed (…) (pasted 2 h 05 min ago)*, *Google
  refused to refresh the session (pasted 34 min ago)*. The health check's "just stopped working"
  line carries the age too. The container's log becomes the measurement of how long a paste
  really lasts. Values are never logged, only cookie names.
- **The renewal guide adds one step:** close the export browser window after sending the cookie,
  without signing out, so the module is the only one rotating that session.

### Part 2 — renew from the phone (proposed)

If part 1 isn't enough, or the PC route stays too heavy, the renewal moves to the phone, with no
app of our own:

1. The kiosk's ⚙️ → Family Link shows a QR code to a short page served by the kiosk on the home
   network.
2. **One time:** install Firefox for Android and a cookie-export add-on (Cookie-Editor, or
   Android Cookie Importer).
3. **Each renewal:** in a Firefox private tab, sign in at `familylink.google.com` with the parent
   account; the add-on copies the cookies to the clipboard; close the tab without signing out.
4. Back on the kiosk page, **Coller**. The backend passes it to the module, which keeps it only
   if Google confirms the account is a parent of the configured children (same rule as the Steam
   QR sign-in, ADR-0048). The page never shows a cookie back. A child pasting their own account
   changes nothing.

Firefox doesn't bind Google's cookies to the hardware, so a phone export should be one the
module can keep alive.

**First, a test on the parent's phone:** the add-on listings disagree on whether their export to
the clipboard works on Android. Nothing in part 2 is built until it does.

**Rejected: an Android app of our own.** Google blocks sign-in inside an app's embedded browser
view, and a sideloaded app is one more thing to build, install and keep working.

## Consequences

- One small outgoing call to `accounts.google.com` every ten minutes.
- The cookie file's format may change on the first rotation (to a single `name=value; …` line),
  which the module already reads.
- A rotation that Google refuses means the session is over; the existing health check and the
  kiosk's 📱⚠️ report it as before.
- **Not addressed:** how long Google lets a rotated session live. Part 1's log lines will say.
