# Add or remove a module

Kids-TaDa is made of **modules**. Each one is a Docker container on your NAS, with one job. This page says which ones you
always have, which ones you can add, and how. It is for the person who looks after the NAS: adding one takes SSH and
about five minutes, plus the module's own sign-in.

## How they work together

- **The main module** (`kids-tada-backend`) holds the tasks, the coins and the rewards. The wall screen and Admin talk only to it.
- **An optional module** knows one outside service or device, such as Steam, a school or a scanner. The main module asks it for
  what it needs over a private network inside Docker. Scans and OneDrive also share a folder on the NAS.
- **They fail alone.** If Steam's module stops, tasks and coins go on. Admin → Système → 🧩 Modules shows what needs attention.

The drawing is in the [README](../../README.md#architecture), and the reason for this design in
[ADR-0022](../adr/0022-pluggable-homework-provider-module.md).

## Always there

| Container | Job |
|---|---|
| `kids-tada-backend` | The main module: tasks, coins, rewards, database |
| `kids-tada-kiosk-ui` | The children's wall screen |
| `kids-tada-admin-ui` | Admin, for the parents |
| `kids-tada-watchtower` | Automatic updates. It stays stopped on a NAS that builds from source |
| `kids-tada-school-pronote` | French school. It starts with the others but does nothing until a child is connected in Admin |

## The ones you can add

| Name for `.env` | What it adds | Needs more than its name? | Guide |
|---|---|---|---|
| `steam` | Play time on Steam | No | [Steam](enable-steam.md) |
| `familylink` | Time on Android devices, with Google Family Link | No | [Family Link](enable-familylink.md) |
| `familysafety` | Time on a Windows PC, with Microsoft Family Safety | No | [Family Safety](enable-familysafety.md) |
| `schulmanager` | German school: homework, timetable, grades | No | [Schulmanager](enable-schulmanager.md) |
| `scan` | A ScanSnap scanner on the NAS | Yes: the scans folder | [Scanning](enable-scanning.md) |
| `classify` | Sorts the scans by child and subject | Yes: add `scan` too | [Sorting](enable-scanning.md#sorting-the-scans-optional) |
| `storage` | Keeps OneDrive folders and the NAS in step | Yes: several lines | [OneDrive](enable-storage.md) |

The last three have settings of their own: follow their guide instead of the steps below.

## Add one

1. **Connect to the NAS** and go to Kids-TaDa's folder:

   ```bash
   ssh your-user@nas-ip
   cd /volume1/docker/kids-tada
   ```

2. **Name the module** in `.env`. Open the file with `sudo nano .env` (or `sudo vi .env`) and find the line `COMPOSE_PROFILES`.
   Remove the `#` in front, and list every module you want, with commas and no spaces. Keep the ones already there:

   ```bash
   COMPOSE_PROFILES=steam,familylink
   ```

3. **Start it.** Use the command that fits how your NAS gets Kids-TaDa:

   | Admin → Système → 🧩 Modules shows | Command |
   |---|---|
   | « build de main » (built on the NAS) | `sudo sh scripts/build-from-source.sh` |
   | a version number (ready-made images) | `sudo docker compose up -d` |

   The other modules keep their data. The screen can be away for a moment while the containers are replaced.

4. **Connect it** in Admin → Système → 🧩 Modules. The new module is under **À réparer**, because nobody has signed in yet:
   **Réparer ici** leads to the right page. The module's guide explains the sign-in.

**Check:** the module's card is no longer under **À réparer**. On the NAS, `sudo docker ps` lists its container as `Up`.

## Remove one

1. Take its name out of `COMPOSE_PROFILES` in `.env`.
2. Stop and remove its container. Docker doesn't do that by itself. For Steam:

   ```bash
   sudo docker stop kids-tada-steam && sudo docker rm kids-tada-steam
   ```

3. Tell the main module: `sudo docker compose up -d`.

4. Its sign-in is still saved, encrypted. Admin → **Aujourd'hui** asks what to do with it: « Garder », so that adding the module back
   needs no new setup, or « Effacer la connexion », after which nobody can ever read it again. The kiosk's ⚙️ says so too. Kept,
   it can still be erased later, on the module's card in Système → Modules.

What the module has read (homework, screen time…) stays in its Docker volume. To erase that as well, for good:

```bash
sudo docker rm -f kids-tada-steam
sudo docker volume rm kids-tada-steam-data
```

[Scanning](enable-scanning.md#turning-it-off) and [OneDrive](enable-storage.md#turning-it-off) have steps of their own.

## If it doesn't work

| You see | Try |
|---|---|
| The module is still off in Admin | The line in `.env` still starts with `#`, or there are two `COMPOSE_PROFILES` lines: Docker reads the last one |
| « Activé mais ne répond pas » | Wait a minute, then read its log: `sudo docker logs --tail 50 kids-tada-steam` |
| `denied` or `unauthorized` while downloading | The images are public, so an old login is in the way: `sudo docker logout ghcr.io`, then download again |

A module for a service that isn't listed? See [Contributing](../../CONTRIBUTING.md).
