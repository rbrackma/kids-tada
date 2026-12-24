# ADR-0064: Family Stats Over Time, and a "How Was Your Year"

**Date:** 2026-12-20
**Status:** **Accepted** (2026-12-20, with the answers to the open questions below). Functional
only: what parents and children see, and what must be recorded for it. How it's built (queries, charts, storage) comes with the first step's PR.
Technical measures of the server (CPU, memory, disk) are out of scope: they belong to a
separate, technical section if ever needed ([ADR-0054](0054-memory-measured-before-alerts.md)
already covers memory).

**See also:**
- [ADR-0005](0005-coin-reward-idempotency.md), [ADR-0014](0014-task-undo.md): the coin ledger,
  where every coin earned or spent is a row that is never deleted.
- [ADR-0013](0013-configurable-coin-pooling.md): the family pot.
- [ADR-0046](0046-screen-time-rewards-and-family-link.md),
  [ADR-0048](0048-steam-playtime-rewards.md): screen time earned (Family Link, Steam).
- [ADR-0047](0047-super-stop-and-super-listen.md): superhero countdowns and their penalties.
- [ADR-0053](0053-admin-history-lists-paged.md): Admin's history lists, which show single
  events, not trends.
- [ADR-0063](0063-lists-managed-in-kids-tada-google-tasks-optional.md): the local copy of
  every task list, which makes "how many tasks were there" knowable.

## Context

Kids-TaDa hands out incentives every day: coins for tasks, homework, grades and scans, parent
bonuses, rewards bought with coins, and screen time earned by finishing lists. Admin shows
what happened today and a paged history of single events. It never answers the questions
parents actually ask after a few months:

- **What is feasible?** How many coins does a child really earn in a normal week? If a reward
  costs 200 coins, is that two weeks of effort or two months? Is the price of the rewards
  right, or are they out of reach?
- **What did the coins become?** Which rewards were bought, when, and how many coins are
  sitting unused?
- **Is it working?** Has the coin rate gone up or down since the start of the school year? Did
  a new list, a new reward or a holiday change anything?
- **Screen time:** how much play time did a child earn, and how much did they actually play?
  Is it more or less than last month? Does earned time get used, or is it mostly unused?
- **The year:** at the end of the year, a "how was your year" for each child: something to
  look back on together, not a report card.

Most of the raw material is already there, kept forever, never pruned:
- **The coin ledger** (`coin_transactions`): every coin with its date and its reason
  (`task_completion`, `homework_completion`, `homework_ahead`, `grade_acknowledgement`,
  `document_filing`, `bonus`, `reward_redeemed`, countdown penalties, and their undos).
- **Completed tasks** (`task_occurrences`), with their day and title.
- **Parent bonuses** (`coin_bonuses`), with the message to the child.
- **Rewards** (`rewards`), with the day each one was bought.
- **Screen time earned** (`screen_time_rewards`): minutes, provider, device or game, and
  whether it was claimed, granted, held or declined.
- **Superhero countdowns** (`countdowns`): followed in time, or penalised.
- **Homework done and grades acknowledged.**
- **Steam play time** (in the Steam module): the child's running total, saved the first time
  the module is asked about a day. That only happens when someone opens Admin's Steam section,
  so most days have no record yet (see missing record 2).

Three things are missing:
1. **A bought reward's title and price can change afterwards.** A reward is bought once: the
   purchase is the `redeemed_at` date on the reward's own row, and undoing it clears that date.
   The ledger keeps only `reward_redeemed` and the amount. So if a parent renames or re-prices
   the reward later, last year's purchase reads with today's title and price, and an undone
   purchase leaves no trace of what it was.
2. **Time played is not in the backend, and not recorded every day.** Steam's running totals
   stay in the Steam module, saved only on days someone opened Admin's Steam section. For
   Family Link, nothing about time actually used is recorded at all.
3. **How many tasks there were on a day.** Only done tasks are recorded, so "8 of 10 done"
   can't be known for the past. With Google Tasks the open tasks were never stored. The local
   copy from ADR-0063 now holds every list, so this can be recorded from now on.

## Options considered

| Option | For | Against |
|---|---|---|
| **A. A 📊 Stats section in Admin**, built on the history Kids-TaDa already keeps, plus a yearly summary | Parents already use Admin; nothing leaves the house; no new tool | Charts to build and keep in three languages |
| B. Only a spreadsheet export (CSV) | Least work | Parents have to build the charts themselves; nobody does |
| C. An external dashboard (Grafana, Home Assistant) | Powerful charts | A second system to install and secure; far beyond what a family sets up |

## Decision

**Option A.** A **📊 Stats** section in Admin, per child and for the whole family, and a
**year in review** at the end of each year. A CSV export of the same figures comes along,
for parents who want their own spreadsheet.

### What Admin shows

Every view picks a **period** (week, month, school year, calendar year) and a **child** or
**the family**. Figures come with the same figures for the previous period, so "more or less"
reads at a glance.

1. **Coins earned**, per week or month, split by where they came from: tasks, homework,
   working ahead, grades, scans, parent bonuses. **Coins lost** (countdown penalties) are shown
   apart, never netted against what was earned.
2. **Coin rate**: average coins per day, month after month. A line that shows whether effort
   went up or down, with school holidays marked (ADR-0061 already knows them).
3. **What the coins became**: each reward bought, with its date and the price **as it was on
   that day**, the coins spent per month, and the coins still unspent. For the family pot
   (ADR-0013), the same for the pot.
4. **What is feasible**: for each reward in the current catalogue, how long it takes at the
   child's recent rate ("about 3 weeks at 9 🪙 a day over the last 2 months"). This is the
   figure that helps a parent price a new reward. It is an estimate and says so.
5. **Incentives given**: parent bonuses (how many, how many coins, the messages), rewards
   bought, screen time earned. A parent sees what they actually handed out, not what they
   meant to.
6. **Screen time earned**: minutes per week or month, per provider (Family Link, Steam) and
   per device or game, and what happened to it: granted by itself, granted by a parent, held,
   declined.
7. **Screen time used**: minutes actually played per day, week or month, next to the minutes
   earned for the same period, and the trend ("12 % less play than last month"). For Steam
   only at first (step 3), Family Link when its usage can be read (open question 2).
8. **Tasks**: tasks done per week or month, per list. From the day recording starts (step 1),
   also **how many of the day's tasks were done**, per list, so a list that's always half
   done stands out.
9. **Superhero countdowns**: how many were started, followed in time, or penalised, month by
   month. Fewer penalties over time means it works.
10. **School** (when the school module is on): homework ticked, how much ahead, grades that
    earned a coin.

### The year in review

At the end of each calendar year, and on demand for a school year, Admin offers a **"How was
your year"** page per child:
- the coins earned, and the best month;
- the rewards bought, in order, with their dates;
- the screen time earned and used;
- the tasks done, the longest run of days with every task done;
- the parent bonuses received, with their messages;
- the superhero countdowns followed in time.

It reads like a story, not a table, and it can be printed. **On the kiosk**, between Christmas
and early January, a parent can switch on a card that shows the child their own year, in their
own column. The kiosk version only shows what went well (coins, rewards, bonuses, best month);
penalties and "half done" lists stay in Admin.

### Rules

- **Kept at home.** Stats are worked out on the NAS from Kids-TaDa's own data and are never
  sent anywhere. The export is a file a parent downloads.
- **No comparison between children on the kiosk.** Admin can show siblings side by side, for
  parents. The kiosk never ranks one child against another.
- **Nothing new about the child is tracked** beyond the three missing records below, which
  only complete what Kids-TaDa already does: no location, no app-by-app spying, no timing of
  how long a task took.
- **History starts when it was recorded.** Figures that need a new record (reward prices,
  time played, tasks per day) start on the day it was introduced; earlier periods say "not
  recorded yet" instead of showing zero.
- **Undos count as undone.** A task undone or a reward refunded doesn't appear, the same as
  everywhere else in Kids-TaDa.
- Admin texts in French, English and German, like the rest (ADR-0051).

### What must be recorded from now on

1. **The reward's title and price at the moment it was bought**, kept with the purchase.
2. **Time played per child per day**, copied into the backend from the providers' modules:
   Steam's right away (the module now saves each child's running total every day by itself, not
   only when Admin asks), Family Link when its usage can be read.
3. **The day's task count per list** (tasks there were, tasks done), taken from the local copy
   of the lists at the end of each day.

## Consequences

- Parents can price rewards from real figures, see whether incentives work, and look back on
  a year with each child.
- Existing history (coins, rewards bought, bonuses, screen time earned, countdowns, tasks
  done) gives useful stats from the first release. The new figures fill in over time.
- Admin gets its first charts. They must stay readable on a phone, where parents use Admin.
- The year in review is a new kiosk surface for a few days a year. It follows the portrait
  layout rules (ADR-0060) and is off unless a parent switches it on.
- A rule like "never delete history" becomes a promise: pruning old rows later would break
  the stats. If the database ever needs slimming, old days get summarised first, never
  dropped.

## Open questions, answered (2026-12-20)

1. **School year or calendar year?** Both are offered in Stats. The year in review defaults to
   the **calendar year**, with the school year on demand.
2. **Family Link usage**: still open. Whether Google's unofficial API shows time actually used
   per day needs a read-only spike, run on the NAS (never locally with the real cookie). Until
   then, "time played" is Steam only and says so.
3. **How far back the "what is feasible" rate looks**: the **last 8 weeks**, school holidays
   left out.
4. **Children seeing stats all year**: **not now**. To decide after parents have used the Admin
   side.

## Steps

One PR each:
1. **Record what's missing**: a reward's title and price at purchase, the day's task count per
   list, Steam's daily play time in the backend. *Done (#143).*
2. **Admin 📊 Stats**: coins earned and lost, coin rate, what the coins became, incentives given,
   screen time earned, tasks, countdowns, school. Plus the CSV export. *Done: Admin → Famille → 📊 Stats, `GET /stats`
   and `GET /stats.csv`. A period still running is compared with the same days of the one before
   (1–20 December with 1–20 November). School holidays are not marked on the rate yet.*

   | All the family, a month (desktop) | Lina, a month (phone) |
   |---|---|
   | ![Stats for the family](assets/0064/stats-family-desktop.webp) | ![Stats for Lina on a phone](assets/0064/stats-lina-phone.webp) |
3. **Play time used**: Steam next to earned; Family Link after open question 2. *Steam done: the 📱 Screen time card
   shows Steam time played next to Steam time earned, day by day (week), week by week (month)
   or month by month (year), and played against the period before. "Played" is all of the
   day's Steam time, the time a child had anyway included. Family Link still waits for open
   question 2.*

   | All the family, a month (desktop) | Lina, a month (phone) |
   |---|---|
   | ![Steam played and earned](assets/0064/play-time-family-desktop.webp) | ![The same on a phone](assets/0064/play-time-lina-phone.webp) |
4. **"What is feasible"** for each reward. *Done: a "What is feasible" card in 📊 Stats and
   `GET /stats/feasible`. The pace is the coins kept per day (earned minus lost, purchases
   aside) over the last 56 days, yesterday back, from a child's first coin if later. For each
   reward not bought yet: the time at full price and the time left from today's balance. The
   family pot adds the pooled children's paces. School holidays come from the timetable with
   ADR-0061's rule: more than 3 days in a row without a lesson held. Past lessons stay in the
   school module's database, so the last 8 weeks can be read back. A child without a timetable,
   or the school module not answering: every day counts, and the card says so.*

   | All the family (desktop) | Lina (phone) |
   |---|---|
   | ![What is feasible](assets/0064/feasible-family-desktop.webp) | ![The same on a phone](assets/0064/feasible-lina-phone.webp) |
5. **The year in review**: the Admin page, then the optional kiosk card. *Admin page done: 📊 Stats → 📖 "How was your
   year?" (`#family/stats/year`, `GET /stats/year-review`), per child, by calendar or school year, with a print button.
   In January it opens on the year that has just ended. It holds only what went well: coins lost and penalties are not
   even sent. The longest run counts days with every task of every list done; a day without a task (or with the NAS
   off) neither counts nor breaks it. A child who shares the family pot also sees the pot's rewards.*

   *Kiosk card done: off until a parent switches it on, under the same page in Admin. From 25 December to 6 January each
   child's column has one more line, 📖 "Your year 2026"; a tap opens their year over their own column only, so two
   children can each read theirs. It shows coins, best month, rewards and bonuses with their messages, and nothing else is
   sent to the kiosk (`GET /kiosk/children/{id}/year-review`). A child with an empty year has no card. It is
   never kept in the kiosk's offline copy: without the network, there is no card.*

   | Lina, on a computer | Hugo, printed |
   |---|---|
   | ![A child's year in Admin](assets/0064/year-review-desktop.webp) | ![The same on paper](assets/0064/year-review-print.webp) |

   | On the kiosk | Both opened |
   |---|---|
   | ![One more line in each column](assets/0064/year-review-kiosk.webp) | ![Each child's year over their own column](assets/0064/year-review-kiosk-open.webp) |
