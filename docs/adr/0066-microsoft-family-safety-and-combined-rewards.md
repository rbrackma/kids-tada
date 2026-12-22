# ADR-0066: Microsoft Family Safety as a Third Screen-Time Provider, and Rewards Given in Several Places at Once

**Date:** 2026-12-22
**Status:** Proposed. The code is built and off by default. **Reading works on
a real family (2026-12-22, see "Spike results"); so does adding time on Microsoft's side; a locked PC opening is not proven yet.** The
[spike runbook](../spikes/familysafety-spike.md) says what is left; this ADR becomes Accepted once it passes.

**See also:** [ADR-0046](0046-screen-time-rewards-and-family-link.md) (screen-time rules, the provider seam) ·
[ADR-0048](0048-steam-playtime-rewards.md) (Steam, the module this one copies) ·
[ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md) (what a child can reach) ·
[ADR-0025](0025-additive-schema-repair.md) (nullable columns are added by themselves) ·
[Enable the Family Safety module](../how-to/enable-familysafety.md)

## Context

Kids-TaDa can give time in Google Family Link (phones, tablets) and Steam (games). A Windows PC has its own
lock: **Microsoft Family Safety**. Two things follow.

1. A child who earns 15 minutes of Steam can't use them if Windows itself is locked. On a supervised PC the
   two go together.
2. A household wants to say it once: *"this list is finished: 15 minutes on the PC **and** 15 in Steam"*.
   Today that takes two separate rules, and the child must tap two cards.

### What we found about connecting to Family Safety

Microsoft offers **no official API** for it, and none in Microsoft Graph. Two MIT community projects talk to the
service behind the Family Safety phone app: [pyfamilysafety](https://github.com/pantherale0/pyfamilysafety) and
[HAFamilySafety](https://github.com/noiwid/HAFamilySafety). From their source code:

| Question | Answer (read in their code, not tested here) |
|---|---|
| Sign-in | OAuth. The parent signs in on Microsoft's own page, lands on a blank page, and copies its address. No password and no cookie reaches Kids-TaDa. |
| What the token opens | Family Safety only (`service::familymobile.microsoft.com::MBI_SSL`): not mail, not OneDrive. Narrower than the Family Link cookie. |
| How long it lasts | Unknown. The refresh token is **replaced at each refresh**: the newest one must be saved every time, and only one program may use it. |
| Windows limits | Read and write: minutes per day, allowed hours per day, limits on or off. |
| "More time now" | Yes: `AllowUntil`, a window that ends at a clock time. |
| Lock now | Yes: `BlockUntil`. |
| Time used today | Yes, all of the child's devices of one platform together. |
| Xbox | Needs a second, browser-cookie sign-in that can expire within a day. |

## Decision

### Step 1: a `family_safety` provider and its own module

One more entry in `INCENTIVE_PROVIDERS`, and an optional container **`kids-tada-familysafety`**
(`modules/familysafety`, port 8008, Compose profile `familysafety`). It has the same two switches, the same
`POST /grant` contract and the same promise as the others: **a grant that fails never takes the reward away**;
it waits in Admin's "to grant" list.

- **Windows only.** Xbox is left out: a sign-in that dies daily is worse than no automation.
- **Sign-in** on the module's own page `/admin/login`: open Microsoft's page, sign in, paste the address of the
  blank page. The token is kept only if that account's family contains the configured children, it may read
  their limits, and it isn't recognised as a child's account. It lives in one file on the module's volume, never in `.env`, never in a log.
- **No kiosk renewal** like Steam's QR code: pasting an address isn't a tap on a wall screen. The kiosk's ⚙️
  turns orange (💻⚠️) and shows the steps and the guide's QR code, on the same card as Steam and Family Link
  (`ConnectionCard.tsx`; a new provider uses it too).

### Step 2: how the minutes are added

`FAMILYSAFETY_GRANT_METHOD` picks one of two:

| | `daily` (default) | `window` |
|---|---|---|
| What it does | Raises **today's** limit by N minutes; puts it back after midnight | Unlocks Windows from now until now + N minutes |
| If the PC takes 5 minutes to start | Nothing lost | 5 minutes lost |
| If the child had time left | The minutes add to it | Both run at the same time: part of the reward is lost |
| Left to undo | Yes: next week's same day must get its old limit back | Nothing |

`daily` is fairer, so it is the default. The undo is the one `weekly` already uses for Steam: what to restore is
written down **before** Microsoft is asked, a timer restores it after midnight and shortly after each start, two
rewards on one day go back to the first original value, and **a limit a parent changed meanwhile is left alone**.

Every write is read back. If Microsoft doesn't show the new limit, the grant counts as failed.

Special days:

- **No allowed hours left today**: the reward goes on hold (`not_playable_today`), as for Steam. "Allow anyway"
  in Admin opens a window from now, whatever the method.
- **A parent locked the PC**: on hold too (`locked_by_parent`). Kids-TaDa **never lifts a parent's lock by
  itself**; "Allow anyway" does, because then a parent asked.
- **No limit today**: the reward is recorded and nothing is written.

### Step 3: one finished list, several rewards

A rule can be **linked** to others: same child, same lists, one provider each, each with its own minutes. In
Admin the rule form gets *"Also give in…"*, and an existing rule can be extended the same way.

- Each part stays a normal rule and a normal reward, joined by a shared `bundle_id` (nullable, so ADR-0025 adds
  the column by itself, and rules from before are untouched).
- On the kiosk a bundle is **one card and one tap**. That tap claims every part; each is then granted on its own,
  **Windows first, then Steam**, so the PC is open when the game is.
- **One part failing never blocks the others.** The card then says which part waits for a parent, and Admin
  shows that part alone.
- Switching off or deleting one part leaves the other.
- A Family Link part where the child chooses an app: the choice is asked on that card, as today.

*Rejected: one rule row holding a list of providers.* Grant, hold, decline and history exist per reward. One row
with several half-done states would need all of them rewritten, and "half granted" would have no honest status.

**Statistics.** 15 minutes on Windows plus 15 in Steam is one quarter of an hour of play, not two. Totals of
minutes earned count a bundle once, at its largest part. Figures per provider stay complete.

### Step 4: Admin and the kiosk's 🎮 card

Admin gets a **Family Safety** section like Steam's: sign-in state, limits and hours per day, and +15/30/60
minutes today. The kiosk's 🎮 card shows Windows next to Steam and Family Link: hours, limit, used, left.

### Not now

Ideas the same connection would allow, each needing its own decision: a limit on one Windows app, answering a
child's "more time" request from Admin, locking the PC at bedtime, and Windows time in 📊 Stats.

## Consequences

**Good**

- One tap opens both locks that stand between a child and the game they earned.
- The credential is the narrowest of the three providers.
- Families without the module see no difference.

**Bad**

- An unofficial API can change on any day. Rewards then wait for a parent, as with the others.
- `daily` leaves a raised limit if the NAS stays off past midnight. It is put back at the next start.
- Anyone on the home network who finds port 8008 can change limits, exactly as for the other modules
  (ADR-0049). A child who wants to know will find it.
- A sign-in that lasts an unknown time. The module logs when it stops working, so we will learn.

## Spike results

**2026-12-22, one real family, from a PC:**

| Check | Result |
|---|---|
| Sign in as a parent on Microsoft's page, paste the address | Works |
| Family members, which one is the supervised child | Works |
| Weekly Windows limits, allowed hours, lock state, time used today | All read without error |
| Renewing the sign-in, twice in a row | Works. Microsoft replaced the refresh token, and the saved one worked |
| Ending extra time (`Cancel`) | Accepted, with none running: proves little |
| Opening Windows for 5 minutes (`AllowUntil`) | Accepted, and Microsoft showed it. Whether it opens a **locked** PC is not tested yet: the Windows limits were switched off |
| Switching Windows limits on and off | Works, about 5 s each |
| Raising today's limit by 5 minutes, then putting it back | Works, about 7 s each. The schedule at the end was identical to the start |
| A **locked** PC opening, and Steam starting on it | **Not tested yet** |

A family can have limits filled in but **switched off**. Rewards then change nothing, because the PC is already
open.

## To verify on a real family

1. Does the sign-in work, and is the new token saved after each refresh? Is a **child's** sign-in refused?
2. How long does it last? (Measured by the module's log.)
3. Does raising today's limit show in the Family Safety app, and is it put back after midnight?
4. How soon does a **running** or **already locked** PC notice?
5. Does `AllowUntil` open a PC whose time is used up, or outside its allowed hours?
6. With Windows open, does Steam start, or does it need its own permission under Windows' app limits?
7. If the family uses one limit shared by PC and Xbox, what does the schedule look like? The module refuses to
   write when it finds no Windows schedule, rather than guess.
