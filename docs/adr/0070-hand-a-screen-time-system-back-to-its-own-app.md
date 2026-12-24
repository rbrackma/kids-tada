# ADR-0070: A Parent Can Hand Family Link, Steam or Family Safety Back to Its Own App

**Date:** 2026-12-23
**Status:** Accepted

**See also:** [ADR-0046](0046-screen-time-rewards-and-family-link.md) (Family Link, rules and rewards) ·
[ADR-0048](0048-steam-playtime-rewards.md) (Steam) ·
[ADR-0066](0066-microsoft-family-safety-and-combined-rewards.md) (Family Safety)

## Context

Admin shows and changes the limits of three systems, and finished lists add time in them. Nothing said **when**
Kids-TaDa writes there, so a parent could believe it replaces their own settings every day. And there was no
way to stop it for one system, short of removing the module from `.env` on the NAS, which also loses the time
left shown on the kiosk.

## Decision

- **One question at the top of each system** in Admin → Famille → 📱 Écrans: *Qui décide des limites ?* Kids Tada,
  or only the system's own app. Each answer says what it changes. The answer also shows under the title while
  the section is closed.
- **It says when Kids-TaDa writes:** when a parent saves limits or adds time in Admin, and when a child claims
  time they earned. Never on its own every day.
- **Handed back, nothing is written there.** The backend refuses every change (409), so an old tab can't either.
  Reading goes on: the kiosk still shows the time left.
- **Rules are kept and stop earning there.** An unclaimed reward of the day is withdrawn at once. In a reward given
  in several places, the other places go on. Taking the system over again brings everything back as it was.
- **Time a child already asked for stays in *À accorder*.** The parent gives it in the system's app and ticks it,
  or refuses it.
- **Per system, not per child.** Kids-TaDa manages all three until told otherwise, as before.
- Stored in a table of its own (`handed_back_providers`, one row per system handed back), so it appears without
  the one-click database update (ADR-0025).

*Rejected: switching off the rules one by one.* It doesn't stop the limits from being changed in Admin, and a parent
would have to remember which ones to switch on again.

**Smaller (2026-12-24).** The question with its two long answers is now one switch, *Kids Tada gère les limites*, with
one line that says what its position means. Under the title, only « Sans Kids Tada » is still shown. What is
written when is explained here and in the guides. The rule for all of Admin is in the `on-off-switches` skill.

## Consequences

- **Time added before the switch still ends as planned.** The modules put a raised limit back after midnight, even
  if the system was handed back in between: otherwise that day's extra time would stay for good. For a Family Link
  *app* limit, this puts back the value from before the reward, even if a parent changed it that same day.
- The modules' own ports are not covered: the refusal is in the backend, the only one that calls them (ADR-0049).
- An Admin older or newer than the backend simply doesn't show the switch.
