# ADR-0048: Steam as a Second Screen-Time Provider — Account-Wide Playtime, Its Own Module

**Date:** 2026-12-12
**Status:** Accepted, and verified against a real Steam Family (see "Spike results"). The
`kids-tada-steam` module and the backend's `steam` provider are built, off by default. Switching
on `STEAM_PROVIDER_URL` is the household's call.

**See also:** [ADR-0046](0046-screen-time-rewards-and-family-link.md) (screen-time rules, the provider
seam, the Family Link module this one copies) · [ADR-0043](0043-admin-modules-panel-and-tabs.md)
(module status panel) · [How the Steam connection works](../how-to/steam-connection-explained.md)
(for parents) · [Set up a Steam Family](../how-to/set-up-steam-family.md) ·
[Enable the Steam module](../how-to/enable-steam.md) · [Spike runbook](../spikes/steam-playtime-spike.md)

## Context

ADR-0046 built screen-time rewards behind a provider seam and named Steam as the next provider. The
household's children play on Steam, supervised with **Steam Families** (the 2024 system: one
Family, adults and children, daily playtime limits per child), with a limit on every day.

What we knew before building (December 2026):

- **Valve publishes no API for Steam Families.** Steam's own family-management UI calls
  undocumented Web API services on `api.steampowered.com`, chiefly `IParentalService`. Message
  shapes come from the community protobuf dumps
  ([SteamDatabase/Protobufs](https://github.com/SteamDatabase/Protobufs)).
- **Someone had already done it.** [ha-steam-parental](https://github.com/nathanloehlein/ha-steam-parental)
  (MIT, a Home Assistant integration) reads and writes Steam Families playtime, including "add
  minutes to today's cap". Its findings shaped this design (sign-in, wire format, day order).
- **Limits are account-wide, never per game.** No playtime message carries an app id. The only
  per-game control is an allow/block list.
- **A child's settings** (`ParentalSettings`) hold a weekly schedule (`playtime_restrictions`: 7
  days, each with `allowed_daily_minutes` and a 48-bit half-hour mask of allowed hours) and a
  **one-day override** (`temporary_playtime_restrictions`: one day's values plus `rtime_expires`).
- **Sign-in.** A browser sign-in leaves a refresh token in a cookie, but
  `GenerateAccessTokenForApp` **refuses web and desktop-client refresh tokens**. Only a
  **MobileApp** one can mint access tokens over the Web API, which several projects report
  independently. A copied browser cookie would therefore die within a day. A QR sign-in as the
  mobile app, approved in the parent's Steam app, gives a refresh token of about 200 days that
  keeps minting access tokens.

## Decision

Same three steps as ADR-0046, reusing everything it built.

### Step 1 — a `steam` provider

One more entry in `INCENTIVE_PROVIDERS`: **Steam**, fields *Compte* and *Jeu*. Rules, claiming
and Admin's manual "to grant" list work unchanged.

- **A Steam reward is "N more minutes of Steam today", on the whole account.** The household chose
  this over "unblock one game for the day". The rule's *Jeu* is a label only. The kiosk card says
  so honestly ("30 min de jeu Steam (Minecraft)") and shows 🎮 instead of 📱. It reads the
  reward's `provider`, which a kiosk cache from the previous version lacks, so it defaults to
  📱 (`screenTimeFromCache`).
- **No catalog dropdown.** `IncentiveProvider.catalog` is true only for Family Link, and
  `IncentiveProvider.url_setting` names each provider's own switch: `FAMILYLINK_PROVIDER_URL` never
  turns Steam on, and `STEAM_PROVIDER_URL` never turns Family Link on.

### Step 2 — spike against the real Steam Family

[`scripts/steam_spike.py`](../../scripts/steam_spike.py) reuses the module's own client; the
[runbook](../spikes/steam-playtime-spike.md) lists the steps. Results below.

### Step 3 — `kids-tada-steam` module

Same shape and contract as `kids-tada-familylink` (`modules/steam`, port **8005**, profile
`steam`, volume `kids-tada-steam-data`).

- **Sign-in: a QR code, approved in the Steam mobile app.** `/admin/login` is a one-button page:
  1. the module calls `BeginAuthSessionViaQR` as the mobile app and shows the code;
  2. it polls `PollAuthSessionStatus`, following the code if Steam rotates it;
  3. once the parent approves on their phone, it stores the refresh token in a file on its own
     volume.

  Access tokens (about a day) are derived and kept in memory. No password, no cookie, nothing in
  `.env`, no `*_INITIAL_*` seed. It replaces the cookie paste Family Link still needs.
- **Wire format: protobuf** (`input_protobuf_encoded`), with a small encoder of our own
  (`protobuf_lite.py`). It keeps unknown fields byte-for-byte, because a write sends the child's
  whole settings back.
- **`POST /grant {reward_id, child, minutes, device?, app?}`**, keyed on `reward_id`:
  1. read today's effective limit, a running override first, so two rewards add up;
  2. write `temporary_playtime_restrictions` = *limit + minutes*, the same allowed hours,
     expiring at local midnight (`STEAM_GRANT_METHOD=temporary`, the default);
  3. **read it back**, and fail (502) if Steam doesn't show it. The reward then stays in Admin's
     manual list.

  Steam drops the override at midnight, so nothing is restored and a NAS reboot can't leave a
  child unlimited. With no limit today, there's nothing to raise: the grant is recorded and Steam
  is left untouched.
- **Fallback method `weekly`:** raise today's entry of the weekly schedule, which is what
  ha-steam-parental does, and restore it after midnight on a timer. If a parent changed that
  day's cap since, their value wins. It was built for the case where Valve stops honouring the
  override, but was **not run against a real family here**.
- **Health:** `/health` reports `sign_in_valid` and `sign_in_days_left`. Admin's module panel
  warns when the sign-in stops working, **14 days before** it expires, and when the container
  runs but `STEAM_PROVIDER_URL` is empty. `GET /admin/family` lists members and roles for setup.

## Spike results (step 2)

Run on 2026-12-12 against the household's real Steam Family: one adult, one child, a limit on
every day. Every write expired by itself within 15 minutes; nothing was left changed.

| Question | Result |
|---|---|
| QR sign-in as the mobile app | ✅ Approved from the Steam app. The refresh token is valid about **7 months**. Steam Guard had to be set up on the parent's phone first, once: phone number, email confirmation, SMS code. |
| Refresh token mints access tokens | ✅ `GenerateAccessTokenForApp` works with the mobile-app refresh token. |
| Family listing | ✅ `GetFamilyGroupForUser`, but only as **GET**: a POST answers HTTP 405. Roles: **1 = adult, 2 = child**. |
| Reading a child's settings | ✅ The schedule decodes to 7 days, **Sunday first**, and matches Steam's own page. An earlier override written by Steam itself, when a parent approved a request, was visible: proof that `temporary_playtime_restrictions` is what Steam uses. |
| Writing the one-day override (`SetParentalSettings`) | ✅ Applied and read back (120 → 125 → 130 min). **No Family PIN needed.** Every field other than the override was **byte-for-byte identical** before and after. |
| `ApprovePlaytime` without a request | ❌ EResult 42 (no match): it only answers a real request from the child. Dropped. |
| `weekly` method | Not run (see above). |
| Effect on a running Steam client | Not measured. ha-steam-parental assumes "next launch", and the how-to says to ask the child to restart Steam if the time doesn't show. |
| Sign-in lifetime in practice | Open: the module logs the moment it stops working, as with Family Link (ADR-0046 Q4). |

**Allowed hours, settled with a screenshot of Steam's page:** a mask of 0 is Steam's
"**None**" (no allowed hours that day), and the full mask is "**All day**". The child's real
schedule had *None* on five days, so a reward on those days can't be used (see the follow-up
below).

## Follow-up: managing Steam playtime from Admin

The household asked to manage Steam playtime from Kids-TaDa, never needing Steam's own page, while
keeping Steam usable. Admin → Incitations → **🎮 Temps de jeu Steam** mirrors Steam's *Playtime
Limits* page for each child linked to Steam:

- the limits on/off switch;
- for each day, the allowed hours and the time limit;
- today's extra time.

It works through three module endpoints, proxied by the backend for Admin only (`app/api/steam.py`;
the kiosk never calls them):

- `GET /people/{child}/schedule`;
- `PUT /people/{child}/schedule` rewrites the 7-day schedule, sending each untouched day's hours
  as `keep`;
- `PUT /people/{child}/today` sets today's total until midnight, or `null` to end it now, as an
  override expired at once.

**Corrected on 2026-12-25:** the one-day override holds its own allowed hours and minutes, and Steam looks at nothing else until
midnight. A week changed while one was running (a reward, or extra time) was saved, but today kept the old hours, on the kiosk
too. Saving the week now gives today's override the new hours, and keeps the extra minutes on top of the new limit. Hours a parent
opened for today alone stay open unless today's hours are what changed. Admin's « Aujourd'hui » line shows the hours that apply
today, no longer the weekly ones.

Every write is read back. All three share the grant lock, so a reward never interleaves with a
parent's edit.

- **Allowed hours, in Steam's words.** Checked against Steam's page: a mask of **0** is Steam's
  "**None**" (no allowed hours: the child can't play that day, whatever the time limit), and all 48
  bits is "**All day**". Admin shows *Aucune* / *Toute la journée* / a range. A day with several
  ranges (only settable in Steam) shows as such and is kept as-is.
- **Verified on the real account:**
  - saving the schedule unchanged through Admin left the child's settings byte-for-byte identical;
  - adding 15 minutes for today and removing them read back correctly both times.
- **A reward on a "None" day goes to the parent.** Extra minutes can't be used on a day with no
  allowed hours, so the module refuses the automatic grant: `409 {"code": "not_playable_today"}`.
  The backend then puts the claimed reward **on hold** (`held_reason`, status `on_hold`).
  - Admin's *À accorder* shows it as **Décision requise**, with two buttons:
    - **Autoriser quand même aujourd'hui** (`POST /screen-time/rewards/{id}/override`): the
      module grants with `allow_outside_hours`, which writes the one-day override with today's
      hours opened ("All day") plus the minutes. Steam drops it at midnight, and the weekly
      schedule is never touched.
    - **Refuser** (`POST /screen-time/rewards/{id}/decline`, `declined_at`).
  - The kiosk shows each step to the child: *Papa ou Maman décide…*, then *C'est activé* or *Papa
    ou Maman a dit non pour aujourd'hui*.
  - Admin has no push notification: the "notification" is that badge, which Admin refreshes
    every minute.
- **Not mirrored yet:** Steam's *Allowed Games* and *Settings* tabs (library, store, community,
  chat access).

## Follow-up: renewing the sign-in from the kiosk

A **⚙️** in the kiosk's top bar shows the Steam sign-in's state (orange 🎮⚠️ when expired, or
ending within 14 days) and opens *Connexion Steam · Réservé aux parents*, with the QR code to
renew it. This takes two pieces of ADR-0049, without its parent lock:

- **A QR sign-in is kept only if it's a parent's** (`SteamClient.check_parent`, run on every new
  sign-in before it is saved, on the module's own page too). With the new sign-in, the module
  reads the Steam Family: the account must be an adult (role 1) of a family holding every
  configured child. A child approving the kiosk's QR code with their own Steam app is refused,
  and the parent's sign-in stays.
- **Kiosk-safe routes:** `GET /kiosk/steam/status`, `POST /kiosk/steam/login/start` and `/poll`
  return a state and a QR image only: no token, no account name, no link into Admin. They can't
  change anything but start a sign-in request that only a parent can complete.
- Not cached by the kiosk (fetched live, absent offline). The dialog is portalled to `<body>`,
  because the top bar clips any overlay positioned inside it.

## Follow-up: the child's 🎮 card on the kiosk

A small **🎮** next to each child's name opens *Mon temps d'écran aujourd'hui*. It shows
nothing until tapped, on purpose. For each provider the child is linked to, it gives the
allowed hours, today's limit, the time already played and the time left. Then *Tu peux
gagner* lists each active reward rule: *+N min … en finissant la liste X* (today's numbered
sections), or where today's reward stands.

- **Data:** `GET /kiosk/children/{id}/playtime` (backend) asks each configured module for
  `/people/{child}/today` and adds the rules. It is read-only, holds no token or account name,
  is fetched live and never cached by the kiosk.
- **The button doesn't wait for the numbers** (2026-12-24): `GET /kiosk/children/{id}/playtime/linked` asks the modules
  only whether the child has an account there, which they know by themselves. The numbers come in the background,
  from all the modules at the same time. Before, they were asked one after the other and 🎮 showed only once the last one
  had answered, so a child linked to three waited longest.
- **Family Link is exact:** `GET people/{id}/appliedTimeLimits` gives today's quota, minutes
  used and left, `isLocked` and tonight's bedtime (checked against the household's account).
- **Steam is an estimate:** Steam has no "played today", only running totals per game
  (`IFamilyGroupsService/GetPlaytimeSummary`, a **POST**; a GET answers 405). The module
  records the total the first time it sees each local day (`DailyBaseline`) and subtracts it.
  Play before that first look isn't counted, and Steam may report play with a delay. The card
  says *environ*.

## Consequences

- One more automatic incentive with no new concept for the parent: same rules, same kiosk card
  (🎮), same manual fallback.
- "20 min on Minecraft" means "20 more minutes of Steam today". This is honest on the card and in
  Admin. Per-game rewards would need the allow/block list (not built).
- **The module holds a sign-in for the main parent Steam account,** which can technically do more
  than playtime: Steam has no narrower permission. This is mitigated, not removed:
  - it's on one volume at home, never in `.env` or the backend, and never logged or returned;
  - it shows in Steam as a mobile-app sign-in;
  - it's revoked by "Sign out of all other devices" or a password change.

  The household chose the main account over a second adult account.
- It breaks whenever Valve changes the undocumented API. The read-back check turns a silently
  ignored write into a visible fallback, never a false "granted".
- **Known exposure, not addressed here:** like every module, `kids-tada-steam` publishes its port
  (`8005`) on the home network with no authentication, so a child who finds it could raise their
  own Steam time. The fix, along with a parent lock on Admin and a safe "renew" QR on the kiosk, is
  proposed in [ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md).
- **Not addressed:** unblocking one game for the day; answering the child's own "more time"
  requests (`GetRequests` / `ApprovePlaytime` with a real request id); the sign-in page in the
  Admin app itself (it's the module's own page today).
