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

In `.env` (see `.env.example`'s "Microsoft Family Safety module" section):

```bash
COMPOSE_PROFILES=...,familysafety      # add familysafety to what's already there
FAMILYSAFETY_TIMEZONE=Europe/Paris
```

```bash
sudo docker compose up -d kids-tada-familysafety
```

## 2. Sign in

On a computer or a phone at home, open **`http://<nas>:8008/admin/login`** and follow the page. Once step 4 is
done, it also opens from Admin → Famille → 📱 Écrans → 💻 Temps d'ordinateur → **Se connecter**.

1. Open Microsoft's sign-in page from there, and sign in as the **parent**.
2. You land on a **blank page**. That is normal.
3. Copy that page's whole address, paste it into the Kids-TaDa page, and confirm.

- **Kids-TaDa never sees your password.** The address holds a code that works once.
- **It opens Family Safety only**, not your mail or files.
- **It is stored only on the module's volume, encrypted**, never in `.env`.
- **When it stops working**, the kiosk's ⚙️ turns orange with 💻⚠️ and shows these steps, with a QR code to
  this page. Do them again; nothing else to change.
- **To cut it off:** change the Microsoft password, or delete the module's volume.

## 3. Map each child

```bash
curl http://<nas>:8008/admin/family
```

Put each child's id in `.env`. `FAMILYSAFETY_CHILD_N_ID` must be the same as that child's `CHILD_N_ID`:

```bash
FAMILYSAFETY_CHILD_1_ID=child1
FAMILYSAFETY_CHILD_1_MEMBER_ID=...
```

```bash
sudo docker compose up -d kids-tada-familysafety
curl http://<nas>:8008/people/child1/schedule   # must match the Family Safety app
```

## 4. Tell the backend to use it

```bash
FAMILYSAFETY_PROVIDER_URL=anything-non-empty
```

```bash
sudo docker compose up -d kids-tada-backend
```

## 5. Create the reward

Admin → Famille → 📱 Écrans → **🎯 Liste finie = temps d'écran**. To open the PC **and** Steam with one finished list,
choose **Steam**, then tick **Microsoft Family Safety** under *Donner aussi du temps ailleurs*. See
[Reward a finished list](reward-a-finished-list.md#one-list-time-in-several-places).

Admin → Famille → 📱 Écrans → **💻 Temps d'ordinateur** shows and changes the child's Windows limits, day
by day, and adds time for today.

**To stop managing Family Safety here:** at the top of the same section, under *Qui décide des limites ?*, choose
**Seulement Family Safety**. Kids-TaDa then changes nothing there and finished lists give no time there; your rules are
kept for when you switch back. To check: the limits disappear from this section, and it says under its title
**⏸ Sans Kids Tada** ([ADR-0070](../adr/0070-hand-a-screen-time-system-back-to-its-own-app.md)).

## How the minutes are added

`FAMILYSAFETY_GRANT_METHOD` picks one:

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
| `POST /grant` returns **422** | No `FAMILYSAFETY_CHILD_N_*` block for that child |
| "Microsoft shows no Windows schedule" | Turn on Screen time for Windows in Family Safety. A single limit shared with Xbox may not be supported |
| A claim never grants by itself | `FAMILYSAFETY_PROVIDER_URL` is empty, or the backend wasn't restarted |
| Windows is open but Steam is blocked | Family Safety can also limit or block an **app**: check *App and game limits* |

If anything fails, the reward is never lost: it waits in Admin's **À accorder**.

> ⚠️ **Known exposure.** Like every Kids-TaDa module, port `8008` answers anyone on your home network with no
> password. See [ADR-0049](../adr/0049-parent-lock-and-child-reachable-surfaces.md).

## Local development

`.claude/launch.json` has a `familysafety` entry: `http://localhost:8008`, with its sign-in and database in
`modules/familysafety/data/` (gitignored).
