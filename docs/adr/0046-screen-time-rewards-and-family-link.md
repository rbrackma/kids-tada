# ADR-0046: Screen-Time Rewards — a Rule Engine First, Family Link Behind a Provider Seam

**Date:** 2026-10-28
**Status:** Accepted. Step 1 is implemented — see "Implementation notes (step 1)" at the end. Step 2
(the spike) has run questions 1 and 2 — see "Spike results (step 2)"; question 3 is still open,
and question 4 is partly answered. Step 3 is implemented, off by default — see "Implementation notes (step 3)"; its only
remaining piece is an Admin UI for the cookie paste (a `curl` call today). Three follow-ups are
also implemented — the live catalog dropdown, a rule offering a mix of app/whole-device choices
for the child to pick from, and a rule requiring several task lists — see "Implementation notes
(follow-ups)" at the end.

**See also:** [ADR-0005](0005-coin-reward-idempotency.md) (idempotent rewards) ·
[ADR-0014](0014-task-undo.md) (undo) · [ADR-0022](0022-pluggable-homework-provider-module.md) (the
provider-module pattern) · [ADR-0043](0043-admin-modules-panel-and-tabs.md) (module status panel) ·
[ADR-0044](0044-task-provider-seam.md) (seam first, container when it earns one) ·
[ADR-0048](0048-steam-playtime-rewards.md) (Steam, the second provider)

## Context

Parents want to reward finished work with screen time, not only with coins. Example rule:

> When every task in Lina's "after school" group is done today, a new reward appears:
> **20 minutes on app XYZ** on his Android tablet.

The children's Android devices are managed with **Google Family Link**. The ideal flow is fully automatic:
the child claims the reward on the kiosk and Kids-TaDa raises the limit in Family Link itself.

What we know about Family Link (as of October 2026):

- **There is no public API.** Google publishes no developer API for Family Link. The Android Management
  API is for enterprise-managed devices and does not apply to a child's personal Google account.
- **Unofficial endpoints exist.** The Family Link web and app clients talk to private Google endpoints.
  Community projects have reverse-engineered them, mainly the Home Assistant integration
  [HAFamilyLink](https://github.com/noiwid/HAFamilyLink). It reads remaining time, grants or cancels
  bonus time, and pauses or resumes single apps (in v2.3.0, by setting a 1-minute daily app limit).
  So the operations we need are technically reachable.
- **Authentication is by browser session cookies,** not OAuth. The parent signs in to Google once in a
  browser, and the cookies (`SID`, `SAPISID`, …) are reused by the server. These cookies:
  - give access to the **whole parent Google account**, not just Family Link;
  - have no documented lifetime. Google's sign-in cookies are nominally long-lived (months to about two
    years), but Google revokes them on a password change, on "sign out of all devices", or when its
    security checks flag unusual use (for example, the same session used from a server IP). In practice,
    expect to re-authenticate **every few weeks to every few months, at unpredictable times.** The design
    must *detect* expiry, not rely on a schedule.
- **Bonus time vs. app limits.** As far as we know, Family Link "bonus time" applies to the **whole
  device's** daily limit. "20 minutes on app XYZ" therefore means raising that **app's** daily limit, then
  putting it back afterwards. This needs to be confirmed by a spike.
- **This household does not run Home Assistant,** so we cannot simply call HAFamilyLink through a webhook.
  Anything automatic has to live in our own module.
- **Terms of service.** Automating a private Google API is a grey area, and Google can break it without
  notice.

## Options

| | What | Verdict |
|---|---|---|
| **A** | Rewards stay coins only | Simplest, but does not meet the need |
| **B** | Rule engine + screen-time reward, **granted by hand** by a parent in the Family Link app | Robust, no Google dependency, but not automatic |
| **C** | Rule engine + a `familylink` module calling the unofficial API directly | Automatic, but fragile, and it holds full-account Google cookies |
| **D** | Go through Home Assistant + HAFamilyLink | Not possible: no Home Assistant here |
| **E** | B first, with a **screen-time provider seam**; C as a second, optional provider, falling back to B on any failure | **Recommended** |

## Decision

Option **E**, in three steps. Each step is useful on its own.

### Step 1 — Reward rules and a manual provider (no Google)

- **What a "group" is.** Exactly **one Google Tasks list** of the child — the thing the kiosk draws as
  one section. That list:
  - belongs to the child through its title, `DAYCODE - Childname - Label` (ADR-0012, ADR-0019);
  - is shown only on the weekdays its DAYCODE marks active (ADR-0019);
  - groups its tasks under its `Label` as the section title, each task at the time its own title
    gives (ADR-0009).

  A rule is keyed by the list's own Google id, so renaming the list does not break it.
- **`ScreenTimeRule`** (new table, edited in Admin): **provider**, child, **Google Tasks list**,
  **device** (free text, e.g. "Tablette"), optional **app** (free text, e.g. "Minecraft"; empty means
  the whole device), **minutes**, active yes/no.
- **Provider, picked per rule.** The system the time is granted in. Only **Google Family Link** exists
  today, but other incentives are planned (Steam games next), so the choice is stored on every rule and
  every reward from the start. Providers are one registry in code (`INCENTIVE_PROVIDERS`): an id, a
  display name, and the words Admin uses for the two free-text fields (for Family Link: *Appareil* and
  *Application*; for Steam it could be *Compte* and *Jeu*). Adding one is a single entry. In step 3,
  each provider gets its own optional module and grants automatically.
- **Trigger.** "Every task done today" uses the same rule as the kiosk's own "section cleared": the list
  has at least one task today, and every one of them has a local completion for today (ADR-0003). A list
  whose DAYCODE excludes today has no tasks today, so it can never be complete that day. When this
  becomes true, the backend creates a **`ScreenTimeReward`** row: pending, valid until the end of the
  day. It is created at most once per rule per day. The idempotency key is `(rule_id, date)`, the same
  pattern as coins (ADR-0005).
- **Undo.** If a parent undoes a task (ADR-0014), or adds a task to the list, and the list is no longer
  complete, an *unclaimed* reward is withdrawn. Finishing the list again the same day brings it back. A
  *claimed* one stays: we cannot un-watch 20 minutes.
- **Kiosk.** The reward appears as a card ("📱 20 min on XYZ") right under the section that earned it.
  The child taps it to claim, like a bonus.
- **Manual grant (step 1, every provider).** Claiming puts the reward in an Admin "to grant" list:
  *Lina — +20 min on XYZ · tablet — in Google Family Link*. The parent grants it in that provider's app
  and ticks it as done.

### Step 2 — Spike against Family Link

A throw-away script, written up in `docs/spikes/`, against our real family group. It must answer:

1. Can we **raise one app's daily limit** for one device, and **read back** the original limit?
2. Does device **bonus time** exist in the private API, and is it device-wide or per app?
3. Do writes work from a **second parent account** in the family group? A dedicated account would limit
   the damage if its cookies leak. The community reports that writes from a non-managing account can be
   **silently ignored**, so this must be checked.
4. How long did the cookies survive in practice? Log every 401/403 with its date.

If question 1 fails, step 3 grants device bonus time only, and the rule's "target app" is just a label.

### Step 3 — `familylink` provider module (optional, off by default)

- **Container** `kids-tada-familylink` (ADR-0035 naming), behind a small HTTP contract like Pronote
  (ADR-0022): `POST /grant {child, device, app?, minutes, reward_id}`, `GET /health`.
  - The **backend never holds the Google cookies.** Only this module does, on its own volume.
- **Granting.**
  - *App reward:* read the current app limit, store it, set it to `current + minutes`, and schedule a
    **restore at midnight**. On start-up, the module restores any limit whose restore time has passed, so
    a reboot never leaves an app unlimited.
  - *Device reward:* use bonus time if the spike confirms it.
  - Each grant is keyed on `reward_id`, so a retry never grants twice.
- **Sign-in without Home Assistant.** The parent signs in to Google in their normal desktop browser,
  copies the cookie header (a short how-to in `docs/how-to/`), and pastes it into the module's Admin tab.
  A headless-browser sign-in inside the container was considered and rejected: Google often blocks
  automated sign-ins, and it would add heavy dependencies.
- **Expiry detection.** `GET /health` makes one cheap read call. A 401/403 turns the module **red** in
  the Admin status panel (ADR-0043) with "Family Link sign-in expired — paste new cookies".
- **Graceful fallback.** If a grant fails for any reason (expired session, changed endpoint, network), the
  reward drops into the **manual "to grant" list** from step 1. The child is never denied a reward because
  Google changed something.

## Spike results (step 2)

Run on 2026-11-03 against the real family group, from the
[runbook](../spikes/familylink-write-spike.md). Every write was paired with a restore in the same
run; nothing was left changed. Questions 1 and 2 are answered; 3 is still open, and 4 is partly
answered since (2026-12-21).

**Verified**

- **Question 1 — app daily limit.** `apps:updateRestrictions` raises one app's limit, the new value
  reads back correctly from `appsandusage`, and restoring the original value reads back as an exact
  match. The mechanism step 3 needs for "N minutes on app XYZ" is real.
- **Question 2 — bonus time is device-wide, not per-app.** Granting 5 minutes of bonus time on a
  device left every app's own limit and block state on that device byte-for-byte unchanged in
  `appsandusage`. Confirms the Context section's existing assumption. Step 3 should not reach for
  bonus time to implement a per-app reward.
- **Authentication, settled after a longer detour (see the runbook's step 0).** Cookies copied by
  eye from DevTools were unreliable — the real fix is exporting them programmatically from an
  already-logged-in browser (`scripts/export_live_cookies.py`, attached over CDP; the sign-in itself
  is always done by a human, never by automation, or Google blocks it outright). Reads work with a
  bare `Authorization: SAPISIDHASH …` and `Content-Type: application/json`; **writes need
  `Content-Type: application/json+protobuf`** or Google answers a confusing 400.

**Not verified — still open**

- **Question 3 — writes from a second, non-managing parent account.** Needs that parent's own
  cookie export; not yet run.
- **Question 4 — cookie longevity in practice.** `scripts/familylink_write_spike.log` now timestamps
  every call's HTTP status, so this accumulates over the coming weeks rather than from one run. One
  anecdotal data point so far: a cookie file reused about a day later, from a since-closed browser
  window, came back `401` — confounded by not knowing whether that was the closed window or
  ordinary expiry.
  **Partly answered (2026-12-21):** a session exported from Firefox was still valid after about
  24 hours, one from Edge ended after about 2. How long a Firefox one lasts in the end isn't known: see
  [ADR-0052](0052-familylink-session-kept-alive.md#edge-against-firefox-the-session-lab-2026-12-20).

## Consequences

- Screen time becomes a first-class reward, driven by rules the parent sets once.
- Step 1 alone delivers most of the value (the rule, the kiosk card, the parent's to-do) with no
  fragile dependency.
- The automatic path is honest about its weaknesses:
  - it can break at any Google update;
  - it needs a cookie paste every few weeks or months;
  - it holds a credential worth a whole Google account. That credential is confined to one module, on the
    home network only, and ideally belongs to a dedicated second parent account (spike question 3).
- Raising an app limit and restoring it at midnight means the module **writes to the parent's Family Link
  settings.** A bug there is visible to the parent in the Family Link app, and the module logs every value
  it changes so it can be reverted by hand.
- **Not addressed:**
  - other reward kinds (TV, console) — the `kind` field leaves room for them;
  - iOS / Screen Time — Apple offers no comparable API;
  - carrying an unclaimed reward over to the next day.
- **Reviewed on 2026-12-23:** `FAMILYLINK_INITIAL_COOKIE`, which could seed the module's cookie from `.env`, is
  removed ([ADR-0071](0071-school-logins-entered-in-admin.md)). The cookie is pasted to the module only.

## Implementation notes (step 1)

- **Backend.**
  - Models `ScreenTimeRule` and `ScreenTimeReward` are in `backend/app/models/__init__.py`; both are new
    tables, so `create_all` makes them on start-up.
  - The logic is in `backend/app/services/screen_time.py`; the endpoints are in
    `backend/app/api/screen_time.py`.
  - `TaskProvider` gained `list_groups(child)`. It returns every one of the child's lists, whatever day
    each is active on, so a rule can target a Wednesday-only list on a Monday.
- **When rewards are checked.** `sync_rewards` runs:
  - after every task completion, so the card appears at once;
  - after an undo of today's task, so an unclaimed reward is withdrawn at once;
  - on every poll of today's tasks, which also catches a list finished by deleting its last pending task
    in Google Tasks.

  It never fails the completion or the poll it runs in.
- **Ownership.** A rule can only be created on one of the child's own lists (checked against the provider,
  ADR-0008). Only the owning child can claim, and only today's reward. A parent can only grant a reward
  that was claimed.
- **Endpoints.**
  - `GET /screen-time/providers`
  - `GET /children/{id}/task-groups`
  - `GET /screen-time/rules`, `POST /children/{id}/screen-time/rules`, `PUT` and `DELETE /screen-time/rules/{id}`
  - `GET /children/{id}/screen-time/rewards` (kiosk: today's)
  - `POST /children/{id}/screen-time/rewards/{rid}/claim`
  - `GET /screen-time/rewards` (Admin: 14 days, plus any claimed reward still to grant)
  - `POST /screen-time/rewards/{rid}/grant`
- **Admin** (Incitations tab, "📱 Temps d'écran"):
  - the "À accorder dans Family Link" list comes first;
  - then the new-rule form: the provider first, then the child and a dropdown of their Google Tasks
    lists;
  - then the rules, each with its minutes and an on/off switch;
  - then the 14-day history.
- **Deliberately left out:**
  - a parent cancelling one reward (switch the rule off instead);
  - showing screen-time rewards in the offline kiosk export (ADR-0045).

## Implementation notes (step 3)

The `kids-tada-familylink` module (`modules/familylink`) is built and tested, **and the backend
now calls it**: claiming a reward whose provider is automatic (`family_link`) attempts a real
grant immediately, falling back to step 1's manual "à accorder" list on any failure, exactly as
this ADR specifies. See [Enable the Family Link module](../how-to/enable-familylink.md) for the
full setup, including the one extra switch (`FAMILYLINK_PROVIDER_URL`) that turns the automatic
attempt on at all.

- **Module structure** mirrors `modules/pronote`: `app/core/config.py` (indexed
  `FAMILYLINK_CHILD_N_*` blocks, matching the kiosk's `CHILD_N_ID`), `app/services/familylink_client.py`
  (the production port of the step-2 spike's auth/call logic), `app/services/grants.py` (grant +
  restore), `app/api/grants.py` + `app/api/admin.py`, `app/main.py`.
- **The `Grant` model** is the idempotency key (`reward_id` as primary key) and the record of what
  to restore and when — see its own docstring in `app/models/__init__.py`.
- **The provider contract:** `POST /grant {reward_id, child, device, app?, minutes}`, `GET
  /health` (reports `cookie_valid` so Admin's module status panel — ADR-0043 — shows "Connexion
  Family Link expirée" as a warning, reusing its existing generic mechanism with no frontend
  change needed).
- **The cookie** is pasted through this module's own `POST /admin/cookie` and lives only on its
  volume — never in `.env`, never held by the backend (the ADR's own requirement). (An exception,
  `FAMILYLINK_INITIAL_COOKIE`, existed until [ADR-0071](0071-school-logins-entered-in-admin.md).)
- **App-label and device-label resolution.** `ScreenTimeRule.device` and `.app` are free text a
  parent types in Admin (e.g. "Tablette", "Minecraft"); this module resolves them to the real
  Family Link device id / Android package name via `FAMILYLINK_CHILD_N_DEVICES` /
  `_APPS`, not the backend.
- **Restore** runs on a timer (`FAMILYLINK_RESTORE_CHECK_SECONDS`, default 15 min) and once more
  shortly after start-up, so a crash between grant and restore recovers on its own.
- **The backend side** (`backend/app/services/screen_time.py::attempt_automatic_grant`, called
  from `claim_reward`): `IncentiveProvider.automatic` marks which providers even have a module
  (`family_link` does; a future Steam provider won't); `FAMILYLINK_PROVIDER_URL` (empty by
  default) is the actual on/off switch, same two-switch pattern as the document classifier's
  `DOCUMENTS_PROVIDER_URL`. Unlike the homework provider call, the upstream call here is never
  allowed to block or fail the claim itself — the claim commits first, the grant attempt is a
  separate, independently-failable step wrapped so nothing it does can undo the claim or
  propagate an error to the kiosk.
- **compose.yml / CI**: `kids-tada-familylink` is `profiles: ["familylink"]`, off by default, with
  its own volume and a Watchtower entry; the GitHub Actions build matrix and release notes include
  it (`.github/workflows/wf-2-build-and-publish.yml`).
- **Still to build:** an Admin UI control for pasting the cookie (today that's a `curl` call,
  documented in the how-to). Question 3 (writes from a second, non-managing parent account) is
  also still open — see "Spike results (step 2)" above.

## Follow-up: the weekly daily limit, managed from Admin (December 2026)

Admin → Incitations → **📱 Temps d'écran Family Link** mirrors the Family Link app's weekly
schedule, like the Steam screen does (ADR-0048).

- **Read:** `GET people/{id}/timeLimit` answers **named JSON** (checked against the household's
  account): `timeUsageLimits[0]` = the daily limit per weekday (`entries[].effectiveDay`, `id`,
  `usageQuotaMins`, `state`) and `timeWindowLimit` = bedtime (`startsAt` / `endsAt` per day). The
  weekly limit is **per child**, not per device.
- **Write:** `PUT people/{id}/timeLimit:update?$httpMethod=PUT` (JSPB) with the day's **live** id,
  the shape captured by [HAFamilyLink](https://github.com/noiwid/HAFamilyLink) (MIT). Google
  answers 200 even to a write that did nothing (for example an account-specific day id), so a
  write is re-read at 0 s, 3 s and 5 s, and only a change that shows counts. Verified live: one
  day 20 → 21 min, read back, then restored.
- **Last-known schedule:** the module stores every successful sync (`ScheduleSnapshot`). When
  Google can't be reached, Admin shows that copy with its date, read-only, and the reason.
- **Bedtime and school time share one list** (`timeWindowLimit.entries`), told apart by each
  entry's supervision mode (`downtimeMode` = bedtime, `schooltimeMode` = school time) or,
  failing that, its id's prefix (`CAEQ…` / `CAMQ…`).
- **Bedtime is editable** (from → to, per day), with the same `timeLimit:update` call and that
  day's **live** entry id:
  `[null, childId, [[null, null, null, [[id, [h, m], [h, m]]]], null, null, null, []], null, [1]]`.
  It is re-read like the limits. Verified live: one day 19:30 → 19:31, read back, then restored.
- **School time is shown, not written:** at most two slots per day, the fragile case HAFamilyLink
  reports.

## Follow-up: the kiosk's ⚙️ and 🎮 (December 2026)

- **⚙️ Connexions:** the kiosk's top-bar ⚙️ also shows the Family Link cookie's state
  (`GET /kiosk/familylink/status`: ok / expired / unreachable, nothing else) and turns orange
  with **📱⚠️** when it expired. Renewing can't happen on the kiosk or a phone (the cookie
  is exported from a desktop browser), so the dialog lists the four steps and a QR code to
  the guide's *Renew the cookie* section, to read on a phone while working at the PC.
- **🎮 card:** next to each child's name, today's Family Link limit, minutes used and left,
  whether the device is locked now and tonight's bedtime (`GET people/{id}/appliedTimeLimits`,
  exact), plus what can still be earned. See ADR-0048's "child's 🎮 card" follow-up.
  **🔄 Rafraîchir** in the window (2026-12-25) asks again, so minutes just earned show without closing it. What was changed in the
  service itself, and the minutes played, can be up to a minute old (the pause of [ADR-0081](0081-protection-against-floods-of-requests.md)). The window says when it
  last had an answer, and that there is no news when none came.

## Implementation notes (follow-ups: catalog dropdown, app choice, multi-list)

Built after step 3, same module, same `/grant` contract — these change how a rule is *created*
in Admin and how a reward is *resolved*, not the architecture above.

- **Live catalog dropdown.** Admin's rule form fetches the child's real devices/apps straight
  from Family Link (`GET /people/{child}/catalog`, proxied by the backend) instead of a parent
  typing a label that has to separately match `FAMILYLINK_CHILD_N_DEVICES`/`_APPS`, with no
  validation that it does. Picking from the dropdown carries the real Family Link id through to
  the grant call, bypassing that `.env` lookup entirely; free text still works exactly as before
  when the catalog can't be reached.

  ⚠️ **Google's catalog call only lists an app once it already has *some* restriction set on it
  in the Family Link app** (a limit, a block, or "always allowed") — an app nobody has ever
  touched there won't appear, however it was installed. Set any limit on it once, by hand, and
  it shows up from then on.

- **App reward vs. device reward — what each actually does.** These are two genuinely different
  grants, not two ways of writing the same thing:
  - An **app reward** raises *that one app's own* daily limit by the granted minutes: reads its
    current limit, adds the minutes, writes it back, and restores the exact original value at
    midnight (see "Granting" under step 3 above; confirmed by spike question 1). It unlocks
    extra time **on that specific app only** — every other app, and the device's own limit, are
    untouched.
  - A **device reward** grants Family Link's own "bonus time" instead: extra time on the
    **whole device**, not tied to any app. Confirmed device-wide and independent of every app's
    own limit (spike question 2). Google tracks and expires this on its own, so there is nothing
    for the module to restore.

- **A rule can offer a mix of both, and the child picks** (`app_choices`/`offer_whole_device`,
  `backend/app/services/screen_time.py`). A rule names zero, one, or several specific apps, plus
  whether "whole device" is offered too. With 0 or 1 effective option there's nothing to choose
  — the reward resolves exactly as it always did, no picker. With 2+, the reward is created
  unresolved and the **child** picks on the kiosk, right after finishing the list, which option
  the earned minutes go to; the pick is validated against that reward's own menu before the
  grant call runs. This is exactly why mixing matters: one rule can let the child choose "20
  minutes on Minecraft specifically" *or* "20 minutes of free time on the tablet," instead of a
  parent pre-deciding and writing two separate rules for the same task list.

- **A rule can require several lists, not just one** (`task_list_ids` at creation,
  `extra_task_lists` stored). The reward is earned once every task of every one of the targeted
  lists is done today — a list with nothing scheduled today doesn't block it, but a rule whose
  *every* targeted list is inactive today never earns.
