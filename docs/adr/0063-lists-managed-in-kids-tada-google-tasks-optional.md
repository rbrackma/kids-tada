# ADR-0063: Task Lists Managed in Kids-TaDa, Google Tasks as an Optional Sync

**Date:** 2026-12-20
**Status:** **Proposed**. Nothing is built. This ADR decides the direction and the order. Each
step gets its own PR, and the sync gets its own ADR before it's built.

**See also:**
- [ADR-0044](0044-task-provider-seam.md): the `TaskProvider` seam. Its step 2, "a built-in
  provider", is what this ADR fleshes out.
- [ADR-0003](0003-task-completion-state-separation.md): completions and coins are already ours.
- [ADR-0012](0012-google-tasks-list-prefix-mapping.md) and
  [ADR-0019](0019-weekday-coded-task-list-titles.md): today's list naming rule.
- [ADR-0018](0018-one-way-google-tasks-completion-mirror.md): the completion mirror, and the
  missing recurrence field in Google's API.
- [ADR-0046](0046-screen-time-rewards-and-family-link.md): screen-time rules keyed by list.
- [ADR-0056](0056-first-run-onboarding.md): first-run onboarding.

## Context

To see a single chore on the kiosk today, a parent has to:

1. Create a **Google Cloud project**, enable the Tasks API, configure an OAuth consent screen and
   create an OAuth client.
2. **Generate a token** on a computer and copy two JSON files into `secrets/`. While the app is
   in *Testing* the token expires after 7 days, so in practice they also have to publish the app.
3. Create lists in Google Tasks whose **names follow a code**: `MTWTF-- - Lina - Morning`. A typo
   makes the list invisible. The kiosk now explains why (ADR-0056), but the parent still has to
   understand the rule.
4. Set **every task to repeat daily**, or it disappears after the first tick
   ([phone how-to](../how-to/manage-tasks-from-your-phone.md)).

Steps 1–2 are developer work, and they're where most households would give up. Steps 3–4 work
around something Google Tasks doesn't have: fields for "which days" and "which child". The
weekday rule lives in the list title only because there's nowhere else to put it (ADR-0044
says the same).

Meanwhile, almost everything that matters is **already in our database**: completions, coins,
undo, screen-time rules and history (ADR-0003). Google supplies only the titles and the
schedule, and receives a best-effort tick.

What Google Tasks does give, honestly, and what any replacement has to answer for:

- **A good phone app, already installed**, to edit chores from the sofa.
- **Access from anywhere.** Kids-TaDa is on the home network only, so the Admin isn't reachable
  from the road, but Google Tasks is. The phone how-to sells exactly that: see from work whether
  the evening routine is done.
- **Shared editing** between two parents, through a shared Google account.
- **Nothing to back up.** Lists stored in Google survive a lost NAS.

## Options

| | What | For | Against |
|---|---|---|---|
| **A** | Stay Google-only, and make onboarding easier (a setup wizard, better docs) | No new model. The phone app stays | Steps 1–2 can't be made easy: a Google Cloud project is a Google Cloud project. The naming code stays |
| **B** | Built-in lists only, and drop Google | Simplest product: lists in the Admin with real fields (child, days, time, section) | Existing households lose the phone app and remote viewing. A big break |
| **C** | **Built-in lists as the default and the source of truth. Google Tasks becomes an optional one-way mirror:** Kids-TaDa creates and updates the lists in Google, and ticks and resets the tasks there | Onboarding with no Google at all. Turning Google on later brings back the phone and remote viewing | The phone becomes a viewer for the routine. Edits made in Google are overwritten. A sync to build and keep correct |
| **D** | Built-in lists plus a **two-way** sync with Google | Edit anywhere | The hard part of every sync: two edits to the same task, renames, deletions, moved tasks, and ids that must match on both sides. Google's API has no recurrence field (ADR-0018), so a schedule edited on the phone can't even be read back. Too costly for one maintainer |
| **E** | Two separate providers to choose between, built-in **or** Google, never both | Clean code: each household picks one | Doesn't give the "start local, add Google later" path. Switching means a migration |

## Decision (proposed)

**Option C, built in steps, with E as the transition.**

1. **The built-in provider** (ADR-0044 step 2). Lists live in our database, with real fields:
   - the child;
   - a name (the section title on the kiosk);
   - the days of the week as seven checkboxes, not a code;
   - an optional time;
   - an order.

   Tasks: a title, an order and an optional time. The Admin gets a *Lists* tab:
   "+ New list → for which child → name → which days", and the same for tasks. **It becomes the
   default for a new install:** no Google, no `secrets/`, no naming rule. Onboarding step 2
   ("Connect the Google account") becomes optional.
2. **Google stays available as it is today** for households that already use it (option E as
   the bridge): a setting chooses the provider. Nothing changes for them until they choose.
3. **Import from Google.** One click reads the household's current Google lists into the
   built-in provider: the DAYCODE becomes the day checkboxes, and the time hint becomes the time.
   Ticks, coins, history and screen-time rules carry over through a mapping from the old ids
   to the new ones. That's the hardest part of this step, and it needs its own tests.
4. **The Google mirror**, its own ADR before it's built. Kids-TaDa writes to Google; it never
   reads the schedule back:
   - it creates or renames the lists in Google (still with today's naming, so they read well
     on the phone) and keeps their tasks in sync with ours;
   - a tick on the kiosk ticks it in Google (ADR-0018 already does this);
   - every morning, today's tasks are reopened in Google. So tasks no longer need "repeat
     daily", and Google's missing recurrence field stops mattering;
   - edits made in Google are overwritten at the next sync. The phone app says so in each
     list's description.

## Honest costs and risks

- **The phone loses editing.** With the mirror, a parent changes chores in the Admin, not in
  Google Tasks. The Admin is a web page, so it works on a phone, but only at home. To edit from
  the road, the household needs a way into its home network (a VPN, or Tailscale). That's a real
  step back for today's users, which is why option E keeps Google-as-source available and the
  switch is the household's choice.
- **Backups.** Lists in our database are only as safe as the database. Today backing it up is a
  manual step in the NAS guide (section 9), and a household that relied on Google never had to
  think about it. The built-in provider makes an automatic backup worth having.
- **Ids.** Screen-time rules (ADR-0046) and history are keyed by Google's list and task ids.
  The import (step 3) has to map them, or a household that switches loses its rules and
  history. Not optional.
- **More surface in the Admin.** A *Lists* editor with days, order and drag-and-drop is a sizeable
  piece of UI. It has to work well on a phone, because that's where parents are.
- **Two providers to maintain** until, maybe, the Google-as-source path can be retired. That's a
  decision for later, once the mirror has proved itself.
- **Not solved by this ADR:** two parents editing at the same time. The Admin already has that
  problem for rewards and bonuses: last write wins.

## What it gives

- **Onboarding without Google:** install, add a child, add a list with three checkboxes, see it
  on the kiosk. That's minutes, not an afternoon in Google Cloud.
- **No more naming code to learn, and no "set every task to repeat daily".** The days are
  checkboxes, and recurrence is ours.
- **Google becomes an upgrade, not a prerequisite:** "Want to see the chores on your phone, from
  anywhere? Connect Google Tasks."
- **The demo and the real product get closer.** `DEMO_MODE` already runs on a small built-in
  provider (`DemoTaskProvider`, ADR-0056), and so would a new install.

## Open questions

1. Is the **phone as a viewer** (option C) enough, or is editing from the road a must for this
   household? If it's a must, keep Google-as-source as an option for good and don't plan to
   retire it.
2. Should the built-in lists also support **one-off tasks** ("today only"), or only routines at
   first?
3. Should **step 1 replace** onboarding step 2 immediately, or appear first as "Start without
   Google" next to it?
