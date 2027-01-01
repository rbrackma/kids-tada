# How-To: Get Started

From nothing to a child ticking their first task on the wall screen. Every step ends with
**how to check it worked** and **what to do if it didn't**. The kiosk follows along: until
everything works, it shows a live checklist of these same steps.

> **👉 Only want to see it?** Go to **[kidstada.fr](https://kidstada.fr)** and use the demo in your browser. This page is for installing it.

Works the same on a PC (Windows, macOS, Linux, with Docker Desktop) and on a NAS. NAS
specifics (SSH, `sudo`, Watchtower) are in [Deploy on Synology NAS](deploy-on-synology-nas.md).

> **Kids-TaDa is open source.** Use it, fork it, change it for your family. If you build
> something other households would like, send it back: see
> [CONTRIBUTING.md](../../CONTRIBUTING.md). Questions and bugs go to
> [GitHub issues](https://github.com/rbrackma/kids-tada/issues).

---

## Step 1 — Start the containers

Get the repository, copy the settings file Docker looks for, start everything:

```bash
git clone https://github.com/rbrackma/kids-tada.git
cd kids-tada
cp .env.example .env
docker compose pull           # on a NAS: sudo docker compose pull
docker compose up -d          # on a NAS: sudo docker compose up -d
```

Nothing else is needed yet: no Google account, no child. Every line of `.env` is optional and starts with a `#`: leave
it alone unless your time zone isn't Paris's, or you want an optional module.

**Check it worked:** open the kiosk at `http://<host>:12345` (`localhost` on a PC, the NAS's
address otherwise). You see the Welcome screen with its checklist, and step 1 is ✅.

**Rather look around first?** Write `DEMO_MODE=true` in `.env` and run `docker compose up -d` again: a sample child,
**John**, shows three made-up tasks to tick, under a yellow **Demo mode** banner. **Next steps →** leads to the checklist.
John goes as soon as you add a child.

| Welcome screen | Demo mode (`DEMO_MODE=true`) |
|---|---|
| ![Welcome screen](assets/get-started/1-welcome.webp) | ![Demo mode](assets/get-started/2-demo.webp) |

The three tiles at the top of the Welcome screen open the **specifications** and the
**documentation** (both as code) right on the kiosk, and give a QR code to the project on
**GitHub**, where you report issues and contribute.

> **Trying the checklist's Google scenarios without a Google account?**
> `scripts/onboarding_demo_backend.py` starts the backend with a made-up household and a fake
> Google, one scenario at a time (`welcome`, `demo`, `no-list`,
> `first-task`). It's how the screenshots here were taken.

**If it didn't:**

| You see | What to do |
|---|---|
| The page doesn't load at all | `docker compose ps`: is `kids-tada-kiosk-ui` `Up`? Is port 12345 free? |
| Step 1 is ❌ "the backend doesn't answer" | `docker compose logs kids-tada-backend`. The last lines say why. |
| `unauthorized` or `denied` on `docker compose pull` | The images are public, so an old login is in the way: `docker logout ghcr.io`, then pull again. |

---

## Step 2 — Add your first child

Open **Admin → Système → 👧 Enfants** (`http://<host>:9999`), touch **Ajouter un enfant**, give a first name and a
colour, then **Ajouter**. No file to edit, nothing to restart. While there is no child, Admin's first page leads there too.

**Check it worked:** within a minute the demo banner disappears and your child's column is there. Since there's no
list yet, the column says why (next step).

More children: [Add an extra child](add-an-extra-child.md).

---

## Step 3 — Add the task lists

Two ways, and you choose for each child:

- **In Kids-TaDa:** you make the lists in Admin, and they stay at home in Kids-TaDa's own database. Nothing else to
  set up.
- **In Google Tasks:** you make them in Google's app, also away from home. It needs a Google account connected once.

You can switch later in Admin → Famille → 📋 Listes
([ADR-0063](../adr/0063-lists-managed-in-kids-tada-google-tasks-optional.md)).

### In Kids-TaDa

Open Admin at `http://<host>:9999` → **Famille** → **📋 Listes**, then:

1. **+ Nouvelle liste** for the child: give the list a name (it's the section title on the
   kiosk, e.g. `Morning`) and tick the days it shows.
2. **Ajouter une tâche**, such as `Brush your teeth`, with an optional time. A list's tasks come
   back on each of its days by themselves: no "repeat daily" to set.

Admin works well on a phone, so you can do this from the sofa.

**Check it worked:** within a minute the task appears in John's column and the checklist's
step 3 turns ✅. If the column stays empty, it says why: no list yet for this child, or none
for today's day of the week.

### In Google Tasks

<details>
<summary><b>1. Connect the account</b>, once</summary>

This needs a Google Cloud project with the Tasks API enabled, an OAuth client, and a token
generated once from it. The full walkthrough is in
[Test locally, section 1](test-locally.md#1-google-tasks-api-credentials) (creating the project and
client) and [section 3](test-locally.md#3-first-time-oauth-token) (the token).

You end up with a **`token.json`** file. Give it to Kids-TaDa in the child's form
(**Admin → Système → 👧 Enfants**): open **Google Tasks** and touch **Ajouter une autre connexion Google**. Kids-TaDa tries it with Google, then keeps it
encrypted. Keep the original somewhere safe.

**Several children, one Google account?** Give the file once. For the others, choose **la même que …** in the same place.

**If the connection fails:**

| The checklist's step 3, or the child's column, says | What to do |
|---|---|
| The connection to Google is missing | No Google file has been added for this child yet. |
| Google rejects the token | It expired or was revoked. Generate it again. A token for an app still in **Testing** expires after 7 days: publish the app (test-locally.md, "Choose an access mode"). |
| Google Tasks doesn't answer | The NAS has no internet, or the Google Tasks API isn't enabled in the project (`Error 403: accessNotConfigured` in the backend logs). |

Whatever goes wrong with Google later, Kids-TaDa keeps a copy of the lists, and you can switch to
it in Admin → Famille → 📋 Listes: [Fix the Google Tasks connection (or stop needing it)](fix-the-google-tasks-connection.md).

</details>

<details>
<summary><b>2. Create the lists</b></summary>

**This is where most people get stuck.** A list only reaches a child if its name follows the
rule:

```
DAYCODE - Childname - Label        e.g.  LMMJVSD - John - Morning
```

- `DAYCODE`: 7 letters, Monday to Sunday, a letter for an active day, `-` for an inactive one.
  French (`LMMJVSD`) or English (`MTWTFSS`) letters both work: `MTWTF-- - John - School` is
  weekdays only.
- `Childname`: the start of the list names set for the child in Admin (empty: their first name, here `John`), in capitals or not.
- The older `John - Morning` (prefix only, every day) still works.

Open [tasks.google.com](https://tasks.google.com), or the Google Tasks app on your phone, with
the account you connected. Create the list and add one task such as `Brush your teeth`, set to
**repeat daily**. Day-to-day managing from the phone, with screenshots, is in
[Manage the tasks from your phone](manage-tasks-from-your-phone.md).

**Check it worked:** within a minute the task appears in John's column and the checklist's
step 3 turns ✅.

**If it didn't, the column tells you why**, with the actual names of the lists it can see:

| The column says | What to do |
|---|---|
| No list matches "John", and lists `Groceries`, `Jon - Morning` ← closest | A typo: rename the list. |
| John's lists aren't scheduled for today | The day code leaves today out. Change a `-` to the day's letter. |
| The list is there, but it has no task for today | Add a task to it. |
| The Google token file can't be found | Add the Google connection again in the child's form (part 1). |

![A column that explains itself](assets/get-started/3-no-list.webp)

</details>

![John's first task](assets/get-started/4-first-task.webp)

---

## Step 4 — Tick the first task

Tap the task on the kiosk. A coin, and a celebration GIF (once
[Giphy is connected](connect-giphy.md), step 5). With
Google Tasks, the task is marked done there too.

**Check it worked:** the checklist's step 4 says ✅ "it works".

**Next, if you like:** make a finished list worth screen time or playtime, with Admin and the
kiosk side by side: [Reward a finished list](reward-a-finished-list.md). No module needed: the
time can be granted by hand.

---

## Step 5 — Celebration GIFs (optional)

A happy GIF for every ticked task, from [Giphy](https://giphy.com). It needs a free key, and about 3 minutes on
your phone. **Nothing goes in `.env`.**

1. Create a free account and an **API** key on [developers.giphy.com](https://developers.giphy.com/dashboard/).
2. In Admin → **Famille** → **🎞️ GIFs**, paste it and tap **Connecter**.
3. Write what each child likes (`cute cats` until you do), tap **Télécharger maintenant**, and approve the GIFs.

**Check it worked:** Kids-TaDa tries the key right away and the page says ✓ connecté. A key that doesn't work is
refused on the spot, with the reason.

**Not interested?** Skip it. The kiosk's ⚙️ blinks with 🎞️ until you open it once, then leaves you alone.

Every step, and what to do if it fails: [Connect Giphy](connect-giphy.md).

---

## Step 6 — Where help lives from now on

The Welcome screen is gone once a child exists. Help stays one tap away: the blue **❓ Help**
button at the very top right. The first time, a blue banner points at it.

| | |
|---|---|
| ![The pointer to Help](assets/get-started/5-help-pointer.webp) | ![Help, Getting started](assets/get-started/6-help-open.webp) |
| A banner shows once where help lives. | ❓ Help → **Getting started**: the same live checklist, plus the docs and GitHub. |

The ⚙️ next to it is for **connections** (Steam, Family Link, Family Safety, Giphy) and database updates.

---

## Step 7 — Optional modules

Each one is off by default and has its own guide:

| Module | Guide |
|---|---|
| Homework, timetable, grades (Pronote, France) | [Enable homework](enable-homework.md) |
| The same, for Schulmanager Online (Germany) | [Enable Schulmanager](enable-schulmanager.md) |
| Scan to NAS, and sorting the scans | [Enable scanning](enable-scanning.md) · [Classify scans](classify-scans.md) |
| OneDrive sync | [Enable storage](enable-storage.md) |
| Screen-time rewards | [Family Link](enable-familylink.md) · [Steam](enable-steam.md) · [Microsoft Family Safety](enable-familysafety.md) |
| The wall screen itself | [Android tablet](setup-android-tablet.md) · [Chromebook](setup-chromebook.md) |

---

## Troubleshooting at a glance

| Symptom | Cause | Fix |
|---|---|---|
| The kiosk shows nothing but a dark background | The browser cache holds data from an older version | Tap 🔄 Refresh, or clear the site's data |
| A child's column is empty | See the card in the column: it names the cause | Step 4 |
| "⚠️ Ask a parent to check your tasks" at the bottom of a column | A list matches the child but doesn't follow the `DAYCODE` naming | Admin shows the suggested new name |
| Changes to `.env` do nothing | The backend reads `.env` once, at start | `docker compose up -d kids-tada-backend` |
| A setting from `.env` seems ignored after an update | `compose.yml` changed (`git pull`) | [Migrate a NAS deployment](migrate-nas-deployment.md) |

Still stuck? [Open an issue](https://github.com/rbrackma/kids-tada/issues), with the backend's
logs (`docker compose logs kids-tada-backend`). Check they hold no names or tokens first.
