# ADR-0050: Help and Assistance on the Kiosk — Modules, Documentation, and "Ask an AI" from a Phone

**Date:** 2026-12-13
**Status:** **Accepted** (2026-12-13), with the household's answers to the open questions
recorded under [Decisions taken](#decisions-taken). **Built:** the
❓ Help button, with a "Getting started" tab
([ADR-0056](0056-first-run-onboarding.md)), a questions tab
([ADR-0074](0074-frequently-asked-questions.md)), and since 2026-12-24 the Modules, Documentation and "Ask an AI" tabs with the
phone page ([as built](#as-built-2026-12-24)). Depends on [ADR-0051](0051-multi-language-ui.md) for its texts.

**See also:** [ADR-0043](0043-admin-modules-panel-and-tabs.md) (the module registry) ·
[ADR-0048](0048-steam-playtime-rewards.md) (the kiosk's ⚙️ Connexions) ·
[ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md) (what a child's screen may show) ·
[ADR-0051](0051-multi-language-ui.md) (languages)

## Context

A parent standing in front of the kiosk should be guided: what Kids-TaDa can do, which modules
are set up in *this* house, how to set up or repair one, and how the system works. Today that
knowledge lives in `docs/` and in the two doc-as-code pages (architecture, functional flows),
reachable only from a computer, through Admin or GitHub.

The household wants the questions to go through an AI assistant on the parent's phone. Scanning
a QR code on the kiosk would carry the question, with Kids-TaDa's context, to ChatGPT, Claude or
Gemini.

What constrains the design:

- **The kiosk is child-reachable** (ADR-0049): whatever it shows or links to must be read-only,
  hold no secret, and never lead into Admin.
- **Pre-filled AI links are not reliable** (checked December 2026, unofficial sources):
  - ChatGPT honours a query parameter in most reports;
  - Claude's `?q=` is reported both working and broken;
  - Gemini has no pre-fill at all.

  Copy-and-paste is the only method that always works.
- **The repository is private today.** A GitHub link inside the question means nothing to an AI
  assistant, which can't open it. The household plans to open-source the repository later
  (after the children's first names are removed from tracked files); its `docs/` then become
  readable by anyone, AI assistants included.
- **Maintenance:** every module would need help text in three languages. That must stay one
  place to edit per module, checked by the build, not prose scattered across screens.

## Decision

### 1. A "❓ Aide" button next to the ⚙️

The top bar gets a **❓ Aide** button **beside** the existing ⚙️ Connexions, which stays as it
is, alert included (orange with 🎮⚠️ / 📱⚠️ when a connection needs renewing). Repairing a
connection stays one tap away; help is the other button. ❓ Aide opens a full-screen help with
three tabs:

| Tab | Shows |
|---|---|
| **Modules** (default) | Every module Kids-TaDa offers, and its state in *this* house |
| **Documentation** | The architecture and functional-flow doc-as-code pages, browsable on the kiosk |
| **Poser une question** | "Ask an AI" for anything not covered by a module |

A module card whose connection needs renewing says so and points to the ⚙️; it doesn't repeat
the renewal steps.

### 2. Modules: what's available and what's configured

- **Data:** a kiosk-safe `GET /kiosk/modules`, built from the existing module registry (ADR-0043,
  `backend/app/services/modules.py`). For each module it returns its id, its state (**active** /
  **active, needs attention** / **not set up**) and a warning *code*. It returns no URL, no
  port, no container detail and no account.
- **On screen:** one card per module, "Ce que ça fait" and its state. Each card has two QR codes:
  - **Guide**: the module's how-to (`ModuleSpec.docs`, which already exists);
  - **Demander à une IA**: the "ask an AI" phone page for that module (below).
- **The header** says what the household asked for, for example *"12 modules disponibles · 4
  configurés chez vous"*, followed by *"Vous pouvez poser vos questions dans n'importe quelle
  langue."*

### 3. "Ask an AI" goes through a small phone page

- **The kiosk's QR code** opens a page served by the kiosk container itself:
  `http://<kiosk>/help/ask?topic=<module or general>`. It's read-only and on the home network,
  and it isn't Admin. Pre-filled links are unreliable, and a QR code holding a whole prompt
  becomes too dense to scan from a wall screen, so the page does the work.
- **The page shows the prepared question** with **📋 Copier**, then four buttons:
  - **Ouvrir ChatGPT**, **Ouvrir Claude**, **Ouvrir Gemini**: each copies the question and opens
    that assistant, pre-filling it where that works;
  - **Autre assistant**: copies the question only, for any other assistant the parent uses.

  The question is in the household's language (ADR-0051):

  > I use Kids-TaDa, a self-hosted family task kiosk (documentation: `<repository URL>`, once
  > the repository is public).
  > Modules available: Homework (Pronote), Scanning, Sorting scans, OneDrive sync, Family Link,
  > Steam. Configured on my system: Steam, Family Link. **I want to set up the Steam module:
  > how do I do that?** Please answer in French.

- **The house context comes from `/kiosk/modules`:** module *names* and states only, never an
  id, account or address.
- **The general "Poser une question" tab** uses the same page, with the parent's question left
  open: *"I want to …"*.

### 4. The documentation, readable on the kiosk

- **The kiosk image bundles the two doc-as-code pages** and their assets, as the Admin image
  already does. The Documentation tab shows them same-origin, in an in-app viewer with a back
  button. They're never loaded from Admin's port, so a link in them can't lead into Admin.
- **English only** (ADR-0051): translating them would double the doc-as-code maintenance.
- **Links to `docs/*.md`** from those pages become QR codes to the file on GitHub, to read on a
  phone, instead of raw Markdown on the wall screen.
- **Diagrams need the network:** Mermaid loads from a CDN, as it does in Admin. An offline kiosk
  shows the tables without diagrams.

### 5. No separate public documentation site

An AI assistant can only use documentation it can read. No GitHub Pages or other docs site is
built: the repository itself will be open-sourced later, and GitHub renders its `docs/` already.

- **Until then**, the questions carry their own context (the module list and a one-line
  description each), and the guide QR codes point to the files in the private repository,
  which open for a parent signed in to GitHub.
- **Once the repository is public**, the same QR codes work for anyone, and the question adds
  the repository URL so the assistant can read the how-tos. Nothing else changes.

### 6. Maintenance: one place per module

- **One entry per module:** a module's help is its `ModuleSpec` (id, how-to path; already there)
  plus three catalog keys per language in ADR-0051's catalogs: `module.<id>.title`, `.what` and
  `.ask` (the "I want to …" sentence).
- **The build checks it:** a test fails if a module in the registry lacks any of these keys in
  any language. Adding a module means one registry entry, one how-to and its translations, all
  in the same PR.
- **A new tab in the `child-reachable-surfaces` checklist** (ADR-0049): help pages are read-only,
  hold no secret, and never link into Admin.

## As built, 2026-12-24

Modules and "Ask an AI" follow the decision above, except:

- **The phone page is `http://<kiosk>/?ask=<topic>`**, not `/help/ask`: the public demo is a folder of files, where any other path
  is a 404. The topic is the container without `kids-tada-` (`steam`, `school-pronote`), or `general`.
- **`GET /kiosk/modules` already existed** for the ⚙️ ([ADR-0078](0078-settings-in-admin-not-in-env.md)). It gained a list of all modules,
  with their state only.
- **A tap on a module opens its two QR codes**, one module at a time: a phone facing a wall of codes reads the wrong one.
- **The parent's question has a field of its own.** The context that goes along is folded under it, to read before sending.
- **One question per state, not per module:** set it up, repair it, or an open question. So a module has two texts per language, its
  name and what it does, not three. TypeScript checks the languages, and `test_modules.py` that no module is forgotten.
- **"Another assistant"** is the *Copy* button.
- **Eight modules:** the optional ones. The OneDrive engines count as part of the storage module, and Pronote, whose container always
  runs, counts as not set up while no child is connected.
- **The repository's address is not in the question** while the repository is private (`AskPage.tsx`, `ask.context`), and the texts
  under the guide codes (`help.modules.guideText`) say that GitHub asks for an account. Both change on the day it is public.

The Documentation tab, except:

- **Three pages, not two:** the database page came later. The Welcome screen, before the first child, has the same buttons.
- **The kiosk serves the pages itself** (its image is built from the repository's root, like Admin's). Until now it loaded them from
  Admin's port.
- **No link leaves the viewer.** Links between the pages and inside them work. Any other shows a QR code: `docs/` and the pages' own files
  on GitHub, other sites as they are. Links to `localhost`, such as the API's pages, say that they are for a parent's computer.
- **On a phone, `http://<kiosk>/docs/…` goes on to GitHub**, so these links also work there.
- **Offline, the tables are missing too**, not only the diagrams: both are drawn by scripts from a CDN.
- **The public demo has no Documentation tab** while the repository is private: the demo would publish it.

## Consequences

- A parent can find out, from the kiosk, what's possible, what's set up, how it works, and how
  to fix it, without a computer, with an AI assistant of their choice on their phone.
- **The top bar gains one button** (❓ Aide); the ⚙️ stays.
- **The kiosk image grows** by the doc-as-code pages (a few hundred kB).
- **Depends on ADR-0051** (texts in three languages). Until the repository is open-sourced, the
  AI's answers rest on the question's own context only.
- **Not addressed:** answering questions on the kiosk itself (no AI runs locally); Admin's own
  help (it has the full docs already).

## Decisions taken

The household's answers to the questions this ADR asked when proposed (2026-12-13):

1. **Keep both buttons.** ❓ Aide sits next to the ⚙️ Connexions, which isn't folded into it.
2. **No public documentation site.** The repository will be open-sourced later; that makes its
   `docs/` public, and no separate site is needed.
3. **Assistants offered:** ChatGPT, Claude and Gemini, each with its own button, plus one
   **Autre assistant** button that copies the question for any other assistant.
