# Architecture Decision Records

| # | Title | Status | Date |
|---|-------|--------|------|
| [0001](0001-google-calendar-source-of-truth.md) | Google Calendar as source of truth | Superseded | 2026-08-31 |
| [0002](0002-server-intermediary-pattern.md) | Server intermediary pattern | Accepted | 2026-08-31 |
| [0003](0003-task-completion-state-separation.md) | Task completion state separation | Accepted | 2026-08-31 |
| [0004](0004-per-child-calendars.md) | Per-child Google Calendars | Superseded | 2026-08-31 |
| [0005](0005-coin-reward-idempotency.md) | Coin reward idempotency | Accepted | 2026-08-31 |
| [0006](0006-split-screen-column-authorization.md) | Split-screen column authorization | Accepted | 2026-08-31 |
| [0007](0007-pir-sensor-screen-wake.md) | PIR sensor for screen wake | Accepted | 2026-08-31 |
| [0008](0008-server-side-permission-enforcement.md) | Server-side permission enforcement | Accepted | 2026-08-31 |
| [0009](0009-time-of-day-task-highlighting.md) | Time-of-day task contextual highlighting | Superseded | 2026-08-31 |
| [0010](0010-strict-mode-30s-confirmation.md) | Strict mode — 30-second confirmation lock | Accepted | 2025-07-14 |
| [0011](0011-configurable-children-via-env.md) | Configurable children via environment variables | Superseded | 2026-08-31 |
| [0012](0012-google-tasks-list-prefix-mapping.md) | Google Tasks list-prefix mapping | Accepted | 2026-09-05 |
| [0013](0013-configurable-coin-pooling.md) | Configurable coin pooling (shared vs. per-child) | Accepted | 2026-09-06 |
| [0014](0014-task-undo.md) | Task undo (parent correction) | Accepted | 2026-09-06 |
| [0015](0015-minor-only-version-tagging.md) | Minor-only version tagging | Accepted | 2026-09-06 |
| [0016](0016-hourly-bonus-time.md) | Hourly bonus time instead of fixed bands | Accepted | 2026-09-06 |
| [0017](0017-admin-editable-giphy-keywords.md) | Admin-editable Giphy keywords, overriding .env at runtime | Superseded by 0068 | 2026-09-07 |
| [0018](0018-one-way-google-tasks-completion-mirror.md) | One-way Google Tasks completion mirror | Accepted | 2026-09-07 |
| [0019](0019-weekday-coded-task-list-titles.md) | Weekday-coded task list titles, no more repeated hour | Accepted | 2026-09-09 |
| [0020](0020-countdown-pressure-timers.md) | Countdown pressure timers | Accepted | 2026-09-09 |
| [0021](0021-kiosk-offline-resilience.md) | Kiosk offline resilience | Accepted | 2026-09-09 |
| [0022](0022-pluggable-homework-provider-module.md) | Pluggable homework provider module (Pronote) | Accepted | 2026-09-11 |
| [0023](0023-homework-on-the-kiosk.md) | Homework on the kiosk: display policy and work-ahead incentive | Accepted | 2026-09-11 |
| [0024](0024-homework-undo.md) | Undoing a mistaken homework tick (Admin, or un-ticked upstream) | Accepted | 2026-09-11 |
| [0025](0025-additive-schema-repair.md) | Additive schema repair from Admin (the gap create_all leaves) | Accepted | 2026-09-11 |
| [0026](0026-timetable-on-the-kiosk.md) | Timetable (emploi du temps) — today and the next school day, above homework | Accepted | 2026-09-14 |
| [0027](0027-kiosk-auto-focus-scrolling.md) | Kiosk auto-focus scrolling and a fixed homework half | Accepted | 2026-09-14 |
| [0028](0028-grades-on-the-kiosk.md) | Grades on the kiosk ("Mes notes") — admin-filtered, coin-earning, and self-clearing | Accepted | 2026-09-15 |
| [0029](0029-github-release-per-version.md) | A GitHub Release per version — changelog and images on one page | Accepted | 2026-09-15 |
| [0030](0030-scan-to-nas-module.md) | Scan to the NAS — a button-driven scanner module | Accepted | 2026-09-20 |
| [0031](0031-rule-based-document-classification.md) | Classifying scanned documents — keyword rules first, proposals not moves | Accepted | 2026-09-20 |
| [0032](0032-classify-service-and-filing.md) | The classify service — proposals kept, filing only on a child's accept | Accepted | 2026-09-20 |
| [0033](0033-documents-on-the-kiosk.md) | Documents on the kiosk — accept or correct a proposed subject | Accepted | 2026-09-20 |
| [0034](0034-admin-classification.md) | Classification in Admin — editing the rules and reviewing recent scans | Accepted | 2026-09-20 |
| [0035](0035-container-and-volume-naming.md) | Container, service and volume naming — `kids-tada-<role>` | Accepted | 2026-09-20 |
| [0036](0036-configurable-reward-unit-icon.md) | Configurable reward-unit icon (coin / star / heart) | Accepted | 2026-09-20 |
| [0037](0037-manual-child-assignment-and-forced-rule.md) | Assigning a document to a child by hand, and a forced-child rule | Accepted | 2026-09-20 |
| [0038](0038-external-storage-module.md) | External storage module — a two-way OneDrive sync, observed read-only | Accepted | 2026-09-20 |
| [0039](0039-classify-files-into-course-folders.md) | Classify files into the child's own course folders | Accepted | 2026-09-20 |
| [0040](0040-deleting-scans-a-trash.md) | Deleting a scan — a trash with a retention, not a delete | Accepted | 2026-09-21 |
| [0041](0041-scan-hints-course-colours-and-filing-coins.md) | Scans on the kiosk — hints, course colours, and a coin for filing | Accepted | 2026-09-21 |
| [0042](0042-image-names-follow-container-names.md) | Image names follow container names; the classifier is `kids-tada-scanner-classifier`; every image is released | Accepted | 2026-09-21 |
| [0043](0043-admin-modules-panel-and-tabs.md) | Admin — a status panel for every container, and one tab per module | Accepted | 2026-09-22 |
| [0044](0044-task-provider-seam.md) | A task provider seam — Google Tasks behind an interface first, a container only when it earns one | Accepted (steps 1 and 2 implemented) | 2026-09-22 |
| [0045](0045-offline-kiosk-export.md) | Offline kiosk export — a single self-contained page for a holiday with no internet | Accepted | 2026-09-22 |
| [0046](0046-screen-time-rewards-and-family-link.md) | Screen-time rewards — a rule engine first, Family Link behind a provider seam | Accepted (steps 1 and 3 implemented; spike question 3 open, 4 partly answered) | 2026-10-28 |
| [0047](0047-super-stop-and-super-listen.md) | Super stop & Super j'écoute — superhero countdowns started from the kiosk, several at once | Accepted | 2026-11-11 |
| [0048](0048-steam-playtime-rewards.md) | Steam as a second screen-time provider — account-wide playtime, QR sign-in, its own module | Accepted (verified on a real family) | 2026-12-12 |
| [0049](0049-parent-lock-and-child-reachable-surfaces.md) | Parent lock, closed module ports, and a safe "renew" QR on the kiosk — against a child reaching Admin | **Partly built** (closed module ports, the optional 6-digit code of Admin) | 2026-12-12 |
| [0050](0050-help-and-assistance-on-the-kiosk.md) | Help and assistance on the kiosk — modules, documentation, "ask an AI" from a phone | **Accepted** (built) | 2026-12-13 |
| [0051](0051-multi-language-ui.md) | Multi-language kiosk and Admin — French, English, German, and Dutch since | **Accepted** (built) | 2026-12-13 |
| [0052](0052-familylink-session-kept-alive.md) | Keeping the Family Link session alive, and renewing it from a phone | **Accepted** (part 1) | 2026-12-13 |
| [0053](0053-admin-history-lists-paged.md) | History lists in Admin — today open, the rest folded, 10 then 100 at a time | **Accepted** | 2026-12-13 |
| [0054](0054-memory-measured-before-alerts.md) | Memory — measured first (Admin), alerts on the kiosk's ⚙️ later | **Accepted** (step 1) | 2026-12-13 |
| [0055](0055-schulmanager-online-school-module.md) | Schulmanager Online as a second school module, the German sibling of Pronote | **Accepted** (sample data only) | 2026-12-13 |
| [0056](0056-first-run-onboarding.md) | First-run onboarding: a Welcome kiosk, a live setup checklist, demo mode, and columns that explain why they are empty | **Accepted** | 2026-12-19 |
| [0057](0057-old-tablets-legacy-kiosk-build.md) | The kiosk runs on old tablets: a legacy ES5 build and an on-screen start error | **Accepted** | 2026-12-20 |
| [0058](0058-public-demo-on-github-pages.md) | A public demo of the kiosk on GitHub Pages, with no backend (now a site, with Admin and walkthroughs) | **Accepted** | 2026-12-20 |
| [0059](0059-open-sourcing-kids-tada.md) | Open-sourcing Kids-TaDa: a fresh public repository with a cleaned history, public images, and kidstada.fr as the demo's home | **Accepted**, partly done (the repository is public and kidstada.fr is online; the images follow) | 2026-12-20 |
| [0060](0060-portrait-kiosk-one-line-top-bar.md) | The kiosk is a portrait screen (10–14", ~768–1024 px wide), and its top bar stays on one line | **Accepted** | 2026-12-20 |
| [0061](0061-school-holidays-on-the-kiosk.md) | School holidays on the kiosk: one small line until 3 days before school restarts, worked out from the timetable | **Accepted** | 2026-12-20 |
| [0062](0062-too-old-screen-banner.md) | Screens too old for the kiosk (no flexbox `gap`: before iOS 14.5, Chrome 84) get a red banner with a QR code to the requirements, not a fix | **Accepted** | 2026-12-20 |
| [0063](0063-lists-managed-in-kids-tada-google-tasks-optional.md) | Task lists managed in Kids-TaDa (child, days as checkboxes, time) or in Google Tasks: one source per child, picked in Admin, a local copy of Google kept always, no sync | **Accepted** | 2026-12-20 |
| [0064](0064-family-stats-over-time.md) | Family stats over time in Admin (coins earned and spent, coin rate, what is feasible, screen time earned and used, countdowns) and a yearly "how was your year"; functional only | Accepted | 2026-12-20 |
| [0065](0065-admin-dashboard-themed-tabs.md) | Admin Dashboard: four main tabs (Famille, Système, Devoirs, Documents; five before the 2026-12-21 amendment), each in its own colour, with sub-tabs; a bottom bar on a phone; long lists fold | **Accepted** | 2026-12-20 |
| [0066](0066-microsoft-family-safety-and-combined-rewards.md) | Microsoft Family Safety as a third screen-time provider (Windows PCs), and one finished list that gives time in several places with one tap (Windows + Steam); adding time works on a real family, a locked PC opening is still to be checked | Proposed | 2026-12-22 |
| [0067](0067-admin-phone-first.md) | Admin for a phone first: a Today page, five main tabs, sections as tiles, no zooming; superheroes and screen time in their own places; every history can be deleted; grade scale from worst to best; typed superhero tasks cut at 100 characters | Accepted | 2026-12-22 |
| [0068](0068-giphy-connected-from-admin.md) | Giphy connected from Admin: the key is pasted, tried and never shown again; `cute cats` until a parent chooses; nothing in `.env` | **Accepted** | 2026-12-23 |
| [0069](0069-passwords-in-the-database-are-encrypted.md) | Passwords in the database are encrypted; the key is a file in `secrets/`, made by itself, never beside the database | **Accepted** | 2026-12-23 |
| [0070](0070-hand-a-screen-time-system-back-to-its-own-app.md) | Family Link, Steam or Family Safety handed back to its own app: Kids-TaDa then writes nothing there, rules are kept | **Accepted** | 2026-12-23 |
| [0071](0071-school-logins-entered-in-admin.md) | School logins (Pronote, Schulmanager) entered in Admin, tried first, kept encrypted by the module that uses them; no password left in `.env` | **Accepted** | 2026-12-23 |
| [0072](0072-dependencies-update-themselves.md) | Renovate opens a pull request for each newer version and merges it once the tests have really run; exact Python versions | **Accepted** | 2026-12-23 |
| [0073](0073-database-page-from-the-code.md) | A page with every table and what protects it, written from the models; a test fails when a column is not explained | **Accepted** | 2026-12-23 |
| [0074](0074-frequently-asked-questions.md) | Frequently asked questions, written once in three languages, shown on the kiosk and in Admin | **Accepted** | 2026-12-23 |
| [0075](0075-no-https-at-home-a-tunnel-instead.md) | Plain `http` at home is a known, accepted risk; a tunnel closes it for those who want; why HTTPS isn't practical yet | **Accepted** | 2026-12-23 |
| [0076](0076-sign-ins-in-files-are-encrypted.md) | The Google, Family Link, Steam and Family Safety sign-ins are encrypted in their files, each key in another place; OneDrive can't be | **Accepted** | 2026-12-23 |
| [0077](0077-extra-time-from-todays-overview.md) | A « Temps en plus » button per system in today's overview; when it is closed, the time also opens it | **Accepted** | 2026-12-23 |
| [0078](0078-settings-in-admin-not-in-env.md) | Children, linked accounts and coins are set in Admin; `.env` only says what to start, and every problem leads to its repair | **Accepted** | 2026-12-23 |
| [0079](0079-one-screen-per-child.md) | A child's own screen by address (`/emma`, `/emma-leo`), what Family Link and Family Safety can filter, and pairing as the real lock | **Partly built** (the addresses, each screen's own data) | 2026-12-23 |
| [0080](0080-secrets-are-read-back-only-on-the-nas.md) | Admin never gives a password, key or token back; to find out why one fails, it is read on the NAS with `scripts/show-secrets.sh` | Accepted | 2026-12-23 |
| [0081](0081-protection-against-floods-of-requests.md) | What a flood of requests from the Wi-Fi would do, and a layered answer: pause calls to outside services, ceilings per container, a limit per device | **Partly built** (the pause on calls to outside services) | 2026-12-23 |
| [0082](0082-screens-one-page-per-system.md) | Écrans in Admin: a page each for Family Link, Family Safety and Steam, one setting for the whole week, then limits per app | **Partly built** (Family Safety's apps: to look at only) | 2026-12-24 |
| [0083](0083-install-the-kiosk-and-admin-as-apps.md) | Install the kiosk and Admin as apps: an icon of their own, and the steps for iPhone, iPad and Android said once | Accepted | 2026-12-24 |
| [0084](0084-https-at-home-with-lets-encrypt.md) | HTTPS at home with Let's Encrypt, without opening a port: first one address for everything, then a name and a certificate | **Partly built** (one address) | 2026-12-24 |
| [0085](0085-memory-charts-with-axes.md) | Memory charts a parent can read, with axes and dates; the figures kept 90 days, or as long as the parent wants | **Accepted** | 2026-12-24 |
| [0086](0086-disk-space-per-part-and-database.md) | Disk space in Admin: free on the NAS, each database file and how it grows, and what each container takes | **Accepted** | 2026-12-24 |
| [0087](0087-homework-and-tasks-told-apart.md) | Homework and tasks told apart on the kiosk; side by side, or with buttons, on a short screen | **Accepted** | 2026-12-24 |
| [0088](0088-screen-stats.md) | Écran stats: time per app and game, per day, week and month, and at what hour | **Proposed** (built, to be tried on a real family) | 2026-12-24 |
| [0089](0089-sign-in-of-a-switched-off-module.md) | A switched-off module's sign-in is kept or erased, by a parent | **Proposed** (built, to be tried on a real NAS) | 2027-01-01 |

## Format

ADRs use [Michael Nygard's format](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions):
`Status` → `Context` → `Decision` → `Consequences`

To propose a new ADR, copy an existing file, increment the number, and set Status to **Proposed**.
