# Kids-TaDa

Kids-TaDa a.k.a. "Kids Task Dashboard" is an interactive and fun family task screen for children. Goal is to make your children more autonomous by motivating your children to tick themselves their tasks of the moment on a mural touchscreen. This setup works for adults too 😉. It's also an extremely simple way for parents to manage those tasks: in Kids-TaDa's own Admin page, or in Google Tasks if the family already uses it. The system tracks completion, sums up coins, displays happy GIFs, and manages rewards for the coins to trade in. Finishing a whole task list can also earn **screen time**, granted in Google Family Link (see [Modules](#modules)).

## 👉 Start at [kidstada.fr](https://kidstada.fr)

**New here? Don't read this page first: go and try it.** The site shows what Kids-TaDa is, in English, French, German and Dutch, and lets you
use the real thing in your browser with a made-up family. Nothing to install, no account.

[![The home page of kidstada.fr, with the wall screen you can use right there](docs/how-to/assets/readme/site.webp)](https://kidstada.fr)

| [**▶️ Try the demo**](https://kidstada.fr/demo/) | [**🏠 Install it at home**](https://kidstada.fr/#install) | [**📚 Find a guide**](https://kidstada.fr/#guides) |
|---|---|---|
| Two big tours, the kiosk and Admin, then 15 short stories: earn an ice cream, do homework, give more screen time. | What you need, and the few commands to start it. | The site leads you back to the right page of this repository when you want to go deeper. |

[![The two sides of the demo: Emma and Leo's wall screen, and Admin on a parent's phone](docs/how-to/assets/readme/demo-both-sides.webp)](https://kidstada.fr/demo/)

## Install it at home

Start the containers (`cp .env.example .env && docker compose up -d`), open the kiosk at
`http://<host>:12345`, and follow the checklist it shows. The ready-made images aren't public yet: until they are, start it with
`sudo sh scripts/build-from-source.sh`. The full walkthrough, with what to
check at each step and what to do when it doesn't work: **[Get started](docs/how-to/get-started.md)**.

## What is on the screen

<table>
<tr>
<th></th>
<th>Screenshot</th>
<th>What you can do from here</th>
</tr>
<tr>
<td><b>First start</b></td>
<td width="45%"><img src="docs/how-to/assets/get-started/1-welcome.webp" alt="The welcome screen of a new kiosk"></td>
<td>

The kiosk's welcome screen. Every tile opens on the kiosk itself, or as a QR code on your phone:

- **Next steps**: the checklist ticks itself as each step works. The step-by-step guide behind its QR code is [Get started](docs/how-to/get-started.md).
- **📐 Specifications as code**: what Kids-TaDa does, flow by flow ([`doc-as-code-specifications/`](doc-as-code-specifications/)).
- **🏗️ Documentation as code**: how it's built ([`doc-as-code-architecture/`](doc-as-code-architecture/)).
- **🗄️ Database as code**: what it keeps, table by table, and what is encrypted ([`doc-as-code-database/`](doc-as-code-database/)).
- **🐙 GitHub**: the source, issues, and [how to contribute](CONTRIBUTING.md).
- **❓ Help · 🔄 Refresh · 🌙 Sleep** in the top bar. Help stays there once everything works.

</td>
</tr>
<tr>
<td><b>Once it works</b></td>
<td width="45%"><img src="docs/how-to/assets/readme/kiosk-features.webp" alt="The kiosk with two children and every feature on, numbered 1 to 10"></td>
<td>

Two children on a portrait wall screen, every feature on. The numbers match the screenshot and follow the order you would set things up in.
*Admin* is the parents' page, `http://<host>:9999`.

1. **❓ Help**: setup guides, the step-by-step checklist, and what to do when something breaks ([ADR-0050](docs/adr/0050-help-and-assistance-on-the-kiosk.md)).
2. **Task lists.** Each child ticks the tasks of the moment and earns coins; a list shows only on its days. **No Google account needed:** parents make the lists right in Admin → Famille → **📋 Listes** (child, days of the week, optional time). Or, if the family already uses Google Tasks, Kids-TaDa reads the lists from there and keeps a local copy, so it can switch to its own lists at any time ([ADR-0063](docs/adr/0063-lists-managed-in-kids-tada-google-tasks-optional.md)). With Google Tasks, [manage them from your phone](docs/how-to/manage-tasks-from-your-phone.md).
3. **A celebration GIF** for every ticked task: a short, happy GIF picked at random for that child. Each night Kids-TaDa downloads a few new ones from [Giphy](https://giphy.com), using the child's own keywords (dinosaurs, football, cats…); nothing reaches the kiosk until a parent approves it in Admin → Famille → **🎞️ GIFs**. Optional; needs a free Giphy key, pasted in Admin: [Connect Giphy](docs/how-to/connect-giphy.md). *The picture in callout 3 is a stand-in: real GIFs belong to their creators.*
4. **Coins and rewards.** The next reward and how many coins are still missing. Parents set the rewards in Admin → Famille → 🎁 Cadeaux → **🎯 Récompenses** ([ADR-0013](docs/adr/0013-configurable-coin-pooling.md) for a family pot).
5. **List completed.** When a child ticks the last task of a list (here Leo's "After school"), the list can earn a reward: play time (6), set per list in Admin → Famille → 📱 Écrans → **🎯 Liste finie = temps d'écran** ([walkthrough](docs/how-to/reward-a-finished-list.md)).
6. **Play time earned**, the reward for the finished list (5): extra screen time on Steam, Google Family Link or a Windows PC (Microsoft Family Safety), granted by itself, in several places at once if you want. Rules in Admin → Famille → 📱 Écrans → **🎯 Liste finie = temps d'écran**. [Enable Steam](docs/how-to/enable-steam.md) · [Enable Family Link](docs/how-to/enable-familylink.md) · [Enable Family Safety](docs/how-to/enable-familysafety.md).
7. **🎮 My play time**: how much play time is left today, per device or game. Same modules as 6.
8. **Bonus from a parent**: "Well done!" plus coins, given in Admin → Famille → 🪙 Pièces → **Donner ou retirer des pièces**, as a surprise. The child taps it to collect.
9. **🦸 Superhero**: a parent starts *Super stop* or *Super listen*, a countdown that costs coins if the child doesn't follow it in time. Parents can also start one, and see past ones, in Admin → Famille → 🦸 Super-héros → **🦸 Super stop & Super j'écoute** ([ADR-0047](docs/adr/0047-super-stop-and-super-listen.md)).
10. **School: grades, timetable and homework**, from one school module: [Pronote](docs/how-to/enable-homework.md) (France) or [Schulmanager](docs/how-to/enable-schulmanager.md) (Germany). A good grade earns a coin when the child taps it; the range is set in Admin → École → **🌟 Notes**. The timetable shows today's and the next school day's lessons, and the homework strip lists what to do, to tick when done.

</td>
</tr>
</table>

Kids-TaDa is **open source** ([AGPL-3.0](LICENSE)): use it, fork it, and if you build something other households would
like, send it back. See [CONTRIBUTING.md](CONTRIBUTING.md). To talk with other families, or ask something: [Discussions](https://github.com/rbrackma/kids-tada/discussions).

## System requirements

| | Without the optional modules | With every module |
|---|---|---|
| **Server** | A NAS or small computer that is always on, with Docker and a 64-bit Intel or AMD processor (the images are `linux/amd64` only) | the same |
| **Memory Kids-TaDa uses** | about 0.2 GB | about 0.6 GB, more while a scan is being read |
| **Memory in the server** | 4 GB recommended | 4 GB recommended |
| **Free disk space** | 2 GB | 5 GB, plus your own scans and OneDrive folders |
| **First download** | about 140 MB | about 0.8 GB |
| **Screen** | 10–14 inches, vertical: Android with Chrome 84+, iPad with iOS 14.5+, or any recent browser | the same |
| **Network** | Home Wi-Fi; the server needs internet | the same |

- **Measured:** the memory ([What it costs to run](#what-it-costs-to-run)), on a Synology NAS with 4 GB, the only server in daily use. Less than 4 GB
  hasn't been tried.
- **Estimated, with some margin:** the disk space. Measured so far is the main module of one household: 349 MB for the program, 3 MB for the database and
  580 MB of other files, mostly GIFs and offline copies. [Building from source](#running-it) needs a few GB more.
- **On your own server:** Admin → Système → **📏 Prérequis** shows this list next to what your NAS has; **📈 Mémoire** and **💾 Données** show
  what each part uses over time.

More about screens and servers: [hardware/README.md](hardware/README.md).

## Architecture

```mermaid
flowchart TD
    subgraph cloud["☁️ Cloud"]
        gtasks["📱 Google API - Google Task API<br/>Tasks lists for one or more kids"]
        onedrive["OneDrive<br/>each child's personal account"]
        giphy["Giphy<br/>celebration GIFs"]
        familylink["🎮 Google API - Family Link API"]
        steam["🎮 Steam Web API - Steam Families"]
        familysafety["💻 Microsoft Family Safety"]
    end

    subgraph server["🖥️ FastAPI backend · :8000"]
        api["REST API"]
        db[("SQLite<br/>tasks · coins · bonuses")]
        api <--> db
    end

    subgraph clients["Frontends"]
        screen["📺 Kids Task Dashboard<br/>children kiosk display"]
        admin["📱 Admin<br/>home network, optional code"]
    end

    subgraph modules["🧩 Optional modules — each its own container, off by default"]
        pronote["homework, timetable, grades in<br/>Pronote - French School manager"]
        schulmanager["homework, timetable, grades in<br/>Schulmanager - German School manager"]
        scan["Scan<br/>ScanSnap button to searchable PDF"]
        classify["Classify<br/>proposes child + folder,<br/>files on a child's accept"]
        engine["OneDrive sync<br/>one engine per child"]
        storage["Storage<br/>what changed in a folder,<br/>read-only"]
        familylink_module["FamilyLink<br/>automatic screen-time grants<br/>(off by default)"]
        steam_module["Steam<br/>automatic playtime grants<br/>(off by default)"]
        familysafety_module["Family Safety<br/>automatic Windows time grants<br/>(off by default)"]
    end

    nas[("🗄️ NAS scans share<br/>one folder per child,<br/>a sub-folder per course")]

    gtasks <-->|"live read + write<br/>on every request"| api
    api -->|"daily download,<br/>per child's keywords"| giphy
    screen -->|"GET tasks/coins/rewards every 60s;<br/>POST on tap: tick a task, claim a reward"| api
    admin -->|"GET the same data every 60s;<br/>POST: adjust coins, undo a tick, grant a reward"| api
    api -.->|"provider contract"| pronote
    api -.->|"same contract,<br/>if chosen in Admin"| schulmanager
    api -.->|"documents strip,<br/>Admin's settings"| classify
    api -.->|"POST /grant on claim,<br/>if its profile is on"| familylink_module
    api -.->|"Admin's settings"| storage
    scan -->|"PDFs"| nas
    classify -->|"files on accept"| nas
    admin -.->|"parent grants screen time<br/>(manual fallback)"| familylink
    familylink_module -.->|"writes to"| familylink
    api -.->|"POST /grant on claim,<br/>if its profile is on"| steam_module
    steam_module -.->|"writes to"| steam
    api -.->|"POST /grant on claim,<br/>if its profile is on"| familysafety_module
    familysafety_module -.->|"writes to"| familysafety
    nas <-->|"two-way sync"| engine
    engine <-->|"OAuth"| onedrive
    storage -.->|"reads, read-only"| nas
```

Each child's task lists come from one source at a time, picked per child in Admin → Famille → 📋 Listes: Kids-TaDa's own database
(no Google needed), or Google Tasks, read live on every request (and written back on completion),
with a local copy kept so a child can switch at any time
([ADR-0063](docs/adr/0063-lists-managed-in-kids-tada-google-tasks-optional.md)). The one background job
that does exist is unrelated: an APScheduler cron in the backend downloads new celebration
GIFs from Giphy once a day, per child, with the key and the keywords set in Admin
([ADR-0068](docs/adr/0068-giphy-connected-from-admin.md)) — a parent
reviews each new GIF (keep/discard) from the Admin app before it's ever shown on the kiosk.
See [Technical Architecture](#interactive-documentation-pages) below for the full,
clickable breakdown of every component.

The **optional modules** (see [Modules](#modules)) each run in their own container and are off
by default. **Pronote** feeds school homework, timetable and grades to the kiosk. **Scan**
turns a ScanSnap button press into a searchable PDF on the NAS. **Classify** proposes which
child and which folder it belongs to and files it when a child accepts on the kiosk. **OneDrive
sync** keeps each child's school folder in step with their OneDrive, in both directions, and
**Storage** shows parents what changed. The last three meet in one NAS folder — `<child>/<course>/`
— rather than calling each other, and none of them touches chores or homework. (The kiosk's backend
pays a coin when a child files a scan under a school course; the modules themselves know nothing about
coins or colours.) A delete on the
child's computer reaches the NAS too, so that folder is **not a backup**: recovery is OneDrive's
own recycle bin. See the [Scanning, Sorting & OneDrive Sync](#interactive-documentation-pages)
diagram for how a document travels from the button to the child's OneDrive. **FamilyLink** grants
and restores a screen-time reward in Google Family Link automatically, as soon as a child claims
it on the kiosk — off by default (its Compose profile is not on), and whenever a grant attempt
fails for any reason it falls back to a parent acting by hand in the Family Link app, same as
before this module existed (see [Modules](#modules)).

**Seeing what is running.** Admin (the "Admin Dashboard") is made for a phone first and has five
main tabs: **Aujourd'hui** (what waits for a parent, each child's day, shortcuts), **Famille** (tasks,
superheroes, screen time, bonuses and rewards, lists,
**📊 Stats**: what the incentives did over time, per child or family, with a CSV export and a printable
"How was your year?" for each child, which the kiosk can show around New Year,
[ADR-0064](docs/adr/0064-family-stats-over-time.md), coins and GIFs),
**École** (homework and grades), **Documents** (scans and OneDrive files) and **Système**. École and Documents are
greyed out until their modules are switched on, with the steps to do it at the top of the tab. Système → Modules shows one card per
container — running, not answering, switched off, or "cannot be checked" (Watchtower and the sync
engines have no network interface; the scanner says whether the ScanSnap is on and how its last
scan went) — with the commands to stop or start each; it also holds the language, settings,
offline pack and debug. On a phone the main tabs are a bar at the bottom of the screen, on a computer a
column on the left. Every history can be deleted, one entry or all of it. See
[ADR-0067](docs/adr/0067-admin-phone-first.md) and
[ADR-0043](docs/adr/0043-admin-modules-panel-and-tabs.md) and
[ADR-0065](docs/adr/0065-admin-dashboard-themed-tabs.md).

## Modules

Most of kids-tada is one backend plus two frontends. Some capabilities instead run as a
**module**: a separate container the backend talks to over a small, deliberately
country-agnostic HTTP contract. The backend never learns what is behind it, so swapping
the implementation changes nothing else. Which ones are always there, and how to add or remove the others on the NAS:
[Add or remove a module](docs/how-to/add-modules.md).

| Module | Status | What it adds | Implementation |
|---|---|---|---|
| **Homework** | Optional, off by default | School homework on the kiosk — a strip in the timeline (tap to read an item large, then **Terminé** to tick it), a detail panel, coins on completion, and a bonus for working ahead | [`modules/pronote`](modules/pronote/) — Pronote via the Atrium Sud ENT and EduConnect (France) |
| **Timetable** | Optional, off by default (same module) | Today's and the next school day's class periods, side by side above the homework strip, colour-coded by subject so a child can see which books to pack at a glance | Same [`modules/pronote`](modules/pronote/) — a second, read-only endpoint on the same login |
| **Grades** | Optional, off by default (same module) | New grades from "Mes notes" that fall inside an admin-configured range (a grading scale, worst to best, plus a coin-earning range on it, default 16–20 on 0–20) surface at the very top of the kiosk — tap to acknowledge for a coin, and the strip disappears once nothing new/good remains | Same [`modules/pronote`](modules/pronote/) — a third, read-only endpoint on the same login; filtering, coins and settings live on the backend |
| **Homework, timetable & grades (Germany)** | Optional, off by default (`COMPOSE_PROFILES=schulmanager`, then chosen in Admin) | The same three strips, for a school that uses **Schulmanager Online** instead of Pronote. Ticks stay in kids-tada (Schulmanager has no "done" box); German grades show on the 15-point scale. **Built on sample data only, not yet checked against a real account** | [`modules/schulmanager`](modules/schulmanager/) — Schulmanager's unofficial JSON API, as documented by two Home Assistant integrations ([ADR-0055](docs/adr/0055-schulmanager-online-school-module.md), [how to enable](docs/how-to/enable-schulmanager.md)) |
| **Scanning** | Optional, off by default (`COMPOSE_PROFILES=scan`) | Press a ScanSnap iX500's button and a searchable PDF appears in a NAS folder. Unlike the rows above it has **no link to the kiosk** and does not use the provider contract — it shares only the NAS and the deployment | [`modules/scan`](modules/scan/) — SANE (`scanimage`) driving the scanner over USB, `img2pdf` + `ocrmypdf` |
| **Sorting scans** | Optional, off by default (`COMPOSE_PROFILES=scan,classify`) | Proposes which child and subject each scan belongs to, from its text and with no language model, and files it into `<child>/<subject>/` when a child accepts. **The kiosk shows each child their own documents with a one-tap accept or a correction**; parents tune the rules and review recent scans in Admin (**🗂️ Classement des scans**). A bad scan can be deleted — from the kiosk (two taps, own waiting scans only) or from Admin — into a restorable trash that is only erased after 30 days | [`modules/classify`](modules/classify/) — keyword rules over the OCR text; children's names come from the backend |
| **OneDrive sync** | Optional, off by default (`COMPOSE_PROFILES=storage`) | Each child's school folder on the NAS is kept in step with their OneDrive **in both directions** — a file the child saves on their PC appears on the NAS, one filed from the kiosk (a scan a child accepts) reaches OneDrive. **Admin shows which files were added, changed or removed** (**☁️ Fichiers récents**). Like scanning it has **no link to the kiosk** | [`modules/storage`](modules/storage/) — a read-only folder observer, plus the off-the-shelf [`abraunegg/onedrive`](https://github.com/abraunegg/onedrive) client per child ([`compose.storage.yml`](compose.storage.yml)) |
| **Screen-time rewards (Family Link)** | Optional, off by default (`COMPOSE_PROFILES=familylink`) | A parent rewards a child finishing a whole Google Tasks list with screen time (a device, or one app): Admin → Famille → 📱 Écrans → **🎯 Liste finie = temps d'écran** sets the rule (provider, child, list, minutes, device, optional app); a 📱 card appears on the kiosk when the list is finished, the child taps to claim it. With this module enabled, claiming grants it for real in Family Link immediately; **any failure (not configured, module down, Google rejects it) falls back to Admin's `À accorder` list** for a parent to grant by hand, exactly as step 1 always worked | [`modules/familylink`](modules/familylink/) — talks to Google's unofficial, reverse-engineered Family Link API; the Google cookie lives only on its own volume, never in `.env` or the backend |
| **Screen-time rewards (Steam)** | Optional, off by default (`COMPOSE_PROFILES=steam`) | The same rules, with the provider **Steam**: claiming adds the rule's minutes to the child's **whole Steam account for today** (Steam Families limits playtime per account, never per game — the rule's game is a label). Steam drops it at midnight by itself. Same fallback to `À accorder` on any failure. Admin → 📱 Écrans → **🎮 Steam** also manages the child's Steam playtime limits (allowed hours and time limit per day, today's extra time) without opening Steam | [`modules/steam`](modules/steam/) — Steam's undocumented `IParentalService` (approach proven by [ha-steam-parental](https://github.com/nathanloehlein/ha-steam-parental)); the parent signs in by scanning a QR code with the Steam mobile app, and that sign-in lives only on the module's own volume |
| **Screen-time rewards (Family Safety)** | Optional, off by default (`COMPOSE_PROFILES=familysafety`). Adding time works on a real family; whether a **locked** PC then opens is still to be checked | The same rules, for a **Windows PC**: claiming raises today's Windows limit, and the module puts it back after midnight. Meant to be **linked with a Steam rule**, so one finished list opens both with one tap. A PC locked by a parent, or a day without allowed hours, waits for a decision in Admin. Same fallback to `À accorder` on any failure. Admin → 📱 Écrans → **💻 Family Safety** manages the Windows limits per day | [`modules/familysafety`](modules/familysafety/) — the undocumented API of Microsoft's Family Safety app (approach from [pyfamilysafety](https://github.com/pantherale0/pyfamilysafety)); the parent signs in on Microsoft's own page, and that sign-in lives only on the module's own volume |
| **Screen stats** | On as soon as Family Link, Steam or Family Safety is connected; nothing to set. Tried with invented figures only so far | Admin → Famille → 📱 Écrans → 📊 Écran stats: for each child, the time per app and game, by day, week or month, and at what time of the day. The services are read every 15 minutes, so the hours are approximate, and a game seen by both Steam and Family Safety counts once. The kiosk doesn't show it. [ADR-0088](docs/adr/0088-screen-stats.md) | [`usage.py`](backend/app/services/usage.py) in the backend, which asks each of the three modules |
| **A screen per child** | Always there; nothing to set | Each child's own address, `/emma`, shows them alone, for their own tablet; Admin → Système → 👧 Enfants gives it with a QR code. It only gets that child's data. Not a lock: another address shows another child. [ADR-0079](docs/adr/0079-one-screen-per-child.md) | [`ownScreen.ts`](frontend/apps/screen/src/ownScreen.ts) in the kiosk |

- **Turn it on:** [Enable homework](docs/how-to/enable-homework.md) (the timetable and grades strips need no extra module config — grade filtering is set from Admin)
- **How it fits together:** [Homework, Timetable & Grades Modules diagram](#interactive-documentation-pages) — the contract, the Pronote implementation, and the upstream systems, node by node
- **Why it is a module at all:** [ADR-0022](docs/adr/0022-pluggable-homework-provider-module.md)
- **What the kiosk does with it:** [ADR-0023](docs/adr/0023-homework-on-the-kiosk.md) (homework) · [ADR-0026](docs/adr/0026-timetable-on-the-kiosk.md) (timetable) · [ADR-0028](docs/adr/0028-grades-on-the-kiosk.md) (grades)
- **Scanning:** [Enable scanning](docs/how-to/enable-scanning.md) to set it up, [ADR-0030](docs/adr/0030-scan-to-nas-module.md) for why it works the way it does

- **Turn it on:** [Enable OneDrive sync](docs/how-to/enable-storage.md) · **Why it is built this way:** [ADR-0038](docs/adr/0038-external-storage-module.md)

- **Turn it on:** [Enable the Family Link module](docs/how-to/enable-familylink.md) · **Why it is built this way, and what's still open:** [ADR-0046](docs/adr/0046-screen-time-rewards-and-family-link.md)
- **Steam:** [Set up a Steam Family](docs/how-to/set-up-steam-family.md) (parent + supervised child accounts) · [How the Steam connection works](docs/how-to/steam-connection-explained.md) (for parents, with screenshots) · [Enable the Steam module](docs/how-to/enable-steam.md) · [ADR-0048](docs/adr/0048-steam-playtime-rewards.md) · [Spike runbook](docs/spikes/steam-playtime-spike.md)
- **Microsoft Family Safety:** [Enable the Family Safety module](docs/how-to/enable-familysafety.md) · [ADR-0066](docs/adr/0066-microsoft-family-safety-and-combined-rewards.md) · [Spike runbook](docs/spikes/familysafety-spike.md) · [Connection diagram](doc-as-code-architecture/) (*Family Safety Connection*)

Supporting a different country's school system means writing a sibling container that
serves the same four required endpoints (`GET /provider`, `GET /homework`,
`POST /homework/{id}/completion`, `POST /sync`), plus two further **optional** ones: `GET
/timetable` if it should also drive the timetable strip, and `GET /grades` if it should
also drive grade compensation, and adding it to `SCHOOLS` in `backend/app/services/household.py`. No backend or
frontend change. Running a module is never required: connect no child to a school
and the kiosk looks exactly as it did before.

## Security: your passwords

Everything stays on your own NAS. You enter passwords in Admin, once: each is tried with the service, kept
encrypted, and never shown again. None of them belongs in `.env`.

| What | Where it is on the NAS | Protected how |
|---|---|---|
| Giphy key | The backend's database | **Encrypted**; the key is `secrets/database.key` |
| School logins (Pronote, Schulmanager) | The school module's own database | **Encrypted**; the key is `secrets/pronote/` or `secrets/schulmanager/database.key` |
| Google Tasks token | `secrets/` | **Encrypted**; the key is on the backend's volume |
| Family Link, Steam and Family Safety sign-ins | A file on each module's own volume | **Encrypted**; the key is `signin.key` in `secrets/<module>/` |
| OneDrive sign-in | A file on its own volume | Plain text: the sync program can't open an encrypted one ([why](docs/adr/0076-sign-ins-in-files-are-encrypted.md)) |

- **Stolen database file, or a backup of it:** the encrypted passwords can't be read without the key file, which is in
  another folder. Back the two up separately.
- **Stolen NAS, or its administrator account:** everything can be read, because Kids-TaDa starts without anyone typing a
  password. An encrypted NAS volume protects stolen disks.
- **On your Wi-Fi, plain `http`:** a password can be seen by somebody recording the traffic, only while you type it in
  Admin. Accept that risk, or [use a tunnel](docs/how-to/encrypt-home-traffic.md)
  ([why no HTTPS](docs/adr/0075-no-https-at-home-a-tunnel-instead.md)).
- **Home network only:** Admin can ask for [a 6-digit code](docs/security.md#a-code-on-admin), once per device. Even so, never open
  its ports to the internet.

**[Security, in full](docs/security.md)**: what happens behind the scenes, what isn't protected, and what you can do.
The short answers are in the app, in four languages: « Aide » → Questions on the kiosk, Système → Questions in Admin.
In pictures: [what happens to a password](doc-as-code-specifications/) (Flow 11) and
[where each one is](doc-as-code-architecture/) (*Passwords and Keys*). Table by table: [the database](doc-as-code-database/).

## Docs

| Doc | What it covers |
|---|---|
| [Manage the tasks from your phone](docs/how-to/manage-tasks-from-your-phone.md) | For households that chose Google Tasks (optional): the app as the kiosk's remote, list names, daily repeats, following ticks from anywhere |
| [Encrypt what crosses your Wi-Fi](docs/how-to/encrypt-home-traffic.md) | Optional: a tunnel between your phone and the NAS, so nobody on the Wi-Fi can see a password while you type it |
| [Get started](docs/how-to/get-started.md) | **Start here**: containers, first child, Google Tasks (optional), first list, first tick, where help lives, with a check and a fix at every step |
| [Security](docs/security.md) | Where every password is on the NAS, how it is protected, what happens behind the scenes, what isn't covered |
| [Reward a finished list](docs/how-to/reward-a-finished-list.md) | A list worth 15 min of Steam or Family Link time, start to finish: Admin on the left, the kiosk on the right, frame by frame |
| [Run and publish the demo](docs/how-to/publish-the-demo.md) | The product page, the kiosk and Admin with a made-up family and no backend, locally or on GitHub Pages |
| [Contributing](CONTRIBUTING.md) | Fork, run the checks, open an issue or a pull request, send good ideas back |
| [Architecture decisions](docs/adr/README.md) | All 46 ADRs — the *why* behind every non-obvious design choice |
| [Functional spec](docs/spec/functional-spec.md) | Static snapshot — the living version is the [interactive Functional Flows page](#interactive-documentation-pages) |
| [Modules](#modules) | Optional capabilities that run as their own container — currently homework, timetable and grades |
| [Enable homework](docs/how-to/enable-homework.md) | Turn the homework module on: one extra container, each child's login in Admin, and what the kiosk then shows (timetable and grades included) |
| [Classify scans](docs/how-to/classify-scans.md) | Run the rule-based document classifier over your scanned PDFs and tune it: which child, which subject, and exactly why (not yet part of the running stack) |
| [Enable OneDrive sync](docs/how-to/enable-storage.md) | Keep each child's school folder on the NAS and in their OneDrive in step, both ways, and see what changed in Admin: sign-in, the safe first sync, permissions, what to verify |
| [Enable the Family Link module](docs/how-to/enable-familylink.md) | Screen time granted by itself on Android and Chromebook: the Google session, each child's devices, renewing it |
| [Enable the Steam module](docs/how-to/enable-steam.md) | Playtime granted by itself on Steam: the QR sign-in, each child's account |
| [Enable the Family Safety module](docs/how-to/enable-familysafety.md) | Time granted by itself on a Windows PC: signing in to Microsoft, each child's account, what to do when it stops |
| [Enable scanning](docs/how-to/enable-scanning.md) | Press a ScanSnap iX500's button, get a searchable PDF in a NAS folder: USB check, share folder, `.env`, first-scan checklist |
| [Test locally](docs/how-to/test-locally.md) | Run backend + frontend without containers, including Google OAuth setup |
| [Add an extra child](docs/how-to/add-an-extra-child.md) | Add, change or remove a child in Admin, then link their lists, school and accounts: no file to edit |
| [Set up CI on GitHub](docs/how-to/setup-ci-on-github.md) | One-time repo config for the image-publishing workflow, plus the image download table |
| [Deploy on Synology NAS](docs/how-to/deploy-on-synology-nas.md) | Full walkthrough: SSH/Docker access, credentials, Watchtower, backups, troubleshooting |
| [Migrate/rename a NAS deployment](docs/how-to/migrate-nas-deployment.md) | Move to a new directory/project name **without losing the database** — the volume-rename gotcha and its fix |
| [Set up a Chromebook kiosk](docs/how-to/setup-chromebook.md) | Thin-client kiosk display, no Linux needed |
| [Set up an Android tablet kiosk](docs/how-to/setup-android-tablet.md) | Fully Kiosk Browser setup, plus turning the screen off without the power button: 🌙 Dodo button, schedule, motion wake, a USB button on the dock |
| [Offline kiosk export](docs/how-to/offline-kiosk-export.md) | Generate a single self-contained page for a holiday with no internet — no NAS, no Docker, no credentials |
| [Early design notes](docs/mindmap/) | Raw brainstorming that shaped ADR-0001–0004 — **historical**, describes a Google Calendar-based design later superseded by Google Tasks (ADR-0012); kept for context, not as current architecture |

## API documentation and task payloads

With Google Tasks as the source, the backend is a thin layer over it. It reads the live Google Tasks
API for the task list, then transforms that raw data into a child-facing response for the kiosk and
admin UI. With Kids-TaDa lists, the same response is built from the database.

### Swagger / OpenAPI

When the backend is running locally:

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- OpenAPI JSON: http://localhost:8000/openapi.json

For the raw Google Tasks payload next to the enriched one the backend actually returns to
the kiosk, see [Explore the API: task payloads](docs/how-to/explore-the-api.md).

### Interactive documentation pages

Two self-contained HTML pages describe the project visually with clickable Mermaid diagrams.
They must be served over HTTP (not opened as `file://`) so the browser can fetch the `.mmd` files.

```bash
# From the repo root — defaults to port 9998, or pass any free port
python3 scripts/serve-docs.py
```

> Don't use plain `python3 -m http.server` from the repo root for this — it serves
> every file in the working directory, including `.env` and the gitignored Google
> credential/token JSON files, with a raw directory listing at `/`.
> `scripts/serve-docs.py` only ever serves `doc-as-code-architecture/`, `doc-as-code-specifications/`, `doc-as-code-database/` and `docs/`
> (the last one so the ADR/how-to links inside the tables resolve).

Then open in a browser:

| Page | URL | What it shows |
|------|-----|---------------|
| **Technical Architecture** | <http://localhost:9998/doc-as-code-architecture/> | Technical building blocks: backend, frontend, DB, infra, tests, and the optional modules |
| **Homework, Timetable & Grades Modules** | <http://localhost:9998/doc-as-code-architecture/#homework-modules> | The homework + timetable + grades module contract and its Pronote implementation — see [Modules](#modules) |
| **Scanning, Sorting & OneDrive Sync Modules** | <http://localhost:9998/doc-as-code-architecture/#documents-modules> | How a scan travels from the ScanSnap's button to the child's OneDrive: the scan, classify and storage modules, the sync engine, and the NAS folder they meet in — see [Modules](#modules) |
| **Steam Connection** | <http://localhost:9998/doc-as-code-architecture/#steam-connection> | The QR sign-in, and what a claimed Steam reward does |
| **Family Safety Connection** | <http://localhost:9998/doc-as-code-architecture/#familysafety-connection> | The Microsoft sign-in, what a claimed Windows reward does, and how the limit is put back after midnight |
| **Passwords and Keys** | <http://localhost:9998/doc-as-code-architecture/#passwords-and-keys> | Where each password is kept, how those in the database are encrypted, and what a stolen file gives away |
| **NAS Deployment** | <http://localhost:9998/doc-as-code-architecture/#nas-deployment> | How the system is actually deployed on a Synology NAS today, including the scanner, classify, storage and OneDrive sync containers |
| **Database** | <http://localhost:9998/doc-as-code-database/> | Every table of every database: what it is for, how tables are linked (click one to see its columns), what is encrypted, and what a stolen file shows |
| **Functional Flows** | <http://localhost:9998/doc-as-code-specifications/> | The 11 flows (tasks through to what happens to a password) + race conditions + strict mode detail |

Click any node in a diagram to jump to its description in the table below the diagram.  
To change a diagram, edit the `.mmd` file in the corresponding `assets/` folder — never the HTML shell.

## Repository Structure

```
kids-tada/
├── doc-as-code-architecture/                         # Interactive architecture + deployment diagrams (serve with scripts/serve-docs.py)
│   ├── index.html                       # Diagram shell — do not edit the MMD here
│   └── assets/
│       ├── mermaid-tech-architecture-diagram.mmd
│       ├── mermaid-tech-architecture-table.md
│       ├── mermaid-homework-modules-diagram.mmd
│       ├── mermaid-homework-modules-table.md
│       ├── mermaid-documents-modules-diagram.mmd
│       ├── mermaid-documents-modules-table.md
│       ├── mermaid-nas-deployment-diagram.mmd
│       └── mermaid-nas-deployment-table.md
├── doc-as-code-database/                             # Every table, written by scripts/database_docs.py from the models
├── doc-as-code-specifications/                        # Interactive functional spec (11 flows, race conditions)
│   ├── index.html
│   └── assets/
│       ├── mermaid-functional-flows-diagram.mmd
│       └── mermaid-functional-flows-table.md
├── backend/
│   ├── app/
│   │   ├── main.py                      # FastAPI app + CORS + health
│   │   ├── utils.py                     # Pure helpers with doctests
│   │   └── services/                    # gtasks_sync, tasks, coins, rewards (stubs)
│   ├── tests/
│   ├── Dockerfile                       # python:3.15-slim, single-stage
│   └── pyproject.toml
├── modules/                             # Optional capabilities, each its own container (see "Modules")
│   ├── pronote/                         # Homework + timetable + grades provider — Pronote via Atrium Sud + EduConnect
│   │   ├── app/
│   │   │   ├── api/                     # Provider contract (homework.py, timetable.py, grades.py) + module admin (admin.py)
│   │   │   └── services/                # pronote_client.py (ENT login), sync.py (reconciliation)
│   │   ├── tests/
│   │   ├── Dockerfile                   # python:3.15-slim, own image and kids-tada-school-pronote-data volume
│   │   └── pyproject.toml
│   ├── schulmanager/                    # The same provider contract for Schulmanager Online (Germany) — off by default (ADR-0055)
│   │   ├── app/services/                # schulmanager_client.py (login, /api/calls batch), sync.py (homework, lessons, grades → points)
│   │   └── tests/                       # samples.py: sample answers until a real account is available
│   ├── scan/                            # ScanSnap iX500 button → searchable PDF on the NAS (no link to the kiosk)
│   │   ├── app/                         # scanner.py (SANE via scanimage), pdf.py (blank skip, img2pdf, OCR), watcher.py (poll loop)
│   │   ├── tests/
│   │   ├── Dockerfile                   # debian:13-slim + sane-utils + ocrmypdf, own image
│   │   └── pyproject.toml
│   ├── classify/                        # Which child, which subject: keyword rules over the scans' OCR text, proposals kept, filed on a child's accept
│       ├── app/                         # classifier.py, rules.py, taxonomy.py (the rules); service.py, api.py, main.py (the container); cli.py (tuning)
│       ├── tests/
│       └── pyproject.toml
│   ├── storage/                         # Read-only observer of each child's synced folder: what was added, changed or removed (feeds Admin's Fichiers récents)
│   │   ├── app/                         # walker.py (read a tree without touching it), service.py (settle, baseline, removals), api.py, main.py
│   │   ├── tests/
│   │   └── pyproject.toml
│   ├── familylink/                      # Automatic screen-time grants in Google Family Link — off by default (ADR-0046 step 3)
│   │   ├── app/                         # familylink_client.py (the Google API), grants.py (grant/restore), api/ (the grant contract + admin cookie paste)
│   │   ├── tests/
│   │   └── pyproject.toml
│   ├── familysafety/                    # Automatic Windows time grants in Microsoft Family Safety — off by default (ADR-0066)
│   │   ├── app/                         # familysafety_client.py (the Family Safety app's API, sign-in), grants.py (grant + read-back + restore after midnight), api/ (grant contract, sign-in page, weekly limits)
│   │   ├── tests/
│   │   └── pyproject.toml
│   └── steam/                           # Automatic playtime grants in Steam Families — off by default (ADR-0048)
│       ├── app/                         # steam_client.py (Steam Web API, QR sign-in), protobuf_lite.py, grants.py (grant + read-back + weekly restore), api/ (grant contract, QR sign-in page)
│       ├── tests/
│       └── pyproject.toml
├── compose.yml                          # The always-on stack, plus the optional modules behind compose profiles
├── compose.storage.yml                  # One OneDrive sync engine per child (pinned image) — loaded only via COMPOSE_FILE
├── frontend/
│   ├── apps/
│   │   ├── screen/                      # Child kiosk UI — localhost:12345
│   │   │   ├── Dockerfile               # node:26-alpine build → nginx:1.31-alpine
│   │   │   └── nginx.conf
│   │   └── admin/                       # Parent admin panel — localhost:9999 (also serves the docs pages)
│   │       ├── Dockerfile               # build context is the REPO ROOT — bundles doc-as-code-architecture/, doc-as-code-specifications/, docs/
│   │       └── nginx.conf
│   └── packages/
│       ├── demo-tour/                   # The demos' walkthroughs; not in the real apps
│       ├── types/                       # Shared TypeScript interfaces
│       └── ui/                          # Shared React components
├── docs/
│   ├── adr/                             # Architecture Decision Records (0001–0028)
│   ├── how-to/
│   │   ├── test-locally.md              # Run backend + frontend without containers
│   │   ├── add-an-extra-child.md        # One .env block, then the child's lists
│   │   ├── enable-homework.md           # Turn the homework module on (one container + logins in Admin)
│   │   ├── setup-ci-on-github.md        # One-time GitHub repo config for the CI workflow
│   │   ├── deploy-on-synology-nas.md    # NAS deployment — pulls pre-built images from GHCR by default
│   │   ├── migrate-nas-deployment.md    # Rename/move a deployment without losing the DB
│   │   └── setup-chromebook.md          # Chromebook kiosk setup (Option A: thin client, no Linux)
│   ├── mindmap/                         # Historical — early Calendar-based brainstorming, superseded by ADR-0012
│   └── spec/
│       └── functional-spec.md           # Static spec — living version is doc-as-code-specifications/
├── .github/
│   ├── pull_request_template.md         # What a new pull request asks, with the box that accepts the CLA
│   └── workflows/
│       ├── wf-1-tests.yml               # Every automated check (scripts/check.py)
│       ├── wf-2-build-and-publish.yml   # Builds every image, pushes to ghcr.io and cuts a release on push to main
│       ├── wf-3-pages.yml               # The site and its demos on GitHub Pages
│       └── wf-4-cla.yml                 # The Contributor Licence Agreement
├── compose.yml                          # backend + pronote + screen + admin + watchtower — pulls from GHCR by default, --build for local source
├── .dockerignore                        # Repo-root build context (used by the admin service)
├── .env.example                         # All config vars documented inline
└── README.md
```

## Development

```bash
# Backend
cd backend
pip install -e ".[dev]"
uvicorn app.main:app --reload

# Frontend
cd frontend
pnpm install
pnpm --filter screen dev   # kiosk UI — one column per child
pnpm --filter admin dev    # parent admin
```

## How this GitHub repository is configured

What is set on GitHub itself, outside the code: the repository settings, Actions variables and
secrets, packages and Pages. Read from GitHub's API on **2026-12-24**, the day this
repository was created with a cleaned history ([ADR-0059](docs/adr/0059-open-sourcing-kids-tada.md)). Its predecessor, with the first 210 pull
requests, is the private `kids-tada-private`. Whoever changes one of these
(by hand, with `gh`, or through the API) updates this table in the same pull request: the
[`github-repo-settings`](.claude/skills/github-repo-settings/SKILL.md) skill tells Claude to do it.

| Setting | Current value | Where to change it | What it means |
|---|---|---|---|
| **Actions permissions** | on, all actions allowed; a workflow on an outside contributor's pull request waits for approval | [Settings → Actions → General](https://github.com/rbrackma/kids-tada/settings/actions) | Free on GitHub's standard machines, because the repository is public. |
| **wf-2-build-and-publish** | **switched off by hand** | Actions → wf-2-build-and-publish → **Enable workflow** | It can't publish yet: the packages belong to `kids-tada-private` and must give this repository **Write** first. |
| `CI_ON_GITHUB` (Actions variable) | not set | [Settings → Secrets and variables → Actions → Variables](https://github.com/rbrackma/kids-tada/settings/variables/actions) | Not set, **wf-1-tests** runs on every pull request and every push to `main`. `off` switches it off: its jobs show as *skipped*. **Actions → wf-1-tests → Run workflow** still runs everything. Details: [Test locally](docs/how-to/test-locally.md). |
| `PAGES_DEMO` (Actions variable) | `true` | same page | Publishes the site and its demos to GitHub Pages ([Publish the demo](docs/how-to/publish-the-demo.md)). |
| `PAGES_BASE` (Actions variable) | `/` | same page | The site's base path: `/` on its own domain, `/kids-tada/` when unset. In Git Bash, set it with `printf '/' \| gh variable set PAGES_BASE`: as an argument, `/` turns into a Windows folder. |
| Actions secrets | none | [Settings → Secrets and variables → Actions → Secrets](https://github.com/rbrackma/kids-tada/settings/secrets/actions) | The workflows use only the built-in `GITHUB_TOKEN`. |
| **Automatically delete head branches** | on | [Settings → General → Pull Requests](https://github.com/rbrackma/kids-tada/settings) | When a pull request merges, GitHub deletes its branch. The commits live on in `main`, so nothing is lost, and the branch list stays free of one-off `claude/*` and feature branches. |
| Merge buttons | squash, merge commit and rebase all allowed; a squash takes the PR title and the commit messages | same page | |
| Auto-merge | off | same page | A person presses the button. The exception is **Renovate**, which merges its own update pull requests once their tests have passed ([ADR-0072](docs/adr/0072-dependencies-update-themselves.md)); it doesn't use this setting. |
| Renovate (GitHub app) | **not installed yet** | [github.com/apps/renovate](https://github.com/apps/renovate) | Opens and merges update pull requests by itself, configured in [`.github/renovate.json5`](.github/renovate.json5). Install it once Actions works again: [Updates that merge themselves](docs/how-to/setup-ci-on-github.md#updates-that-merge-themselves). |
| "Always suggest updating pull request branches" | off | same page | |
| Visibility | **public** since 2026-12-24 | [Settings → General → Danger Zone](https://github.com/rbrackma/kids-tada/settings) | `kids-tada-private` stays private. |
| Rulesets on `main` | `main`: changes through a pull request (no approval needed), no force push, no deletion | [Settings → Rules](https://github.com/rbrackma/kids-tada/settings/rules) | No required checks yet: a red check doesn't block a merge, so it has to be read. |
| Security | secret scanning and push protection, Dependabot alerts, private vulnerability reporting: on | [Settings → Advanced Security](https://github.com/rbrackma/kids-tada/settings/security_analysis) | GitHub refuses a push that contains a known kind of key. |
| Default workflow permissions | read-only; workflows cannot approve pull requests | [Settings → Actions → General](https://github.com/rbrackma/kids-tada/settings/actions) | Each workflow asks for what it needs in its own `permissions:` block (the image build: `contents: write` for the version tag, `packages: write`). See [Set up CI on GitHub](docs/how-to/setup-ci-on-github.md). |
| Container images (GHCR packages) | private (an anonymous pull is refused); made by `kids-tada-private` | each package's **Package settings** | This repository needs **Write** on each of them before its first build ([ADR-0059](docs/adr/0059-open-sourcing-kids-tada.md), step C). The NAS needs `docker login ghcr.io` with a classic token to pull; [Set up CI on GitHub](docs/how-to/setup-ci-on-github.md) explains making them public instead. |
| GitHub Pages | on, source GitHub Actions, custom domain `kidstada.fr` (verified), HTTPS enforced: <https://kidstada.fr> | [Settings → Pages](https://github.com/rbrackma/kids-tada/settings/pages) | The domain is at IONOS: its `A` and `AAAA` entries lead to GitHub, its mail entries stay at IONOS. The `rbrackma.github.io/kids-tada/` address leads there too. |
| Features | Issues on, Projects on, Wiki off, Discussions on (since 2026-12-25) | [Settings → General → Features](https://github.com/rbrackma/kids-tada/settings) | [Discussions](https://github.com/rbrackma/kids-tada/discussions) is where families talk to each other; the strip at the top of kidstada.fr leads there. It has GitHub's own categories. Bugs go to Issues. |
| About box | topics `kiosk`, `family`, `chores`, `google-tasks`, `pronote`, `self-hosted`; website `https://kidstada.fr` | the ⚙️ next to **About** on the repository's front page | What people see first on GitHub. |
| Webhooks, environments | no webhook; environment `github-pages`, made by GitHub for the demo | Settings → Webhooks / Environments | |

## Deployment

### Continuous Integration

The tests run on GitHub for every pull request and every push to `main`; `python scripts/check.py` runs the same ones locally. The image build
below is switched off until this repository may write to the packages
([How this GitHub repository is configured](#how-this-github-repository-is-configured)).

[`.github/workflows/wf-2-build-and-publish.yml`](.github/workflows/wf-2-build-and-publish.yml) · [workflow runs ↗](https://github.com/rbrackma/kids-tada/actions/workflows/wf-2-build-and-publish.yml)
builds and publishes eight images to GitHub Container Registry on every push to `main`
(or manually via `workflow_dispatch`), using the built-in `GITHUB_TOKEN` — no secrets to
configure. Each image also gets a version tag — a minor-only counter starting at
`1.0.0` (see [ADR-0015](docs/adr/0015-minor-only-version-tagging.md)), no changelog
semantics, just an ordered, human-readable name alongside `:latest`/`:<sha>`. Repository
setup (Actions permissions, workflow permissions, package visibility) and the full image
download table are documented in
[docs/how-to/setup-ci-on-github.md](docs/how-to/setup-ci-on-github.md).

| Image (= container) | Registry | Tests (pytest count) | Pull latest |
|---|---|---|---|
| `kids-tada-backend` | [ghcr.io/rbrackma/kids-tada/kids-tada-backend](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-backend) | [`backend/tests`](backend/tests/) — **872** (53 files, `unit/` + `integration/`) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-backend:latest` |
| `kids-tada-kiosk-ui` | [ghcr.io/rbrackma/kids-tada/kids-tada-kiosk-ui](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-kiosk-ui) | no unit tests — `tsc` type check + `vite build` ([`frontend/apps/screen`](frontend/apps/screen/)) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-kiosk-ui:latest` |
| `kids-tada-admin-ui` | [ghcr.io/rbrackma/kids-tada/kids-tada-admin-ui](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-admin-ui) | no unit tests — `tsc` type check + `vite build` ([`frontend/apps/admin`](frontend/apps/admin/)) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-admin-ui:latest` |
| `kids-tada-school-pronote` | [ghcr.io/rbrackma/kids-tada/kids-tada-school-pronote](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-school-pronote) | [`modules/pronote/tests`](modules/pronote/tests/) — **50** (3 files) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-school-pronote:latest` — optional, see [Modules](#modules) |
| `kids-tada-school-schulmanager` | [ghcr.io/rbrackma/kids-tada/kids-tada-school-schulmanager](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-school-schulmanager) | [`modules/schulmanager/tests`](modules/schulmanager/tests/) — **51** (4 files) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-school-schulmanager:latest` — optional, see [Modules](#modules) |
| `kids-tada-scanner-scansnap` | [ghcr.io/rbrackma/kids-tada/kids-tada-scanner-scansnap](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-scanner-scansnap) | [`modules/scan/tests`](modules/scan/tests/) — **54** (5 files) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-scanner-scansnap:latest` — optional, see [Modules](#modules) |
| `kids-tada-scanner-classifier` | [ghcr.io/rbrackma/kids-tada/kids-tada-scanner-classifier](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-scanner-classifier) | [`modules/classify/tests`](modules/classify/tests/) — **355** (16 files) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-scanner-classifier:latest` — optional, see [Modules](#modules) |
| `kids-tada-storage` | [ghcr.io/rbrackma/kids-tada/kids-tada-storage](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-storage) | [`modules/storage/tests`](modules/storage/tests/) — **91** (4 files) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-storage:latest` — optional, see [Modules](#modules) |
| `kids-tada-familylink` | [ghcr.io/rbrackma/kids-tada/kids-tada-familylink](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-familylink) | [`modules/familylink/tests`](modules/familylink/tests/) — **84** (10 files) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-familylink:latest` — optional, see [Modules](#modules) |
| `kids-tada-steam` | [ghcr.io/rbrackma/kids-tada/kids-tada-steam](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-steam) | [`modules/steam/tests`](modules/steam/tests/) — **71** (7 files) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-steam:latest` — optional, see [Modules](#modules) |
| `kids-tada-familysafety` | [ghcr.io/rbrackma/kids-tada/kids-tada-familysafety](https://github.com/rbrackma/kids-tada/pkgs/container/kids-tada%2Fkids-tada-familysafety) | [`modules/familysafety/tests`](modules/familysafety/tests/) — **65** (4 files) | `docker pull ghcr.io/rbrackma/kids-tada/kids-tada-familysafety:latest` — optional, see [Modules](#modules) |

**Tests:** 1,693 Python tests in all, counted with `pytest --collect-only` on 2026-12-22; one
command runs every one of them, the same locally and in CI: `python scripts/check.py` (or
`python scripts/check.py backend modules/steam` for some). Update these counts when a pull request
adds or removes many tests.

(`compose.yml`'s other service, `kids-tada-watchtower`, and the per-child OneDrive sync engine are
third-party images, not something this repo builds or publishes. Every image above is named exactly
like the container that runs it — see [ADR-0042](docs/adr/0042-image-names-follow-container-names.md).
Each release lists all of them.) The packages are
still **private** — see the how-to above for making them public, which is what lets anyone
`docker compose pull` without a `docker login`. Until then, [build from source](#running-it).

### What it costs to run

What each container needs to download and to run, measured on a Synology NAS
(4 GB of RAM, no GPU). RAM and CPU were re-measured on **2026-12-13**, with every module switched
on, about 30 minutes after the containers had last restarted; downloads are from 2026-09-20. All
sizes are in MiB. **Port** is the one the container publishes on the NAS; — means none: only
the other containers reach it.

| Container = image | Needed when | Port | Download | RAM idle | RAM peak so far | CPU idle |
|---|---|---:|---:|---:|---:|---|
| `kids-tada-backend` | Always | 8000 | 92 | 181 † | 191 | 0.2–3 % |
| `kids-tada-kiosk-ui` | Always | 12345 | 19 | 7 | 8 | 0 % |
| `kids-tada-admin-ui` | Always | 9999 | 20 | 8 | 8 | 0 % |
| `kids-tada-watchtower` (image `containrrr/watchtower`) | Always (automatic updates) | — | 5 | 18 | 25 | ~0 % (1 % when checking) |
| `kids-tada-school-pronote` | Homework, timetable and grades | — | 70 | 73 | 83 | ~0.15 % |
| `kids-tada-school-schulmanager` | Homework, timetable and grades (Schulmanager, instead of Pronote) | — | *not measured* | — | — | — |
| `kids-tada-scanner-scansnap` | Scanning | — | 185 | 20 | 23 \* | 0–2 % |
| `kids-tada-scanner-classifier` | Sorting scans | — | 67 | 69 | 79 | ~0.15 % |
| `kids-tada-storage` | OneDrive sync (Admin's *Fichiers récents*) | — | 66 | 60 | 70 | ~0.15 % |
| `kids-tada-storage-onedrive-<id>` — **one per child** (image `driveone/onedrive`, pinned by digest) | OneDrive sync | — | 39 | 23 | 32 | ~0 % |
| `kids-tada-familylink` | Family Link screen-time rewards | — | *not measured* | 62 | 72 | ~0.15 % |
| `kids-tada-steam` | Steam playtime rewards | — | *not measured* | 63 | 73 | 0.1–0.5 % |
| `kids-tada-familysafety` | Windows time rewards (Family Safety) | — | *not measured* | — | — | — |
| **Everything, one OneDrive engine** |  |  |  | **583** |  | **≈ 2–5 % of one core** |
| **Without the optional modules** (first four rows) |  |  | **136** | **214** |  |  |

**CPU is not a concern:** the whole stack idles at a few percent of one core. The NAS's load
average (about 1.2) was disk wait from other things, not these containers.

† **The backend more than doubled since September** (77 → 181 MiB), with the same single process
and dependencies, and a 1.5 MB database. It is real program memory, not file cache. Two fixes
went out on 2026-12-13: the Google Tasks client is reused instead of rebuilt on every poll, and
the image sets `MALLOC_ARENA_MAX=2` (threaded Python on glibc otherwise holds on to memory it no
longer uses). Its row will be re-measured after a day.

\* **Not a real peak for the scanner.** It was read before any document had been scanned, so it
does not include OCR (Ghostscript and Tesseract), which is when this container uses the most
memory. Treat 23 MiB as a floor, not a ceiling, until it is measured under load.

**Peaks are short-lived figures here:** the containers had restarted half an hour before (an
update), so "peak so far" covers only that half hour. The September peaks covered longer.

How these were measured, so you can compare against your own machine:

- **Download** is the compressed size of each image (`docker save <image> | gzip | wc -c`), which
  is about what a first `docker pull` transfers. An *update* is far smaller, because layers you
  already have (the Python and Debian base layers, most of a dependency install) are not fetched
  again.
- **RAM idle** is a `docker stats --no-stream` snapshot with nothing happening.
- **RAM peak so far** is the container's cgroup high-water mark since it last started
  (`memory.max_usage_in_bytes`). It **includes file cache**, so it is an upper bound on what the
  container really needs, and it only reflects what has happened since the container started.
- Totals are computed from the unrounded figures, so they may differ by a MiB from the sum of the
  rounded rows above.
- **Disk space used** by the images once unpacked is larger than the download. The backend's is 349 MB
  (2026-12-24); the others are not listed here. Admin → Système → **💾 Données** shows them on your own NAS.

The whole stack sits at roughly 0.6 GB of RAM, which matters on a small NAS.

#### Measuring your own NAS

Run these over SSH (each needs `sudo` on stock DSM). Send the output along with the NAS model and
its RAM if you want the table above updated.

```bash
# RAM idle: one snapshot for every kids-tada container that is running
sudo docker stats --no-stream --format 'table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}' $(sudo docker ps --filter name=kids-tada -q)
```

```bash
# RAM peak so far (cgroup high-water mark, includes file cache), in MiB
for c in $(sudo docker ps --filter name=kids-tada --format '{{.Names}}'); do
  id=$(sudo docker inspect -f '{{.Id}}' "$c")
  f=$(ls /sys/fs/cgroup/memory/docker/$id/memory.max_usage_in_bytes /sys/fs/cgroup/system.slice/docker-$id.scope/memory.peak 2>/dev/null | head -1)
  printf '%-45s peak MiB: %s\n' "$c" "$([ -n "$f" ] && sudo awk '{printf "%.0f", $1/1048576}' "$f" || echo n/a)"
done
```

```bash
# Download: compressed size of the two OneDrive images, about what a first pull transfers (MiB)
for img in ghcr.io/rbrackma/kids-tada/kids-tada-storage:latest "$(sudo docker images -q driveone/onedrive | head -1)"; do
  printf '%-50s ' "$img"; sudo docker save "$img" | gzip | wc -c | awk '{printf "%.0f MiB\n", $1/1048576}'
done
```

```bash
# Disk the images occupy once unpacked, and the volumes' share of it
sudo docker system df
```

`n/a` in the peak means this NAS keeps its cgroup files somewhere else; the `docker stats` figure
is still valid.

### Running It

`compose.yml` sets both `image:` (pulled from GHCR by default) and `build:` (local
source, via `docker compose up -d --build`) for each of the app services above, plus
a `kids-tada-watchtower` service that auto-updates containers when a newer image is published. Containers and volumes are named `kids-tada-<role>` ([ADR-0035](docs/adr/0035-container-and-volume-naming.md)).

```bash
docker compose pull && docker compose up -d   # pull pre-built images (default)
# or
sudo sh scripts/build-from-source.sh          # build from local source instead
```

Build from source with the script, not a bare `--build`: it stamps the branch and commit, so
Admin shows « build de main (51ed66c) » instead of a release number, and it stops Watchtower,
which would otherwise swap the build back for GHCR's image within 5 minutes. A build made here is also marked, so
Watchtower skips it even when `docker compose up -d` starts it again
([Running `main` before it is released](docs/how-to/deploy-on-synology-nas.md#running-main-before-it-is-released)).

**Watchtower only updates containers that already exist** — the command above (a
human, once) is what creates and starts all four containers together, including
Watchtower itself; there's no way to skip straight to "just start Watchtower and let
it install the rest." After that one-time bootstrap, Watchtower alone handles routine
updates with no further manual step. On Synology DSM specifically, this also needs
`sudo` on every `docker`/`docker compose` command (no separate `docker` group by
default) and an SSH account in DSM's `administrators` group — see the how-to below.

Full NAS walkthrough (SSH/Docker access setup, OAuth setup, credentials, auto-start,
Watchtower, backups, troubleshooting):
[docs/how-to/deploy-on-synology-nas.md](docs/how-to/deploy-on-synology-nas.md).

## Hardware

What works well: a local Wi-Fi network with internet access, a Synology NAS with at least
4 GB of RAM, and a 14-inch Android tablet (about 250 €) as the screen. A Chromebook or a
Raspberry Pi with a touchscreen also works. See [hardware/README.md](hardware/README.md).

**Which screens can show the kiosk:** anything with a recent enough browser. That means iPads
from iOS 14.5, Android 7+ tablets with an up-to-date Chrome or WebView, Windows tablets and PCs,
Chromebooks and a Raspberry Pi. The screen hangs in portrait (vertical), 10–14 inches, and is on
the same network as the server.
Internet Explorer isn't supported. Details and what's reduced on old devices are in
[Software requirements](hardware/README.md#software-requirements-which-devices-can-show-the-kiosk).
