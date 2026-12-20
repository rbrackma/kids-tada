# Enable scanning

Scanning is **optional** and off by default. Switching it on runs one extra container that
watches a ScanSnap iX500 plugged into the NAS: **press the scanner's button, and a
searchable PDF appears in a NAS folder.** Nothing in the kiosk or Admin changes — this
module has nothing to do with chores or homework.

Related reading:

- [ADR-0030](../adr/0030-scan-to-nas-module.md) — why it works this way, and what has and has not been verified
- [Deploy on Synology NAS](deploy-on-synology-nas.md) — the deployment this plugs into (SSH, `sudo docker`, `.env`)

---

## Before you start

| | |
|---|---|
| A ScanSnap iX500 | Other ScanSnap models may work through the same SANE driver; only the iX500 has been tried |
| A free USB port on the NAS | The scanner must be **cabled** to the NAS. Its Wi-Fi cannot be used for this |
| An x86 Synology on DSM 7.2+ | With Container Manager, as in the deploy guide. The published image is `linux/amd64` only |
| SSH and `sudo` | As in [step 0 of the deploy guide](deploy-on-synology-nas.md#0-ssh-account-and-docker-access-once-before-step-1) |

> **The iX500 has no power switch.** It turns itself on when you open the paper cover and
> off when you close it. While it is off it is not on the USB bus at all, so the module
> simply waits — that is normal, not an error.

---

## 1. Check the NAS can see the scanner

Plug the scanner into the NAS, **open its cover** so it powers on, then over SSH:

```bash
sudo docker run --rm --privileged -v /dev/bus/usb:/dev/bus/usb debian:12-slim bash -c "apt-get update -qq && apt-get install -y -qq sane-utils usbutils >/dev/null && lsusb && scanimage -L"
```

You want a `Fujitsu ... ScanSnap iX500` line from `lsusb` and then
`device 'fujitsu:ScanSnap iX500:…' is a FUJITSU ScanSnap iX500 scanner` from `scanimage -L`.

| You see | Meaning |
|---|---|
| Both lines | Good — carry on |
| `lsusb` lists it but `scanimage -L` prints nothing | A driver or permissions problem; run the command with `--privileged` exactly as above |
| `lsusb` does not list it | Cover closed (scanner off), bad cable, or try another USB port |

## 2. Create the folder the PDFs land in

Easiest is in DSM: **Control Panel → Shared Folder → Create**, named `scans`. That gives you
`/volume1/scans` *and* makes it browsable from your PC over the network.

> **Docker on Synology will not create it for you.** If the folder does not exist, the
> container fails to start with `Bind mount failed: '…' does not exist`. Create it first
> (`sudo mkdir -p /volume1/scans` also works, but then it is not a DSM shared folder and
> your PC cannot browse it).

## 3. Configure `.env`

In the deployment directory's `.env` (see [`.env.example`](../../.env.example) for the full
list):

```bash
# Creates the scanner container (kids-tada-scanner-scansnap) when you run `docker compose up -d`
COMPOSE_PROFILES=scan

# Only if your folder is not /volume1/scans
SCAN_SHARE_PATH=/volume1/scans

# Who owns the PDFs — see below
SCAN_OUTPUT_UID=1026
SCAN_OUTPUT_GID=100
```

**Set the owner.** Left unset, PDFs are owned by `root`, and your own DSM account may then
be unable to rename or delete them from the network share. Over SSH, `id your-dsm-user`
prints your `uid` and `gid`.

## 4. Start it

```bash
cd /volume1/docker/kids-tada
sudo docker compose pull
sudo docker compose up -d
sudo docker compose logs -f kids-tada-scanner-scansnap
```

Because of `COMPOSE_PROFILES=scan`, ordinary `docker compose` commands include the scanner
from now on. Watchtower keeps it updated like the other services.

> **Not published to GHCR yet?** Build it on the NAS instead, as in the deploy guide's
> [Build from Source](deploy-on-synology-nas.md#build-from-source-advanced) section:
> `sudo docker compose --profile scan up -d --build kids-tada-scanner-scansnap`. The first build downloads a few
> hundred MB (Tesseract and Ghostscript for OCR).

The log should show something like:

```
kids-tada scan module <version>
Watching for the scan button (source=ADF Duplex, mode=Color, 300 dpi, blank-skip=True, ocr=on (fra+eng)) -> /scans
```

**No SSH needed afterwards:** Admin → Modules shows the scanner's card. It says whether the
ScanSnap is on ("Scanner allumé, prêt") or off ("éteint": normal while its cover is closed),
whether a scan is running, and how the last one went, with a ⚠️ if it failed.

## 5. First scan — checklist

This is the part worth watching once, because it exercises everything at once.

1. **Open the scanner's cover.** Within a few seconds the log shows `Scanner connected: fujitsu:ScanSnap iX500:…`, and Admin's scanner card says *Scanner allumé, prêt* at its next refresh.
2. Load a sheet (or a few) in the feeder and **press the button**. The log shows `Scan button pressed; scanning`, then, after the pages and OCR finish, `Saved /scans/2026-…pdf (2 pages, 1 blank skipped)`.
3. Open the PDF from the network share. Check that: the **page order** is right, a **single-sided sheet's blank back is gone**, the **text is selectable** (try searching for a word), and you can **rename and delete it** from your PC.
4. Close the cover, wait, reopen it, and scan again — this proves the scanner is picked up again after powering off.

If any of those is wrong, see the table below.

---

## Settings

All optional. Set them in `.env`; an unset value uses the default shown.

| Setting | Default | What it does |
|---|---|---|
| `SCAN_SHARE_PATH` | `/volume1/scans` | The NAS folder the PDFs are written to |
| `SCAN_OUTPUT_UID` / `SCAN_OUTPUT_GID` | *(root)* | Owner of the PDFs |
| `SCAN_SOURCE` | `ADF Duplex` | `ADF Front`, `ADF Back` or `ADF Duplex` (both sides of every sheet) |
| `SCAN_MODE` | `Color` | `Color`, `Gray`, `Lineart` or `Halftone` |
| `SCAN_RESOLUTION` | `300` | dpi. `200` makes smaller files and faster scans; small print prefers `300` |
| `SCAN_SKIP_BLANK_PAGES` | `true` | Drop pages that are just the blank back of a single-sided sheet |
| `SCAN_BLANK_PAGE_THRESHOLD` | `0.0005` | A page with less ink than this fraction of its area counts as blank. Raise it if sparse pages are being dropped; lower it if blank backs survive |
| `SCAN_OCR` | `true` | Add a searchable text layer |
| `SCAN_OCR_LANGUAGES` | `fra+eng` | Tesseract language codes joined with `+`. The image includes `eng`, `fra` and `deu` |
| `SCAN_DEVICE` | *(first found)* | Pin one scanner. Rarely needed |

Files are named by the time of the scan: `2026-09-20_09-40-00.pdf`. Two scans in the same
second get `-2` on the second.

### Another OCR language

Add its Debian package (`tesseract-ocr-<code>`, e.g. `tesseract-ocr-ita`) to the `apt-get
install` list in [`modules/scan/Dockerfile`](../../modules/scan/Dockerfile), rebuild, and
name the code in `SCAN_OCR_LANGUAGES` (e.g. `ita+eng`).

---

## Sorting the scans (optional)

A second container, `kids-tada-scanner-classifier`, can look at each new PDF and propose **which child and which
subject** it belongs to; when a child accepts on the kiosk, the PDF is moved to
`<child>/<subject>/` inside the same folder. See
[ADR-0032](../adr/0032-classify-service-and-filing.md) for exactly what it may and may not do.

**Turn it on.** Two settings in `.env`, because two containers are involved — one starts the
classifier, the other tells the backend where to find it so the kiosk can show its proposals.
Keep `scan` in the profiles:

```bash
COMPOSE_PROFILES=scan,classify
DOCUMENTS_PROVIDER_URL=http://kids-tada-scanner-classifier:8002
```

(Compose replaces that URL with the classifier's real in-network address, so what matters is
that it is **non-empty** — a value written before the containers were renamed, like
`http://classify:8002`, keeps working. Leave it empty to keep the feature off.)

```bash
sudo docker compose up -d
sudo docker compose logs -f kids-tada-scanner-classifier
```

It reads the same folder as the scanner and asks the backend for the children's names, so
nothing else needs configuring. Within a minute of a scan being saved,
**"📄 Document à ranger" appears in that child's column on the kiosk**, below the timetable
and homework. The child taps **Ranger dans …** to file it under the proposed subject, or
**Ce n'est pas ça** to pick another; the PDF then moves to `<child name>/<subject>/` in the
scans share. A document with no child's name in it is shown to nobody — see below.

> **A tap cannot be undone from the kiosk.** Until the Admin screen arrives, a document filed
> under the wrong subject has to be moved by hand on the share. Nothing a child does can
> delete a file.

**Look at what it proposes** — useful when a document is not showing up on the kiosk, and the only way to see documents no child was found for. Run it after scanning a document with a child's name on it:

```bash
sudo docker exec kids-tada-scanner-classifier python -c "import urllib.request,json; print(json.dumps(json.load(urllib.request.urlopen('http://localhost:8002/documents?detail=true')), ensure_ascii=False, indent=2))"
```

Each document shows the `child_id` it was assigned to (or `null`), the proposed subject,
the runners-up, and `reasons` — the words that led there. A document with no child in it
is left unassigned on purpose; it is never guessed.

**File one by hand, as the kiosk does** (replace the id with one from the output above, and use that
document's `child_id`):

```bash
sudo docker exec kids-tada-scanner-classifier python -c "import urllib.request,json; r=urllib.request.Request('http://localhost:8002/documents/DOCUMENT_ID/file', data=json.dumps({'child_id':'child1','subject':'Mathématiques'}).encode(), headers={'content-type':'application/json'}); print(urllib.request.urlopen(r).read().decode())"
```

The PDF moves to `<child name>/<subject>/` in the scans share. **Check in Windows** that you
can open, rename and delete both the file and the new folders — if you cannot, set
`SCAN_OUTPUT_UID` and `SCAN_OUTPUT_GID` ([step 3](#3-configure-env)); the classifier uses the
same two settings for the folders it creates.

## Tuning the rules in Admin

The classifier's built-in word lists are a starting point and will be wrong for some of your
documents. **Admin → onglet Scans → 🗂️ Classement des scans** is where you correct that, and see the result.
It needs the `kids-tada-scanner-classifier` container running (see above); Admin talks to it directly on port 8002,
so that port must be reachable from the browser you use for Admin.

**Prénoms et surnoms.** A document goes to a child when their name is on it. The name shown on
the kiosk is recognised already; add nicknames, or the full name (« Lina Martin ») to tell
two children apart. This is the fix for a scan that shows up as **Enfant inconnu**.

**Mots par matière.** Pick a subject. *Mots forts* (the subject's own name, worth three) and
*Mots-clés* (typical vocabulary, worth one) are shown as chips:

| Chip | What it is | What × does |
|---|---|---|
| Grey | A built-in word | Strikes it through — it stops counting, and clicking it brings it back |
| Blue | A word you added | Deletes it |

Type in the field to add a word or phrase. **↺ Défaut** puts a subject back as it was. *Nouvelle
matière* creates a subject of your own; it becomes a folder and appears in the list offered to
children (before « Autre »). « Autre » itself is reserved, and a subject name cannot contain
characters that are not allowed in a folder name.

**Derniers documents.** Each recent scan with what was decided — its status, child, subject and
how sure — and, when you open it, the exact words that led there. A document that was filed
shows what the child chose next to what was proposed, so a *corrected* one stands out.

**Saving applies immediately** to the documents still waiting (« 5 document(s) en attente
revu(s), 1 modifié(s) »); documents already filed are never touched. **🔄 Reclasser** repeats
that on demand.

A typical session: a scan of a soup recipe is filed as Mathématiques because it says « volume ».
Open it under *Derniers documents* to see that "volume" is what triggered it, remove that word
from Mathématiques, and watch it become *Matière inconnue* — and disappear from the child's
kiosk, since it has nothing to propose.

## What the kiosk shows: hints, colours, and a coin

Three things make a waiting scan easier to recognise and worth doing
([ADR-0041](../adr/0041-scan-hints-course-colours-and-filing-coins.md)). None needs any setting,
except turning the coin off.

- **A hint of what it is about.** Under the scan's date the card says *Ça parle de équation ·
  triangle · aire*: up to three words from the subject's own vocabulary that were found in the text.
  They are **only words from the classifier's word lists — never a line of the page** — and there are
  **none for paperwork** (`Bulletins`, `Administratif`), so nothing private can reach the wall screen.
  A scan that was already waiting when you upgraded has no hint until it is classified again.
- **The school's colours.** A folder wears the colour its subject has in the school's system — the same
  one as in homework, the timetable and grades — as a dot on the button and a stripe down the card.
  The colour comes from the homework, lessons and grades the kiosk is showing **right now**, so a
  subject with none of those today stays grey. With the homework module off, every folder is grey; that
  is normal. To make sure a folder counts as the subject you mean, map it under **Dossiers par matière**
  in Admin.
- **A coin for filing.** A child earns **one coin** for each scan they file into a **school course**.
  There is **no coin** for `Autre`, `Administratif`, `Bulletins` or a folder no subject maps to; **none
  for deleting** a scan; and **none for anything done in Admin**. It is paid once per document.

  ```ini
  # .env — optional. Default 1; 0 stops paying for scans.
  DOCUMENT_FILING_COINS=1
  ```

  Nothing checks that the folder was the *right* one, so a wrong filing still pays. Do not rely on this to
  reward careful filing; a parent can take a coin back with the manual adjustment in Admin.

## Deleting a scan

A bad scan — a blank page, the wrong paper, the same sheet twice — can be **deleted**, instead of
being filed somewhere just to make it go away. **Deleting never erases on the spot.** The PDF moves
to a hidden `.trash` folder at the top of the scans share and stays there for **30 days**, and a
parent can put it back ([ADR-0040](../adr/0040-deleting-scans-a-trash.md)).

- **On the kiosk**, under a waiting document, a small **🗑️ Supprimer ce scan** link. It asks
  *"Supprimer ce scan ?"* with **Oui, supprimer** / **Non**, so a stray tap does nothing. A child can
  only delete **their own, still-waiting** scans; a scan that is already filed cannot be deleted from
  the kiosk.
- **In Admin → onglet Scans → 🗂️ Classement des scans → Derniers documents**, a **🗑️ Supprimer** button sits on every
  *waiting* row. Open a *filed* row for **Supprimer ce document rangé**. A deleted one shows
  **Corbeille**, the day it will be erased for good, and **↩ Restaurer**, which puts it back exactly
  where it came from (a waiting scan to the top of the share, a filed one to its folder). A name that
  is already taken gets `-2`; nothing is overwritten.
- **Deleting a *filed* scan reaches OneDrive** if you have set up the
  [OneDrive sync](enable-storage.md): the file leaves the child's folder, so the sync removes it from
  their OneDrive too — into OneDrive's own recycle bin — while the original waits in this trash. Admin
  says so before you confirm. Restoring puts it back and the sync uploads it again.
- **The trash is never synced or listed.** It sits at the top of the share, outside every child's
  folder.

| Setting | Default | What it does |
|---|---|---|
| `CLASSIFY_TRASH_DAYS` | `30` | Days a deleted scan stays restorable before it is erased for good. `0` keeps it forever. |

To recover something by hand, look in `<scans>/.trash/<date>_<id>/` — the PDF is inside. To free the
space sooner, lower `CLASSIFY_TRASH_DAYS` (the trash is only ever erased by age) or delete a folder in
`.trash` yourself.

## Filing into your own course folders (optional)

By default a document is filed under the classifier's subject names (`Mathématiques`,
`Français`, …). If each child already has a folder per course — for example the school-year
folder a OneDrive sync keeps (`maths`, `francais`, `hist-geo`, …) — turn this on and documents
go **into those folders instead**, and no second set of folders appears next to them
([ADR-0039](../adr/0039-classify-files-into-course-folders.md)):

```
CLASSIFY_COURSE_FOLDERS=true
```

then `docker compose up -d` again. What changes:

- **The choices a child sees are the folders that exist** in `<scans>/<child name>/`, read from
  disk each time, plus « Autre ». Hidden folders, links and `templates` (change it with
  `CLASSIFY_COURSE_IGNORE`) are not offered.
- **The classifier still decides what a document is about**; the folders decide where it goes.
  « Mathématiques » is proposed as `maths`, « Histoire-Géographie » as `hist-geo`, « Anglais » as
  `english`, and so on, worked out from the names.
- **One matching folder → it is proposed. Two (say two German teachers) → nothing is proposed and
  the child taps the right one.** A subject with no folder proposes nothing either. It never guesses
  between folders, and it never creates a course folder — « Autre » is the only one it can add.
- **Correct the matching in Admin → onglet Scans → 🗂️ Classement des scans → Dossiers par matière.** Each subject
  shows the folders it was matched to; pick others, or none. Saving applies to the documents already
  waiting.
- **Each school year the folders change.** Point the folder sync at the new year's folder; the
  matching is suggested afresh, so review it once in September.

The folder must exist before a child can file into it: create it (on the PC or the NAS) and it is
offered at the next look, within seconds.

## Sending the filed scans to the child's OneDrive (optional)

Once scans are being sorted, the same folders can be **kept in step with each child's OneDrive, in
both directions** ([ADR-0038](../adr/0038-external-storage-module.md)). This is the whole route a
paper takes:

```
button  →  PDF at the top of the share  →  classify proposes  →  the child accepts on the kiosk
        →  filed into <child>/<course>/  →  the sync engine  →  the child's OneDrive
```

and what the child saves on their computer travels back down through the same folder. The kiosk
shows nothing extra; parents see what changed in **Admin → onglet Stockage → ☁️ Fichiers récents**.

**What it takes, in this order.** The full walk-through, with every command and what to expect, is
[Enable OneDrive sync](enable-storage.md); in short:

1. **Scanning and sorting already work** (everything above).
2. **The child's school-year folder exists in their OneDrive**, on a *personal* Microsoft account,
   with a sub-folder per course.
3. **Add to `.env`**: `COMPOSE_FILE=compose.yml:compose.storage.yml`, `storage` in
   `COMPOSE_PROFILES`, your DSM ids as `STORAGE_UID/GID` **and the same ids as `SCAN_OUTPUT_UID/GID`**,
   `STORAGE_ENGINE_DIR`, and `STORAGE_CHILD1_REMOTE` (the OneDrive folder). The child's NAS folder is
   read from `CHILD_1_NAME`; you do not repeat it.
4. **Sign in and take a first copy** (download only), **preview** the two-way sync, then start it.
5. **Only then turn on `CLASSIFY_COURSE_FOLDERS=true`** ([above](#filing-into-your-own-course-folders-optional)).
   The course folders must exist before classify can file into them, and they arrive with the first copy.

**Before you switch it on:**

- **Use one account for everything.** `SCAN_OUTPUT_UID/GID` (the scanner and classify) and
  `STORAGE_UID/GID` (the sync engine) should be the same ids, so a file any of them writes can be read
  and replaced by the others. If `SCAN_OUTPUT_UID/GID` were unset, classify would create folders as
  root that the sync engine cannot write into.
- **Only a child's own folder is synced.** A PDF still waiting at the *top* of the share never
  reaches OneDrive; it does once the child accepts it and it is filed. That includes **everything
  classify files for that child, administrative papers included**. To keep scans and OneDrive apart,
  set `STORAGE_SHARE_PATH` to a folder of its own.
- **Folders classify made earlier come along.** Documents filed *before* you turned course folders on
  sit in folders with classify's own names (`Autre`, `Administratif`, `Mathématiques`, …). The first
  two-way sync uploads them as **new folders in the child's OneDrive**. The preview lists them
  (for example *New directories to create: 2* and *New items to upload: 3 — 5 MB*), so you can move
  them somewhere else first if you would rather they did not go up.
- **A delete on one side is a delete on the other.** The NAS folder is not a backup; recovery is
  OneDrive's own recycle bin ([Recovering a file](enable-storage.md#recovering-a-file)).

## Troubleshooting

| Symptom | Fix |
|---|---|
| Nothing is logged after the start-up lines | Normal while the cover is closed — the scanner is off. Open it |
| Container exits at start with `Output folder /scans does not exist` or `Bind mount failed` | The host folder does not exist. [Step 2](#2-create-the-folder-the-pdfs-land-in) |
| `Scanner connected` never appears with the cover open | Re-run the [step 1](#1-check-the-nas-can-see-the-scanner) check. If that works, `sudo docker compose logs kids-tada-scanner-scansnap` for the reason; the container must be `privileged` (it is, in `compose.yml`) |
| Pressing the button does nothing, and the log shows no `Scan button pressed` | The press was missed between two reads. Press and hold it for a second. If it is unreliable, that is the known limitation described in [ADR-0030](../adr/0030-scan-to-nas-module.md#consequences) — please report it |
| `Nothing was scanned — is a document loaded in the feeder?` | The feeder was empty when the button was pressed |
| `Scan did not finish cleanly: … jammed` | A paper jam. The pages scanned before it are still saved; clear the jam and rescan the rest |
| A single-sided page's blank back is kept | Raise `SCAN_BLANK_PAGE_THRESHOLD` (e.g. `0.002`) |
| A nearly-empty page (a signature page, say) is dropped | Lower `SCAN_BLANK_PAGE_THRESHOLD` (e.g. `0.0001`), or set `SCAN_SKIP_BLANK_PAGES=false` |
| `OCR failed` in the log | The PDF was still saved, just without selectable text. The log line has the reason; a wrong `SCAN_OCR_LANGUAGES` code is the usual cause |
| PDFs cannot be renamed or deleted from your PC | They are owned by root — set `SCAN_OUTPUT_UID` / `SCAN_OUTPUT_GID` ([step 3](#3-configure-env)) |
| Admin → Modules shows the scanner red, or with a ⚠️, or `docker compose ps` says `unhealthy` | The ⚠️ line says what happened (a failed scan with its reason, or the module no longer watching the button). Otherwise the module stopped touching `/tmp/scan-heartbeat` or its `/health` doesn't answer: `sudo docker compose logs kids-tada-scanner-scansnap` for the crash, then `sudo docker compose restart kids-tada-scanner-scansnap` |
| Very large batches fail | Each page is ~25 MB raw at 300 dpi until converted; lower `SCAN_RESOLUTION`, or scan in smaller batches |
| A scan does not appear on the kiosk | Check in this order: (1) `DOCUMENTS_PROVIDER_URL` is set (non-empty) in `.env` **and** the backend was restarted (`sudo docker compose up -d`); (2) the `kids-tada-scanner-classifier` container is running; (3) **the child's name is printed on the document** — with no name it is deliberately shown to nobody; look at it with the `docker exec` command in [Sorting the scans](#sorting-the-scans-optional), where `child_id` will be `null`; (4) wait up to a minute, since the kiosk polls once a minute |
| The kiosk shows "Ça n'a pas marché, retape dessus" after filing | The `kids-tada-scanner-classifier` container was unreachable or refused the request; the document is put back on screen, so nothing is lost. Tap again, and if it repeats, `sudo docker compose logs kids-tada-scanner-classifier` |
| Admin says « Module injoignable » under Classement des scans | The `kids-tada-scanner-classifier` container is not running, or port 8002 is not reachable from your browser. `sudo docker compose ps` should list `kids-tada-scanner-classifier`; the section works only while it is up. (Children's kiosks are unaffected — they reach it through the backend.) |

## Turning it off

Remove `COMPOSE_PROFILES=scan` from `.env`, then:

```bash
sudo docker compose rm -sf kids-tada-scanner-scansnap
```

The PDFs already in the folder are untouched.
