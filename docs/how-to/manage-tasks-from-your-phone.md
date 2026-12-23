# How-To: Manage the Kiosk's Tasks from Your Phone

> **This guide is for households that chose Google Tasks.** Google is optional: without it, the
> lists are made in Admin → Famille → 📋 Listes, which also works well on a phone at
> home ([Get started](get-started.md), step 4). The choice, and the switch, is in that same place
> ([ADR-0063](../adr/0063-lists-managed-in-kids-tada-google-tasks-optional.md)).

With Google Tasks as the source, the kiosk shows what's in **Google Tasks**. You add, rename and
reorder chores in the Google Tasks app on your phone (Android or iPhone), or at
[tasks.google.com](https://tasks.google.com), with the Google account the kiosk is connected to
([Get started](get-started.md), step 2). Admin's 📋 Listes then only shows Kids-TaDa's copy,
read-only.

It also works the other way round. When a child ticks a task on the kiosk, it's ticked in
Google Tasks too, so you can check from anywhere whether the evening routine is done.

The screenshots below are mock-ups with made-up children (Lina and Hugo). They follow the
Google Tasks app's layout. Notes in orange are ours, not part of the app.

## 1. One list per child and routine, named by the rule

A list only reaches a child if its name follows this rule:

```
DAYCODE - Childname - Label        e.g.  MTWTF-- - Hugo - Morning
```

| Part | What it is |
|---|---|
| `DAYCODE` | 7 characters, Monday to Sunday: the day's letter when the list runs that day, `-` when it doesn't. English (`MTWTFSS`) or French (`LMMJVSD`) letters. `MTWTF--` = school days only, `MTWTFSS` = every day |
| `Childname` | The start of the list names set in Admin → Système → 👧 Enfants (empty: the first name), in capitals or not |
| `Label` | Free text. It's the section title on the kiosk (`Morning`, `After school`, `20:30 - after dinner`) |

In the app: the tabs at the top → **+ New list**.

![Creating a list: the name links it to a child and to days of the week](assets/phone-tasks/2-new-list-name.webp)

A list whose name doesn't follow the rule is ignored, and the kiosk's empty column tells you
which lists it saw and which name is closest. See the troubleshooting table in
[Get started](get-started.md#step-4--create-the-first-task-list).

## 2. Add the tasks, and make each one repeat daily

Inside the list, **+** adds a task. Number them if the order matters (`1. Set the table`,
`2. Brush your teeth`).

**Set every task to repeat: Daily.** Open the task, tap the date, choose **Repeat → Daily**.

![A task's details: Repeat set to Daily](assets/phone-tasks/3-repeat-daily.webp)

Why it matters: when a child ticks a task, it's completed in Google Tasks. A task that doesn't
repeat stays completed, and from the next day on it never comes back to the kiosk. A daily
repeat makes Google bring it back every morning. The list's `DAYCODE` still decides which days
the kiosk shows it, so a daily task in an `MTWTF--` list only appears on school days.

## 3. Follow along from anywhere

Open the child's list in the app. What the child ticked on the kiosk is under **Completed**,
and what's left is above it.

![A child's evening list: two tasks done on the kiosk, four still to do](assets/phone-tasks/1-child-list.webp)

- **A tick by mistake?** Undo it in Admin (the recent completions list). Kids-TaDa takes the
  coin back and reopens the task in Google Tasks too. Unticking only in the app doesn't
  reach the kiosk.
- **A task for today only** (a one-off errand): add it without a repeat. It shows today and
  doesn't come back.
- **Holidays:** change the list's `DAYCODE` to `-------` to pause it without deleting anything,
  then change it back.

## What's never in Google Tasks

Coins, rewards and the history of who did what live in Kids-TaDa itself, not in Google Tasks.
Deleting or renaming a task in the app doesn't take back coins already earned.
