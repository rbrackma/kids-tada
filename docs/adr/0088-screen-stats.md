# ADR-0088: Écran Stats — What the Screens Were Used For, and When

**Date:** 2026-12-24
**Status:** **Proposed**: built, and tried with invented figures only. To be accepted once it has run on a real family.

**See also:** [ADR-0064](0064-family-stats.md) (the family's stats) · [ADR-0081](0081-protection-against-floods-of-requests.md) (few calls
to outside services) · [ADR-0082](0082-screens-one-page-per-system.md) (the Écrans pages)

## Context

A parent wants to see how long each app and game was used, per day, week and month, and at what time of the day. Google, Microsoft and
Valve each show a part of it in their own app, and none shows the three together.

What each one tells:

| | Per app | Per day | Time of day |
|---|---|---|---|
| **Family Link** (phone, tablet) | yes, in seconds | yes, the last days | no |
| **Family Safety** (PC) | yes | yes, up to six days back | not used here |
| **Steam** (PC, Steam Deck) | per game | no: only a total since the first game | no |

## Decision

A page **Écrans → 📊 Écran stats** in Admin, with nothing to configure.

### Reading

- **Every 15 minutes** the backend asks each module for a child's use today (`GET /people/{child}/usage`). That is, a day: 96 calls to
  Google and 192 to Microsoft per child, 192 to Steam for all children together. The modules' pause (ADR-0081) still holds.
- **Yesterday is read twice more**, after midnight and after noon, as Microsoft's figures arrive late. The first reading goes
  back six days, where the service allows it.
- **Steam's figures are differences**: the module notes each game's total at the start of a day and keeps two weeks of them. A game's
  name comes from Steam's public shop page, asked with the game's number only.

### When it was used

No service says it in a form all three share, so Kids-TaDa compares two readings: 10 minutes more since the last one means 10 minutes
just before now. **It is an estimate.** After a gap of more than 35 minutes the minutes count for the day, but not for an hour.

### Adding up

- **Phone and tablet** is Family Link. **Computer** is Family Safety or Steam, whichever is higher that day: both see the same game on
  the same PC, and adding them would count it twice. A Steam Deck used on the same day as the PC is therefore counted too low.
- A game both of them name alike is one line in the list, with the higher figure.
- **An average is per day read**, without today, which isn't over. A day nobody could read is left out, never counted as 0.

### What is kept

- Per child, app and day: 400 days, so that a month can be compared with last year's. Per hour: 90 days.
- On the NAS, in the backend's database, under the child's id. Nothing is logged or sent anywhere.
- Only Admin shows it, behind its code when there is one. The kiosk doesn't: the whole room reads it.
- « Tout supprimer » empties a child's figures. Reading starts again the next day, or the services would give the same days back.

## Not chosen

- **Asking every minute**, for exact times: 15 times the calls, on accounts a service may lock.
- **A limit or an alert from this page.** Limits are on each system's page.
- **Adding Steam and Family Safety up.** See above.
- **A page per device.** Only Family Link names the device.

## Consequences

- The hours start on the day this is installed; nobody can give the earlier ones.
- One more reason for the sign-ins to stay valid: the page says when a service was last read, and that it has stopped.
- What a child does on a screen is private. The page is for talking about it, and a child old enough should know that it exists.
