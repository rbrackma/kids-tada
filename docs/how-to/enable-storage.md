# Enable OneDrive sync

Keep each child's school folder in their OneDrive and on the NAS **in step, in both directions**,
and see in Admin which files were **added, changed or removed** (**Admin → Documents → 🗂️ Fichiers**).

- A file the child saves on their computer reaches OneDrive, then the NAS.
- A file put in the child's NAS folder reaches their OneDrive. That includes a **scan the child
  accepts on the kiosk** ([Enable scanning](enable-scanning.md)): it is filed into their folder,
  and the sync takes it the rest of the way.
- The kiosk shows nothing about this; it is for parents.

**How it works, and why:** [ADR-0038](../adr/0038-external-storage-module.md). Two pieces run: an
off-the-shelf sync client (`driveone/onedrive`, **one container per child**) does the syncing, and
`kids-tada-storage` only *watches* the folder, read-only, to fill the Admin list.

> **Read this once.** Two-way sync means **a delete on the child's computer deletes the file on the
> NAS too.** The NAS folder is **not a backup.** Recovery is OneDrive's own recycle bin and version
> history (about 30 days for deleted files on a personal account) — nothing else is built on top.
> See [Recovering a file](#recovering-a-file).

## Before you start

| You need | Why |
|---|---|
| A **personal** Microsoft account for the child (OneDrive) | A school or Microsoft 365 account usually blocks a third-party sync app without admin consent |
| The **school folder already in their OneDrive** — for example `school-folder/2026-2027-quatrieme`, with a sub-folder per course | This is the one folder that is synced; **never the whole OneDrive** |
| The kids-tada stack already running with the child in `.env` | The watcher asks the backend who the children are |
| SSH access to the NAS, and a **non-root** DSM account whose numeric user and group ids you know (`id`) | The sync client refuses to run as root |

A sharing link (`1drv.ms/…`) **cannot** replace the sign-in: it lets a person open the folder in a
browser, but a program is refused. You sign in once as the child instead (step 5).

## 1. Decide four names

| Name | Example | What it is |
|---|---|---|
| **Child id** | `child1` | Only used to name the container |
| **NAS folder** | `First Last` | The child's folder under the share — **exactly the name they have in Admin** (Système → 👧 Enfants). You write it once more in `.env`, as `STORAGE_CHILD1_FOLDER`, because Docker needs it before Kids-TaDa runs. After a new name in Admin, change it here too, and rename the folder. (A name containing `/ \ : * ? " < > |` would differ, because classify strips those characters from the folder name; unusual, but rename the child if it applies) |
| **OneDrive folder** | `school-folder/2026-2027-quatrieme` | From the **root of the OneDrive**, no leading `/`, and **no `Documents/`** (in a OneDrive web address that word is the library, which *is* the root) |
| **Your DSM ids** | `1029` and `100` | The user and group the synced files will belong to. **Not `0`** |

## 2. Configure `.env`

```
# Load the sync engine file as well, and switch the feature on (keep your existing profiles).
COMPOSE_FILE=compose.yml:compose.storage.yml
COMPOSE_PROFILES=scan,classify,storage

# Who the synced files belong to: your DSM user and group ids. Never 0. Give the scanner the same
# ids, so a scan classify files and a file the sync engine writes belong to the same account.
STORAGE_UID=1029
STORAGE_GID=100
SCAN_OUTPUT_UID=1029
SCAN_OUTPUT_GID=100

# A folder on the NAS that holds an empty skeleton of the OneDrive path, one folder per child.
STORAGE_ENGINE_DIR=/volume1/onedrive-engine

# The child's name, exactly as in Admin: it is their folder on the NAS. Then their OneDrive folder.
STORAGE_CHILD1_FOLDER=John
STORAGE_CHILD1_REMOTE=school-folder/2026-2027-quatrieme
```

By default the watcher and the sync both use the **scans share** (`SCAN_SHARE_PATH`, normally
`/volume1/scans`), so that a scan a child files reaches OneDrive. To keep scans and OneDrive apart
set `STORAGE_SHARE_PATH` to a folder of its own.

Edit `.env` however you like. To append the lines from a terminal, **use this single command rather
than a multi-line here-document**: a pasted `<<EOF … EOF` sometimes loses its closing line in a
terminal, and then nothing at all is written. Adjust the ids, the name and the OneDrive folder first, and make
sure `storage` is in `COMPOSE_PROFILES`:

```bash
cp .env .env.bak-before-storage
printf '%s\n' '' '# --- OneDrive sync (ADR-0038) ---' 'COMPOSE_FILE=compose.yml:compose.storage.yml' 'STORAGE_UID=1029' 'STORAGE_GID=100' 'SCAN_OUTPUT_UID=1029' 'SCAN_OUTPUT_GID=100' 'STORAGE_ENGINE_DIR=/volume1/onedrive-engine' 'STORAGE_CHILD1_FOLDER=John' 'STORAGE_CHILD1_REMOTE=school-folder/2026-2027-quatrieme' >> .env
sed -i 's/^COMPOSE_PROFILES=.*/COMPOSE_PROFILES=scan,classify,storage/' .env
```

Then check that Compose really sees the engine. **This is the check that catches a missing
`COMPOSE_FILE`:**

```bash
sudo docker compose config --services | grep -i storage
```

You should see **both** `kids-tada-storage` and `kids-tada-storage-onedrive-child1`. If only the first
appears, `COMPOSE_FILE` is not in effect (the line is missing from `.env`, or its two file names are
not separated by a single colon), and every later command will say `no such service`. A message like
`set STORAGE_… in .env` instead means the file *is* being read and that value is missing.

`compose.storage.yml` has one block, for `child1`. **For another child**, copy the service and its
volume, rename `child1` (in the service name, container name and volume), and
rename `STORAGE_CHILD1_FOLDER` and `STORAGE_CHILD1_REMOTE`. Every value there is *required*: with any of them missing, `docker
compose` stops with a message instead of starting an engine that might sync too much.

## 3. Create the folders

The client mirrors the whole OneDrive path under its sync folder, so a skeleton of that path is
needed once. Then the child's real NAS folder is mounted *at the end of it*, which is what puts the
course folders directly inside `<share>/<child>/`.

```bash
sudo mkdir -p "/volume1/onedrive-engine/child1/school-folder/2026-2027-quatrieme"
sudo mkdir -p "/volume1/scans/First Last"
sudo chown -R 1029:100 /volume1/onedrive-engine "/volume1/scans/First Last"
```

(`mkdir` says *permission denied* under `/volume1`? Use `sudo`, as above, or create a shared folder
in DSM → Control Panel → Shared Folder.)

If you changed `SCAN_OUTPUT_UID/GID` just now, recreate the scan containers so they pick it up:

```bash
sudo docker compose up -d
```

## 4. Relax the file modes — before the first sync

The client creates folders as `700` and files as `600` (owner only), which would lock out every
other DSM account and the watcher. Two settings fix it, but they only apply to files created
*afterwards*, so set them first:

```bash
sudo docker compose create kids-tada-storage-onedrive-child1
sudo docker run --rm -v kids-tada-storage-onedrive-child1-data:/conf alpine sh -c 'printf "\nsync_dir_permissions = \"775\"\nsync_file_permissions = \"664\"\n" >> /conf/config && chown 1029:100 /conf/config && tail -5 /conf/config'
```

You should see the two lines printed back. (Run it once: a second run just adds them twice, which is
harmless.)

**Use your own ids in the `chown`** (`STORAGE_UID:STORAGE_GID`). It is not optional: this helper runs
as root, so on a fresh volume it *creates* the config file owned by root, and the sync client — which
runs as your ids — must be able to rewrite it. Without it the first run stops with
`Cannot open file /onedrive/conf/config in mode 'w' (Permission denied)`.

## 5. Sign in, and take a first copy — download only

This first run **cannot upload or delete anything**: it only copies OneDrive down.

```bash
sudo docker compose run --rm -e ONEDRIVE_DOWNLOADONLY=1 -e ONEDRIVE_SYNC_ONCE=1 -e ONEDRIVE_VERBOSE=1 kids-tada-storage-onedrive-child1
```

It prints a long link. Open it in a browser **signed in as the child's Microsoft account**, and
accept. What to expect:

- A consent screen asks for **read and write access to that OneDrive** (`Files.ReadWrite`,
  `Files.ReadWrite.All`, `Sites.ReadWrite.All`, `offline_access`). That is what a sync client needs.
  The application ID in the link (`d50ca740-…`) is the client's documented default, and it sends you
  back to Microsoft's own `login.microsoftonline.com` — the code never goes to a third party.
  You can withdraw the access later (below).
- Microsoft may show a **warning screen** first; continue past it if the address bar is still a
  Microsoft address.
- The **last page looks blank or wrong. That is normal.** Click the address bar, select all and
  **copy the whole address** (it begins `https://login.microsoftonline.com/common/oauth2/nativeclient?code=`)
  and paste it at the `Paste redirect URI here:` prompt.

> **Never paste that address anywhere else** — not a chat, not a file. It holds a one-time sign-in
> code. Pasted into the prompt it is used up; anywhere else it is a loose credential.

The course folders and files now appear in `/volume1/scans/First Last/`. Check:

```bash
ls -ln "/volume1/scans/First Last" | head
```

The folders should be owned by your ids and show `drwxrwxr-x`.

## 6. Preview the two-way sync — nothing changes

```bash
sudo docker compose run --rm -e ONEDRIVE_SYNC_ONCE=1 -e ONEDRIVE_DRYRUN=1 -e ONEDRIVE_VERBOSE=1 kids-tada-storage-onedrive-child1
```

This only reports what it *would* do. **Read it, because it is the last chance to stop:**

- **Every file "has not changed", and no uploading or deleting: perfect.**
- If the child's NAS folder already held files OneDrive does not (scans classify filed earlier,
  say), they are listed as uploads. That is expected — they will appear in OneDrive. Make sure that is
  what you want before going on.
- **Anything about *deleting* that you do not understand: stop and ask** before step 7.

**The wording is alarming, and it is only the plan.** The preview prints the same sentences a real
run does — *creating remote directory*, *Successfully created the remote directory*, *Uploading new
file … done* — but it performs none of it. A real example (folder names changed):

```
New directories to create on Microsoft OneDrive: 2
…/2026-2027-quatrieme/Autre         … Successfully created the remote directory
…/2026-2027-quatrieme/Administratif … Successfully created the remote directory
New items to upload to Microsoft OneDrive: 3
Total New Data to Upload:        5 MB
Uploading new file: …/Autre/2026-09-20_12-09-11.pdf ... done
Uploading new file: …/Autre/2026-09-20_19-45-03.pdf ... done
Uploading new file: …/Administratif/2026-09-20_19-53-31.pdf ... done
```

The lines *New directories to create* and *New items to upload* are the summary to read. To be sure
nothing was actually done, look at the child's OneDrive in a browser: the new folders must **not** be
there yet, and the count in *Adding N OneDrive items … from the OneDrive 'root' Folder* at the end of
the output is the same as before the preview.

## 7. Start it

```bash
sudo docker compose up -d
```

The sync client now runs continuously and restarts with the NAS. Follow it with:

```bash
sudo docker logs -f --tail 20 kids-tada-storage-onedrive-child1
```

Open **Admin → Documents → 🗂️ Fichiers**. The list starts empty: the watcher first **records what is
already there without announcing it**, waiting until the folder has stopped changing, so 300 files
that just finished downloading do not all show up as "new". After that, each file that appears,
changes or disappears is listed within about a minute, once it has stopped changing.

## What is verified, and what to check yourself

Tested on a real NAS with a personal account (see the ADR's spike results): the sign-in over SSH and
its persistence, the folder layout, the permissions, the dry run, and uploading a file from the NAS.
The first real deployment then confirmed, with real files, that the course folders land **directly**
in the child's folder, owned by your ids and `775`, and that the preview plans additions only.
**Not yet confirmed on real data** — each takes a minute with a throwaway file named `zz-test.txt`
in one course folder, and **only that file**. (Test files left over from an earlier trial are ideal
for the delete check: nothing depends on them.)

| Check | How | You should see |
|---|---|---|
| OneDrive → NAS | Upload `zz-test.txt` to a course folder in the OneDrive website | It appears in the NAS folder within a few minutes |
| A rename | `sudo mv` it to another course folder on the NAS | In OneDrive it is **moved**, not left behind in the old folder |
| Deleting, and recovery | Delete it on the NAS | It disappears from OneDrive **and is in the OneDrive recycle bin** |
| Live sync | Watch `docker logs` while you add a file over SMB from a PC | It is noticed within about a minute |

If the rename or the recycle bin does not behave as described, tell me before you rely on the sync
for anything important.

## Recovering a file

Something deleted on the child's computer is gone from the NAS a little later. To get it back, use
**OneDrive's recycle bin** on the web (onedrive.live.com → Recycle bin) or the file's **version
history** for an overwritten one. This is the only recovery there is: kids-tada keeps no copies.

## Each school year

The school folder changes name every September. Update `STORAGE_CHILD1_REMOTE` (the new OneDrive
folder) and the skeleton folder in step 3, then `sudo docker compose up -d`. If classify is filing
into course folders ([Enable scanning](enable-scanning.md#filing-into-your-own-course-folders-optional)),
review the folder matching in Admin once, in September.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `docker compose` stops with `set STORAGE_… in .env` | A required value is missing: it is refusing to start rather than sync too much. Add it |
| `no such service: kids-tada-storage-onedrive-child1` | `COMPOSE_FILE` is not in effect. Add `COMPOSE_FILE=compose.yml:compose.storage.yml` to `.env` and re-run the check in step 2 |
| `WARN volume "kids-tada-…-data" already exists but was not created by Docker Compose` | A notice, not an error. The volume was created earlier (by the migration script or a helper command) and Compose reuses it as it is |
| The preview says *Successfully created the remote directory* or *Uploading … done* | It is the **plan**: the preview does none of it. See step 6 for how to be sure |
| `Cannot open file /onedrive/conf/config in mode 'w' (Permission denied)` | The config file is owned by root (step 4 without the `chown`). Fix: `sudo docker run --rm -v kids-tada-storage-onedrive-child1-data:/conf alpine sh -c 'chown -R 1029:100 /conf'` with your ids, then run the sign-in again |
| `ROOT level privileges prohibited` | The ids are `0`, or a folder is owned by root. Use your DSM ids and `chown` the folders (step 3) |
| Asked to sign in again after a restart | The sign-in volume was lost or renamed. Repeat step 5 |
| `Failed to upload` for one file | Check it is readable: `ls -ln` — a file only its owner can read (`600`, other owner) cannot be uploaded. Scans are `664` and fine |
| Nothing in Admin, or « Aucun dossier d'enfant trouvé » | The NAS folder name must equal the child's display name on the kiosk, under the share the watcher mounts (`STORAGE_SHARE_PATH`) |
| The card is missing from Admin | The `kids-tada-storage` container is not running (`storage` not in `COMPOSE_PROFILES`), or port 8003 is not reachable from your browser |
| A folder has thousands of files and Admin says so | Only the first `STORAGE_MAX_FILES` (20 000) are followed; point it at the school folder, not a whole library |
| A stray empty folder appeared in the child's OneDrive | `STORAGE_CHILD1_REMOTE` was mistyped: with a folder set, the client **creates it online if it cannot find it**. Fix the value and delete the empty folder in OneDrive |
| An editor's temporary file shows up | Add its pattern to `STORAGE_IGNORE` (comma-separated; this replaces the defaults, which already skip lock, temp, hidden and Synology files) |

## Turning it off

```bash
sudo docker compose stop kids-tada-storage-onedrive-child1 kids-tada-storage
```

then remove `storage` from `COMPOSE_PROFILES` (and `compose.storage.yml` from `COMPOSE_FILE`). The
files stay where they are. To forget the sign-in, `sudo docker volume rm kids-tada-storage-onedrive-child1-data`,
and to withdraw the app's access completely go to account.microsoft.com → Privacy → Apps and
services.

## Updating the sync client

It is pinned by digest in `compose.storage.yml` and is deliberately **not** updated by Watchtower:
an unattended update of something that can delete files is not wanted. To update, read the
[release notes](https://github.com/abraunegg/onedrive/releases), then replace the digest with the one
from `docker pull driveone/onedrive:latest` and run `sudo docker compose up -d`.
