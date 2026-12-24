# ADR-0079: One Screen per Child, by Address

**Date:** 2026-12-23
**Status:** **Partly built** (2026-12-24): the addresses (part 1) and the switch « Sur l'écran principal » (part 4). Open: a screen gets only its own
children's data (part 2) and pairing (part 3). One test on a real child's tablet decides how much they matter (see « Test first »).

**See also:** [ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md) (what a child can reach) ·
[ADR-0075](0075-no-https-at-home-a-tunnel-instead.md) (home network) ·
[ADR-0078](0078-settings-in-admin-not-in-env.md) (children in Admin)

## Context

Today there is one screen, with everybody on it. It suits the wall. It doesn't suit a child's own tablet, where the parents want:

1. the child's column alone, without the others;
2. **no way to open another child's page**, by typing an address or otherwise;
3. an address that Google Family Link or Microsoft Family Safety can allow while everything else stays blocked;
4. nothing to configure in Docker for each new child.

## Two separate questions

**What does this address show?** That is comfort. **Who may open it?** That is protection.
A port, a path or a name only answers the first: whoever knows one address guesses the next. The second needs
either a filter on the child's device, or a server that refuses. Kids-TaDa can only be sure of the second.

## What the parental controls can filter

| | Google Family Link (Chrome) | Microsoft Family Safety (Edge) |
|---|---|---|
| Approve one exact address | Yes: address, port and path all count | Not documented |
| Approve a whole host name | Yes: then **every** port and path on it is open | Yes, for a web site |
| Other browsers | Chrome only; the others are blocked as apps | Edge only; the others are blocked |
| Known hole | A dot added after the host name got around a *block* | Reports of « allowed sites only » not holding |

The Family Link column comes from reading Chrome's source, not from a test: a parent's entry is compared either with the
whole address (without what follows `?` or `#`) or with the host name alone, never with « host and port » or « start
of a path ». Whether the Family Link **app** accepts such an entry for a home address isn't known.

So with « only approved sites », ports and paths are **equally** filterable. Ports have no advantage there.

## Options

| | Paths: `/emma`, `/emma-leo` | Ports: `:12346`… | Host names: `emma.home` |
|---|---|---|---|
| Set-up | None: a child added in Admin has an address | Ten ports opened in advance, then assigned in Admin | Names added on the home router; not every router can |
| Easy to remember | Yes | No | Yes |
| Any mix of children | Yes, by writing it | One port each, assigned first | One name each |
| Family Link | Exact address | Exact address | Exact address **or** whole host |
| Limit | A new first name is a new address | Ten; a port may already be used on the NAS | Depends on the router |

## Proposal

### 1. Paths

| Address | Shows |
|---|---|
| `http://<nas>:12345/` | Everybody, as today |
| `http://<nas>:12345/emma` | Emma |
| `http://<nas>:12345/emma-leo` | Emma and Leo, in that order |

- The name is the first name in small letters, without accents, spaces or hyphens (« Anne-Lise » → `annelise`), because
  the hyphen separates children. Two children with the same name: `emma` and `emma2`.
- Admin → Système → 👧 Enfants shows each child's address, with a copy button and a QR code.
- **An address that matches nobody** shows a short page: « Cette adresse n'est à personne », where to look in Admin, in words, and
  a QR code to the guide. It never lists the children: that would hand out the addresses.
- On one child's screen: the column takes the whole width.

**As built:**

- The backend makes the addresses (`addresses` in `services/household.py`); `/config` gives them to the kiosk, and Admin shows the same ones.
- One wrong name in `/emma-xyz` shows the « nobody » page, not half of it.
- A few names the web server already uses (`api`, `docs`…) get a number: `/api2`.
- No ⚙️ and no pop-up for a parent on a child's own screen. The family pot shows as on the main screen.
- Installed as an app, the icon opens the child's address: the web server fills it into the manifest.
- What a screen keeps for when the network is down is kept per address.

### 2. A screen gets its own children's data, and nothing else

All screens now ask one shared address (port 8000) for data, and that address answers for any child. Hiding a column wouldn't
hide the data. So:

- the screen's data comes through its own address (`:12345/api/…`), with only what a child's screen needs: reading the
  day, ticking a task, claiming a reward;
- every request says which screen it comes from, and the server refuses the other children;
- ports 8000 and those of the modules are no longer open on the home network. Admin goes through its own address the
  same way. This is layer 1 of ADR-0049, and without it a child who knows the port still sees everything.

### 3. « Only on known devices », one switch in Admin

This is the protection that doesn't depend on a filter.

- Off (the start): addresses work for anyone at home. The filter on the child's device is the barrier.
- On: a device must be **paired** once. In Admin, a parent touches « Relier un écran » beside the child and scans the QR code
  with that device. It gets a random key, kept by its browser and tied to that child. Without a key, every address,
  `/` included, shows only « Demande à un parent ».
- Changing `/emma` to `/leo` on Emma's tablet is then refused by the server, whatever the browser, the network or the filter.
- Admin lists the paired devices and can remove one.
- The wall tablet is paired for « everybody ».

It protects nothing while Admin has no password: a child could open Admin and pair a device. So it comes **with** the
parent lock of ADR-0049 (layer 2), not before.

## Test first

Today's kiosk already answers any path, so this needs no new version. On a child's tablet, with Family Link set to
« only approved sites »:

1. Approve exactly `http://<nas>:12345/emma`.
2. Open it: the kiosk must show, **with its tasks**.
3. Open `http://<nas>:12345/`: it must be refused.

| Result | Then |
|---|---|
| Both right | Paths, as proposed |
| The app refuses the entry, or opens everything on the NAS | The filter can't tell two pages apart: the pairing (part 3) becomes the protection, or host names if the router can |
| The page opens but stays empty | The filter blocks the data: part 2 repairs it, since page and data then share one address |

The same three steps in Edge give the missing Family Safety column.

### 4. Which screens show a child

Each child in Admin → Système → 👧 Enfants has a switch, « Sur l'écran principal », on at the start. **Already built**, on its
own: `/` leaves out the children who are switched off, and nothing else about them changes. The child's own screen
is a second line beside it, with its address, so a child can be on the wall, on their own tablet, or on both.
A hidden child's super-hero missions are still refused in Admin, which can't tell whether their own screen is open. They can be
started on that screen.

## Order of work

1. Paths, the « nobody » page and the addresses in Admin: useful at once. **Done.**
2. Data through the screen's own address, ports closed.
3. Parent lock, then pairing.

## Questions for the household

| Question | Proposed answer |
|---|---|
| Family pot on a child's own screen? | Yes if the child puts coins in it: the total, without who earned what |
| ⚙️ on a child's own screen? | No. It is for parents, and stays on the wall |

## Consequences

- No port to open and no line in `.env`, now or for the next child.
- A child renamed in Admin has a new address, to approve again on their device. Admin says so before saving.
- The kiosk keeps its last data for when the network is down. That copy must be kept per screen, or a tablet once used for
  everybody would still show the others.
- Until parts 2 and 3 are built, an address is comfort plus the filter, not a lock. The guide must say so.

## Sources

[Chrome's Family Link filter](https://raw.githubusercontent.com/chromium/chromium/main/components/supervised_user/core/browser/family_link_url_filter.cc) ·
[Google For Families Help](https://support.google.com/families/answer/7087030?hl=en) ·
[the dot after the host name](https://aydinnyunus.github.io/2026/09/09/family-link-trailing-dot-bypass/) ·
[Microsoft: filter websites in Edge](https://prod.support.services.microsoft.com/en-us/account-billing/filter-websites-and-searches-in-microsoft-edge-3034d91e-5efa-9fbe-1384-46009f087ccf) ·
[Microsoft Q&A: allowed sites only](https://learn.microsoft.com/en-us/answers/questions/5424254/microsoft-family-app-can-not-do-allow-only)
