# How-To: Reward a Finished List with Screen Time or Playtime

A child finishes a whole list ("Avant de jouer": tidy the room, set the table, brush teeth) and
wins time on a screen: 15 minutes of Steam play, or 20 minutes on a Family Link tablet. This
guide sets that up from start to finish, then follows it on both screens at once: **Admin on
the left** (the parent), **the kiosk on the right** (the child).

Every screenshot below comes from a local demo with made-up children (Lina and Hugo) and a
household set to French. It shows the Admin Dashboard layout of
[ADR-0065](../adr/0065-admin-dashboard-themed-tabs.md): since
[ADR-0067](../adr/0067-admin-phone-first.md) Admin looks different and screen time has its own place,
📱 Écrans. The paths in the text are the new ones; the steps are the same.

![The whole story, frame by frame](assets/reward-list/story.webp)

**What it needs:** Kids-TaDa running, at least one list for the child, and nothing else. The
time can always be granted by hand. With the [Steam](enable-steam.md),
[Family Link](enable-familylink.md) or [Family Safety](enable-familysafety.md) module running, it is granted automatically instead.

**The rules behind it:** [functional specification §6](../spec/functional-spec.md#screen-time-rewards-adr-0046),
[Flow 10 in the specifications](../../doc-as-code-specifications/) (nodes 57-65),
[ADR-0046](../adr/0046-screen-time-rewards-and-family-link.md) and
[ADR-0048](../adr/0048-steam-playtime-rewards.md).

## 1. Make the list: Admin → Famille → 📋 Listes

One list is one section of the child's column on the kiosk, and the reward is earned when
**every task of that list is ticked today**.

1. Admin → **Famille** → **📋 Listes**.
2. Under the child's name, **+ Nouvelle liste**. Give it a name ("Avant de jouer") and keep the
   days it should show on (all seven by default), then **Créer**.
3. Type each task in **Ajouter une tâche** and press Enter.

The kiosk shows the new list within a minute (or right away after a reload).

![1. Admin: Lina's list « Avant de jouer » with three tasks. Kiosk: the same three tasks, unticked](assets/reward-list/01-list.webp)

> **With Google Tasks as the source**, the list is made in the Google Tasks app instead, named
> by the rule (`LMMJVSD - Lina - Avant de jouer`), and 📋 Listes shows it read-only. See
> [Manage the tasks from your phone](manage-tasks-from-your-phone.md). Everything from step 2
> on is the same.

### Changing an existing list later

A list that already earns a reward can be edited at any time in the same place. Rename it,
add or remove a task, change its days. The rule from step 2 follows the list, not its name.
Two cases to know:

- **Adding a task after the child has finished the list** makes it unfinished again. An
  unclaimed reward disappears and comes back as soon as the new task is ticked.
- **A reward already claimed is never taken back.**

## 2. Set the reward: Admin → Famille → 📱 Écrans → 📱 Temps d'écran

In **Nouvelle règle**:

| Field | In the example | What it means |
|---|---|---|
| **Fournisseur** | Steam | Where the time is granted: **Steam** (the child's whole account, any game) or **Google Family Link** (a device, optionally an app), or **Microsoft Family Safety** (a Windows PC) |
| **Quand … a fini la liste** | Lina, ✓ Avant de jouer | The child, then one or more of their lists. Several ticked lists = all of them must be finished |
| **il gagne** | 15 min | The minutes |
| **sur** | Lina | Steam: the account. Family Link: the device, picked from the real account when the module is running |
| **Jeu / Application** | Minecraft | Optional: only a label for Steam; for Family Link, the app the minutes are for. Tick several to let the child choose |

Then **+ Ajouter**. The rule appears below the form, where its minutes can be changed, and
it can be switched off (**active**) or deleted (✕).

![2. Admin: the rule form filled in: Steam, Lina, Avant de jouer, 15 min, Minecraft](assets/reward-list/02-rule.webp)

### One list, time in several places

Steam minutes are no use on a PC that Windows has locked. So one finished list can give both: under
**Donner aussi du temps ailleurs**, tick the other provider and choose its minutes. For a rule that already
exists, use **+ Donner aussi dans…** below it.

The rules then show in one dashed frame. On the kiosk it is **one card and one tap**: *Tu as gagné 15 min
de jeu Steam et 15 min d'ordinateur*. If one of the two can't be given, the other still is, and only the
missing one waits for you in **À accorder**. Deleting or switching off one leaves the other.

To combine with **Family Link**, choose Family Link as the *Fournisseur* and tick the others.

## 3. The child ticks the tasks

Each tick earns its coin as usual.

![3. Kiosk: the first task ticked, +1 coin](assets/reward-list/03-tick-1.webp)

When the **last** task of the list is ticked, the kiosk celebrates…

![4. Kiosk: « Bravo ! » after the last task](assets/reward-list/04-bravo.webp)

…and a 🎮 card (📱 for Family Link) appears right under the list: *Bravo, tu as fini la
liste 1 ! Tu as gagné 15 min de jeu Steam (Minecraft) — clique ici*.

![5. Kiosk: the reward card under the finished list](assets/reward-list/05-earned.webp)

## 4. The child claims it, the parent grants it

The child taps the card. It turns into *Demandé … Maman ou Papa va l'activer*.

- **With the provider's module running** (Steam or Family Link), Kids-TaDa grants the minutes
  itself right away, and the card goes straight to the last state below.
- **Without it**, or if the automatic grant fails, the reward waits in Admin → Famille →
  📱 Écrans → 📱 Temps d'écran → **À accorder**, with a red counter. Give the time in the
  provider's own app, then tap **✓ Accordé**.

![6. Admin: « À accorder » lists +15 min for Lina, with ✓ Accordé. Kiosk: « Demandé »](assets/reward-list/06-claimed.webp)

Once it is granted, the kiosk card says so, and the reward moves into the **Historique (14
derniers jours)** under the rules.

![7. Admin: nothing left to grant, a 14-day history. Kiosk: « Tu as gagné 15 min de jeu Steam en plus ! »](assets/reward-list/07-granted.webp)

## Good to know

- **One reward per rule per day.** Finishing the list twice the same day doesn't pay twice.
- **An unclaimed reward expires at midnight**. A claimed one stays in **À accorder** until it is
  granted, however old.
- **Steam on a day without allowed hours**: the Steam module holds the reward and asks you
  (**Décision requise**: allow today anyway, or refuse). See [Enable Steam](enable-steam.md).
- **Coins instead of time**: for a one-off "well done", use 🎁 Bonus de pièces in the same
  sub-tab. To let children spend coins on a treat, use 🎯 Récompenses.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| The list isn't offered in **Nouvelle règle** | Admin read the lists when it opened. Reload the page after making a new list |
| The last task is ticked but no card appears | Check the rule is **active**, for this child, and ticks this list. A list not shown today (its days) can't be finished today |
| The card stays on *Demandé* | Nothing granted it yet: see **À accorder** in Admin. With a module, Système → 🧩 Modules shows whether it is running |
