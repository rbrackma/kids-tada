# Enable the Microsoft Family Safety module

This module gives a child extra time on a **Windows PC** when they claim a reward on the kiosk. It is
**optional** and off by default, like [Family Link](enable-familylink.md) and [Steam](enable-steam.md).

> ⚠️ **One thing is not proven yet.** Microsoft publishes no API for Family Safety, so the module follows what
> two community projects do. Reading and adding time work on a real family. Whether a **locked** PC opens when
> time is added still has to be checked: step 6 of the [spike runbook](../spikes/familysafety-spike.md).

> **Windows limits must be switched on** in Family Safety (*Screen time → Windows*, separate from Xbox). While
> they are off the PC is always open, and a reward adds nothing.

Before this, in Microsoft Family Safety: the child signs in to Windows with their **own Microsoft account**,
that account is a *member* of your family, and **Screen time** is on with a limit for Windows.

Why it works this way: [ADR-0066](../adr/0066-microsoft-family-safety-and-combined-rewards.md). How the pieces
fit together: the [connection diagram](../../doc-as-code-architecture/) (*Family Safety Connection*).

## 1. Start the module

In `.env`, add `familysafety` to `COMPOSE_PROFILES`. That is the only line:

```bash
COMPOSE_PROFILES=...,familysafety      # keep what's already there
```

```bash
sudo docker compose up -d
```

Admin → Système → 🧩 Modules now shows it under **À réparer**, because it isn't connected yet: **Réparer ici** leads
to the right section.

## 2. Sign in

On a computer or a phone at home: Admin → Famille → 📱 Écrans → 💻 Family Safety → **Se connecter**, and follow
the page that opens.

1. Open Microsoft's sign-in page from there, and sign in as the **parent**.
2. You land on a **blank page**. That is normal.
3. Copy that page's whole address, paste it into the Kids-TaDa page, and confirm.

- **Kids-TaDa never sees your password.** The address holds a code that works once.
- **It opens Family Safety only**, not your mail or files.
- **It is stored only on the module's volume, encrypted**, never in `.env`.
- **When it stops working**, the kiosk's ⚙️ turns orange with 💻⚠️ and shows these steps, with a QR code to
  this page. Do them again; nothing else to change.
- **To cut it off:** change the Microsoft password, or delete the module's volume.

## 3. Say which account is whose

Admin → Famille → 📱 Écrans → **💻 Family Safety** has a button for every child. One marked *à relier* has no account yet: touch it and
follow the steps there; at the last one, tap the child's account. From Admin → Système → 👧 Enfants, **Family Safety — à relier**
under a child leads to the same place. To change an account later: **👤 Compte parent**, at the top of the page.

No account to tap? Add the child to your Microsoft family first, then touch **Relire les comptes**; it can take a minute. The limits shown
afterwards must match the ones in Family Safety.

## 4. Create the reward

Admin → Famille → 📱 Écrans → **🎯 Liste finie = temps d'écran**. To open the PC **and** Steam with one finished list,
choose **Steam**, then tick **Microsoft Family Safety** under *Donner aussi du temps ailleurs*. See
[Reward a finished list](reward-a-finished-list.md#one-list-time-in-several-places).

Admin → Famille → 📱 Écrans → **💻 Family Safety** shows and changes the child's Windows limits, for
the whole week, for school days and weekend, or day by day, and adds time for today.

**Limits per app:** under the hours, **Voir les applications et leurs limites** lists the child's Windows apps: with a limit, blocked, and
the others. It is only to look at: a limit or a block is changed in Family Safety. Xbox and phones aren't in it.

**To stop managing Family Safety here:** on the same page, in **👤 Compte parent**, switch off
**Kids Tada gère les limites**. Kids-TaDa then changes nothing there and finished lists give no time there; your rules are
kept for when you switch it on again. To check: the limits disappear from this section, and it says under its title
**⏸ Sans Kids Tada** ([ADR-0070](../adr/0070-hand-a-screen-time-system-back-to-its-own-app.md)).

## How the minutes are added

`FAMILYSAFETY_GRANT_METHOD` in `.env` picks one (without it, `daily`):

| Method | What it does | Good to know |
|---|---|---|
| `daily` (default) | Raises **today's** limit, and puts it back after midnight | Nothing is lost while the PC starts. If the NAS is off at midnight, the limit is put back when it starts again |
| `window` | Opens Windows from now, for the reward's minutes | The time runs at once, PC on or off |

Kids-TaDa asks you first (**Décision requise** in Admin) in two cases:

- **no allowed hours left today**, because extra minutes would be useless;
- **a parent locked the PC**, because Kids-TaDa never lifts your lock by itself.

If you allow it, Windows opens right away, for those minutes only.

## Troubleshooting

| Symptom | Cause |
|---|---|
| The kiosk's ⚙️ is orange with 💻⚠️ | The sign-in no longer works. Do step 2 again |
| The sign-in page refuses the address | The code works once and for a few minutes: start again. Or the account isn't a parent of the configured children |
| `POST /grant` returns **422** | That child isn't linked to an account: step 3 |
| "Microsoft shows no Windows schedule" | Turn on Screen time for Windows in Family Safety. A single limit shared with Xbox may not be supported |
| A claim never grants by itself | The child has no account (step 3), or **Kids Tada gère les limites** is switched off. Admin → Système → 🧩 Modules says what is missing |
| Windows is open but Steam is blocked | Family Safety can also limit or block an **app**: check *App and game limits* |

If anything fails, the reward is never lost: it waits in Admin's **À accorder**.

> The module has no address of its own on your network: only Admin leads to it. Set
> [a code on Admin](../security.md#a-code-on-admin) so that only you can open it.

## Local development

`.claude/launch.json` has a `familysafety` entry: `http://localhost:8008`, with its sign-in and database in
`modules/familysafety/data/` (gitignored).
