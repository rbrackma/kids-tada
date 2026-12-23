# ADR-0063: Task Lists Managed in Kids-TaDa, Google Tasks as an Optional Source

**Date:** 2026-12-20
**Status:** **Accepted** (2026-12-20). Proposed earlier the same day with a one-way Google mirror
(option C); the owner then chose a simpler shape: **one source of truth at a time, picked in
Admin, with a local copy of Google kept always**, and no sync in either direction. Built in
steps, one PR each (see "Steps" at the end).

**See also:**
- [ADR-0044](0044-task-provider-seam.md): the `TaskProvider` seam. Its step 2, "a built-in
  provider", is what this ADR builds.
- [ADR-0003](0003-task-completion-state-separation.md): completions and coins are already ours.
- [ADR-0012](0012-google-tasks-list-prefix-mapping.md) and
  [ADR-0019](0019-weekday-coded-task-list-titles.md): today's list naming rule.
- [ADR-0018](0018-one-way-google-tasks-completion-mirror.md): the completion mirror, and the
  missing recurrence field in Google's API.
- [ADR-0046](0046-screen-time-rewards-and-family-link.md): screen-time rules keyed by list.
- [ADR-0056](0056-first-run-onboarding.md): first-run onboarding, and the empty column that
  explains itself.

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
around something Google Tasks doesn't have: fields for "which days" and "which child".

Meanwhile, almost everything that matters is **already in our database**: completions, coins,
undo, screen-time rules and history (ADR-0003). Google supplies only the titles and the
schedule, and receives a best-effort tick.

What Google Tasks does give, and what any replacement has to answer for: a good phone app
already installed, access from anywhere (Kids-TaDa is on the home network only), shared editing
between two parents, and nothing to back up.

## Options considered

| | What | Verdict |
|---|---|---|
| **A** | Stay Google-only, make onboarding easier | Rejected: a Google Cloud project can't be made easy |
| **B** | Built-in lists only, drop Google | Rejected: the owner's household uses Google Tasks and keeps it |
| **C** | Built-in lists as the source, Google as a one-way mirror written by Kids-TaDa | Rejected: a sync to build and keep correct, for a phone that would only be a viewer |
| **D** | Two-way sync | Rejected: the hard part of every sync, and Google's API has no recurrence field (ADR-0018) |
| **E** | **One source at a time, picked by the household** | **Chosen**, with a local copy of Google kept always, so switching never loses anything |

Editing from the road is **not** a requirement (owner's answer to the proposal's first open
question): a household that wants it keeps Google as its source.

## Decision

### 1. The source of truth is a household setting

Admin → 📋 Listes has a toggle: **Listes gérées dans Google Tasks** or **Listes gérées dans Kids-TaDa** (built-in). It's a
configuration choice, like the language, stored in the database (`task_source_settings`, one
row). There is **no two-way sync**, and no sync at all in built-in mode.

When nothing has been chosen yet, the default follows the install: **Google** when a configured
child has a Google token file, **built-in** otherwise. An existing household therefore sees no
change on upgrade, and a new one starts without Google. `DEMO_MODE`'s sample child keeps its own
demo provider whatever the setting.

### 2. Google as the source: Google is the master, Kids-TaDa keeps a local copy

Everything works as today (the naming code, daily repeats, the completion mirror of ADR-0018).
In addition, Kids-TaDa keeps a **local mirror** of each child's Google lists and tasks in two
tables, `task_lists` and `task_items`:

- **Each poll** updates the lists it just read (today's lists, with all their tasks).
- **At most every 10 minutes**, a full pass reads every matched list, including lists not
  active today, so a Wednesday-only list is in the copy too. Not on every poll: the kiosk polls
  each child every minute, and reading every list each time would multiply the Tasks API calls
  for nothing.
- A list or task that has gone from Google is marked deleted in the copy (`deleted_at`), never
  removed: the copy reflects Google, and a parent can still see it went.
- **The mirror keeps Google's own ids** as its ids, and the DAYCODE becomes the seven day flags,
  the label the list name. Nothing is ever written back to Google because of the copy.

In this mode the Admin's list editor is **read-only**, and says why: "Your lists come from
Google Tasks: change them in the Google Tasks app. This is Kids-TaDa's copy, kept up to date so
you can switch to built-in lists at any time." It also shows when the copy was last refreshed.

A failing mirror never fails a poll: it is best-effort, like the completion mirror.

### 3. Built-in as the source: lists live in our database

The built-in provider (ADR-0044 step 2) reads `task_lists` / `task_items`. A list has:

- the **child**;
- a **name**, the section title on the kiosk;
- the **days of the week**, seven checkboxes Monday to Sunday (stored as seven `0/1`
  characters, not a day code);
- an **order** among that child's lists.

A task has a **title**, an optional **time** (`HH:MM`) and an **order** in its list. The time
places the task on the kiosk exactly as a time written in a Google task's title does
(ADR-0009); a title with a time hint still works, so lists taken over from Google need no
editing. Lists and tasks are edited in Admin → 📋 Listes (section 6). Nothing goes to Google, and
the kiosk's tick is not mirrored anywhere.

Recurrence is ours: a built-in task shows every day its list is active, ticked or not. There is
no "repeat daily" to set. One-off tasks ("today only") are not part of this ADR.

### 4. Switching

**Google → built-in** takes over the local mirror as it is, in one step: the setting changes,
and the next poll reads the copy instead of Google. **No id needs translating**, because the
copy kept Google's ids: today's ticks (`{task id}_{date}` occurrences), coins, history and
screen-time rules (keyed by list id, ADR-0046) all carry over unchanged. Lists and tasks a parent
creates afterwards get our own ids (`kt-…`). The Admin warns before switching: "From now on,
changes made in the Google Tasks app no longer reach the kiosk."

**Built-in → Google** needs a **working Google connection**: Admin checks it (lists Google's
task lists with the configured token) and refuses the switch, with the reason, if it fails.
Then it asks what to do with the lists that **exist only in Kids-TaDa** (created in Admin, `kt-`
ids), and the choice is the parent's:

- **Create them in Google Tasks** (the default offered): each one becomes a Google list named
  with the code (`MTWTF-- - Lina - Morning`), its tasks in order, the time written into the
  title ("… à 7h30"). The new Google ids replace the `kt-` ids in screen-time rules, so the rules
  keep working; today's ticks on those lists are lost (the kiosk shows them unticked once), which
  is accepted for a one-off switch. The parent still has to set the tasks to repeat daily in
  Google: the dialog says so.
- **Keep them aside**: they stay in the database, marked as set aside, and are not shown. They
  come back if the household switches back to built-in.

Lists that came from Google (the copy, Google ids) are simply **Google's again**: the next poll
refreshes them from Google, and **edits made to them in Kids-TaDa while it was the source are
overwritten**. The dialog says this in plain words before the switch.

**Changed 2026-12-23: only changed texts are overwritten; nothing that is missing in Google is lost.** Before, a task added in Kids-TaDa to
a list from Google, or a list Google no longer had, was marked deleted by the first pass and never came back. Now both are
set aside, like the lists made in Kids-TaDa, and return with the built-in lists. The tests are `TestThereAndBack` in
`backend/tests/unit/test_task_lists.py`; the « ? » of Admin → Listes says the same.

Toggling to Google also lists what stops working: editing lists and tasks in Admin, the day
checkboxes and the time field (back to the naming code and times in titles), and recurrence
(tasks must repeat daily in Google again).

### 5. Google connection problems on the kiosk

When Google is the source and the connection fails (token missing, expired or revoked, the API
disabled, Google unreachable), the kiosk **keeps showing the tasks from the local copy**, so the
children's routine doesn't stop, and shows a **pop-up for the parent**:

- what's wrong, in one line (expired or revoked token, API disabled, Google unreachable);
- a **QR code to the how-to** for setting up and fixing the Google connection
  ([fix-the-google-tasks-connection.md](../how-to/fix-the-google-tasks-connection.md)), like the
  existing help and "screen too old" QR codes;
- the two ways out: **fix the connection**, or **switch to the built-in copy** in Admin → 📋 Listes.

The pop-up can be closed; it comes back after an hour while the problem lasts, so a wall screen
is never stuck behind it. A passing outage (one failed poll) doesn't show it: it appears once the
connection has failed for 10 minutes, or straight away for a setup problem (token missing or
rejected), which no retry will fix. Ticks made while Google is unreachable are recorded locally
as always; their mirror to Google is lost (best-effort, ADR-0018).

Before the first successful poll there is no copy, and the column explains itself as today
(ADR-0056).

### 6. Admin → 📋 Listes

A new Admin section, close to the Google Tasks look and feel, and built for a phone first,
because that's where parents use Admin:

- the **source toggle** at the top, with what each choice means;
- the lists, **grouped by child**, each a card: its name, the seven day boxes (L M M J V S D,
  in the household language), its tasks;
- **create, rename, delete** a list; for each list: which child, the name, the days, the order
  (up/down);
- tasks inside: title, optional time, order (up/down buttons, big enough for a thumb; drag where
  it's easy), add with Enter, delete;
- read-only in Google mode, with the explanation of section 2.

Deleting a list or a task is a soft delete (`deleted_at`): history and occurrences keep pointing
at a row that still exists.

## Consequences

**Good**

- **Onboarding without Google:** install, add a child, add a list with a few checkboxes, see it
  on the kiosk. Minutes, not an afternoon in Google Cloud.
- **No naming code and no "repeat daily"** in built-in mode.
- **Switching is safe both ways:** the copy means Google → built-in loses nothing; built-in →
  Google says exactly what happens to each list before doing it.
- **A Google outage no longer empties the kiosk:** tasks come from the copy meanwhile.
- The demo and the real product get closer: both run on a built-in provider.

**Costs and risks**

- **The phone loses editing in built-in mode.** The Admin is a web page, so it works on a phone,
  but only at home. A household that needs editing from the road keeps Google as its source.
- **Backups.** Built-in lists are only as safe as the database. Backing it up is still a manual
  step in the NAS guide; an automatic backup is now worth having (not part of this ADR).
- **More API calls in Google mode:** the full mirror pass, at most every 10 minutes.
- **Two providers to maintain**, for good: Google-as-source is a supported choice, not a
  transition.
- **Not solved:** two parents editing at the same time. Last write wins, as elsewhere in Admin.
- **Onboarding** (ADR-0056) still has its "Connect the Google account" step; making it optional
  in the checklist is a follow-up.

## Steps

1. This ADR.
2. Backend: the `task_lists` / `task_items` tables, the mirror, the built-in provider, the source
   setting and switching, the Admin API, and the connection status the kiosk reads.
3. Admin: the 📋 Listes section (toggle and editor).
4. Kiosk: the Google connection pop-up, and the how-to it links to.

## Addendum (2026-12-23): the source is each child's own

One choice for the whole household forced a new child onto Google as soon as a sibling used it, and the kiosk then asked for a
token file. Now, in Admin → 📋 Listes, each child's block has its own toggle, connection state and switch-over:

- `task_source_settings` has one row per child. The old row `global` still counts for a child who has none: `builtin` applies to
  everybody, `google` only to children with a Google connection.
- **Without a Google connection chosen, a child's lists are always Kids-TaDa's.** Taking the connection away leaves the copy to edit.
- The first change made here keeps the child on Kids-TaDa, even if a Google connection is added later.
- Adding a child asks where the lists are. Kids-TaDa is the answer already chosen; the Google fields only show for Google Tasks.
- A list can be given to a sibling only when both are on Kids-TaDa. One that came from Google is copied under new ids, so that the
  first child can go back to Google without taking it away.
