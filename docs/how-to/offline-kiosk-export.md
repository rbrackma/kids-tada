# Offline kiosk export

Generate a self-contained web page — no NAS, no internet, no install — that a household takes on
holiday for a few weeks. See [ADR-0045](../adr/0045-offline-kiosk-export.md) for why it works this
way.

## What it is

One HTML file with the next few weeks' tasks and a batch of celebration GIFs baked into it. Open
it in any browser, anywhere — double-click, or drag it into an open window — and it works, with no
connection of any kind, from the moment it is generated until the holiday is over. Ticking a task
saves in that page's own browser storage; nothing it does ever reaches the NAS again.

**No credential of any kind is in it.** Not a Google Tasks token, not a password, nothing that
identifies the household beyond the children's own first names and colours already shown on the
kiosk.

**No Admin, on purpose.** The person opening it might be a grandparent, not the parent who set
kids-tada up — so there is nothing to configure, log into, or get wrong.

## Generate one

In Admin → **Système → Hors ligne** → **🌴 Pack hors ligne**:

1. **Combien de jours ?** — how many days the holiday covers. The page shows each day's own
   tasks as that day actually arrives, using the device's own clock.
2. **Combien de GIFs ?** — how many celebration GIFs to embed, split evenly across the *selected*
   children. The estimated size updates as you type (a rough number — it only counts what is
   already on disk, so it costs nothing to try a few values). Asking for more than are approved
   just gives what exists.
3. **Pour quels enfants ?** — tap a child's chip to include or leave out their tasks and GIFs.
   Everyone is selected by default; only one child going on holiday? Deselect the rest. At least
   one must stay selected.
4. **📦 Générer le pack.** For several children over several weeks this reads a lot of tasks (one
   round trip per child per day), so it can take a few seconds — wait for it rather than clicking
   again.

The result is a zip, saved on the NAS as
`data/exports/kids-tada-offline-<date>-<time>.zip` inside the backend's own data folder. Click
**⬇️ Télécharger** to save it straight from your browser (SFTP or File Station still work too).
The newest pack stays in view; older ones are folded below it, and « Tout supprimer » erases them.
Admin lists every pack already generated, with its size, a download link and a delete button —
nothing here ages them out on its own.

## Use it

1. Unzip it anywhere — a USB stick, a laptop's desktop, wherever it is going.
2. Open `kids-tada-offline.html` in a browser. That is the whole setup.
3. Each child taps their own tasks as they do them; a coin count and a celebration GIF play the
   same way the kiosk's own do. The page remembers everything even if it is closed and reopened.
4. The page and the read-me next to it in the zip (`LISEZ-MOI.txt`, `README.txt` or `LIESMICH.txt`)
   are in the language chosen in Admin when you made the pack. The read-me repeats these steps.

## When you're back

The page shows each child's total for the whole period. Read that number and enter it in
Admin → **Famille → Pièces → Ajuster les pièces** — there is no automatic way back into the real coin ledger,
by design (see the ADR). Nothing else needs reconciling: no reward catalogue and no task history
travelled with the export, so there is nothing else to merge.

## What is not carried over

- **Coin balances and the reward catalogue.** Each child's page starts its own count at zero; nothing
  is redeemable there. Bring the total back by hand (above).
- **Homework, grades, the timetable, scans, GIF *downloading*.** None of those modules is reachable
  offline, so none of them is in the export — only tasks and already-approved GIFs.
- **Undo.** A tapped task stays done; there is no way to un-tick it on the page itself, the same as
  on the real kiosk.

## Troubleshooting

| Problem | What is happening |
|---|---|
| "Could not read tasks for child … the task provider is unavailable" | Generating the pack reads Google Tasks live, once per child per day — the same as any other task read. If Google Tasks itself is unreachable right now, nothing is written; wait and try again. |
| A child's column says "Rien de prévu" every day | The window may not have started yet, or the device's clock/timezone is wrong — the page has no way to ask anyone what day it really is. |
| The GIF count says fewer than you asked for | Only that many are approved for that child in Admin's GIF review right now — approve more first if you want a bigger batch. |
| The zip is large | Base64-embedded GIFs are the main cost (about a third bigger than the raw files) — ask for fewer GIFs, or a shorter window, to shrink it. |
