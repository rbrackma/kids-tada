# NAS spike: two-way OneDrive sync (ADR-0038)

> **Status: run on 2026-09-21 (steps 0–5a).** The results — what passed, what was found and what is
> still to confirm — are in [ADR-0038](../adr/0038-external-storage-module.md#spike-results-2026-09-21).
> This runbook is kept as the procedure to repeat, for instance for a second child or a new NAS.

**Goal:** prove on the real NAS, with the real account, the things ADR-0038 could not settle on
paper — before any `modules/storage` code is written. Nothing here changes kids-tada itself.

**How long:** about 45 minutes, most of it waiting for syncs. **Where:** SSH to the NAS
(`ssh nas`), plus a browser signed in to the **child's** Microsoft account for one step.

**How the risk is kept small.** The steps are ordered so that nothing can upload or delete
anything on OneDrive until step 5, and steps 1–4 work in a **scratch folder**, never in
`/volume1/scans`. From step 5 on, only files whose names start with `zz-spike-` are ever created,
renamed or deleted. **Do not delete anything else during the spike.**

> **Never paste the sign-in URL you get back in step 1 into a chat or a file.** It contains a
> one-time authorisation code. Paste it only into the container's own prompt.

## Fill these in once

```bash
CHILD=child1                                   # the child's id, as in .env
CHILD_NAME="First Last"                         # display name = the child's folder under /volume1/scans
REMOTE="school-folder/2026-2027-quatrieme"   # the OneDrive folder, from the root, no leading /
SPIKE=/volume1/onedrive-spike                  # a scratch folder for steps 1-4
OD_UID=1029          # from step 0: SCAN_OUTPUT_UID (or the owner of /volume1/scans)
OD_GID=100          # from step 0: SCAN_OUTPUT_GID
```

The variables live only in your shell: re-enter them if the SSH session drops.

## 0. Look first (read-only)

```bash
id
sudo docker version --format 'docker server {{.Server.Version}}'
ls -ldn /volume1/scans "/volume1/scans/$CHILD_NAME" 2>&1
grep -E '^(SCAN_SHARE_PATH|SCAN_OUTPUT_UID|SCAN_OUTPUT_GID|COMPOSE_PROFILES|CLASSIFY_COURSE_FOLDERS)=' /volume1/docker/kids-tada/.env
df -h /volume1 | tail -1
```

Set `OD_UID`/`OD_GID` to `SCAN_OUTPUT_UID`/`SCAN_OUTPUT_GID`. If they are empty, use the numeric
owner shown by `ls -ldn` for `/volume1/scans`. **They must not be 0 (root)**: the client refuses to
run on a folder owned by root.

## 1. Sign in, and download only, into the scratch folder

Nothing can be uploaded or deleted remotely in this mode, and it never touches `/volume1/scans`.

```bash
mkdir -p "$SPIKE/data-$CHILD"
sudo chown "$OD_UID:$OD_GID" "$SPIKE" "$SPIKE/data-$CHILD"
sudo docker volume create "onedrive_conf_spike_$CHILD"

sudo docker run -it --rm --name "onedrive-spike-$CHILD" \
  -v "onedrive_conf_spike_$CHILD:/onedrive/conf" \
  -v "$SPIKE/data-$CHILD:/onedrive/data" \
  -e ONEDRIVE_UID="$OD_UID" -e ONEDRIVE_GID="$OD_GID" \
  -e ONEDRIVE_DOWNLOADONLY=1 -e ONEDRIVE_SYNC_ONCE=1 -e ONEDRIVE_VERBOSE=1 \
  -e ONEDRIVE_SINGLE_DIRECTORY="$REMOTE" \
  driveone/onedrive:latest
```

It prints a link. Open it in a browser **signed in as the child's Microsoft account**. Microsoft
shows a consent screen (the client asks for read/write access to that OneDrive — expected; you can
withdraw it later at account.microsoft.com → Privacy → Apps and services). After accepting, the
browser lands on a **blank page**: copy that page's full address and paste it at the container's
prompt.

**Check**

```bash
find "$SPIKE/data-$CHILD" -maxdepth 5 -type d | head -30
ls -ln "$SPIKE/data-$CHILD/$REMOTE" | head
```

- [ ] The link was printed and the paste worked over SSH.
- [ ] The course folders (`maths`, `francais`, …) exist under `…/$REMOTE/`.
- [ ] Their owner is `OD_UID:OD_GID`, not root.
- [ ] **Where did they land?** Write down the exact path under the data folder. It should be the
      remote path from the OneDrive root (`<folder>/2026-2027-quatrieme/`), **without** a
      `Documents/` prefix: `Documents` in a OneDrive web address is the name of the library, which
      *is* the root, not a folder inside it.

## 2. Does the sign-in survive?

Run the same command again, but **without `-it`** — it must not ask you to sign in again.

```bash
sudo docker run --rm --name "onedrive-spike-$CHILD" \
  -v "onedrive_conf_spike_$CHILD:/onedrive/conf" \
  -v "$SPIKE/data-$CHILD:/onedrive/data" \
  -e ONEDRIVE_UID="$OD_UID" -e ONEDRIVE_GID="$OD_GID" \
  -e ONEDRIVE_DOWNLOADONLY=1 -e ONEDRIVE_SYNC_ONCE=1 \
  -e ONEDRIVE_SINGLE_DIRECTORY="$REMOTE" \
  driveone/onedrive:latest
```

- [ ] No new sign-in prompt; it finishes cleanly ("nothing to download" or similar).

## 3. The layout question — course folders directly under the child's folder

ADR-0038 wants `/volume1/scans/<child>/maths/…`, so that classify (ADR-0039) sees the course
folders as the child's own. The client keeps the whole remote path instead. The fix under test:
**mount the child's folder at the place the client expects the remote folder**, so the two meet.
Still scratch, still download-only.

**First, relax the file modes.** Found in step 1: the client creates folders `700` and files
`600` (owner-only), which would lock out every other DSM account and any non-root container. The
two settings below apply only to files created *afterwards*, so set them before this download.
Look at the config volume, then add the lines:

```bash
sudo docker run --rm -v "onedrive_conf_spike_$CHILD:/conf" alpine sh -c 'ls -la /conf; echo ---; cat /conf/config 2>/dev/null || echo "(no config file yet)"'
sudo docker run --rm -v "onedrive_conf_spike_$CHILD:/conf" alpine sh -c 'printf "\nsync_dir_permissions = \"775\"\nsync_file_permissions = \"664\"\n" >> /conf/config && tail -5 /conf/config'
```

Then the download itself:

```bash
FLAT="$SPIKE/flat-$CHILD"
mkdir -p "$FLAT" "$SPIKE/data-flat-$CHILD/$REMOTE"
sudo chown -R "$OD_UID:$OD_GID" "$FLAT" "$SPIKE/data-flat-$CHILD"

sudo docker run -it --rm --name "onedrive-spike-flat-$CHILD" \
  -v "onedrive_conf_spike_$CHILD:/onedrive/conf" \
  -v "$SPIKE/data-flat-$CHILD:/onedrive/data" \
  -v "$FLAT:/onedrive/data/$REMOTE" \
  -e ONEDRIVE_UID="$OD_UID" -e ONEDRIVE_GID="$OD_GID" \
  -e ONEDRIVE_DOWNLOADONLY=1 -e ONEDRIVE_SYNC_ONCE=1 -e ONEDRIVE_VERBOSE=1 \
  -e ONEDRIVE_RESYNC=1 -e ONEDRIVE_SINGLE_DIRECTORY="$REMOTE" \
  driveone/onedrive:latest

ls -ln "$FLAT" | head
```

(`ONEDRIVE_RESYNC=1` is needed once, because the client's local view of the tree changed.)

- [ ] The course folders are now **directly** in `$FLAT` (`$FLAT/maths`, `$FLAT/francais`, …).
- [ ] Owned by `OD_UID:OD_GID`, and the folders show `drwxrwxr-x` (775), not `drwx------`.
- [ ] Same files as step 1 (`diff -rq "$SPIKE/data-$CHILD/$REMOTE" "$FLAT"` is empty).

If the mount is refused or the client complains about the path, **stop and send me the output**:
the fallback is a small change to classify, not to this spike.

## 4. Preview two-way (dry run) — nothing is changed

Before any two-way run, see what it *would* do. It should plan nothing.

```bash
sudo docker run --rm --name "onedrive-spike-flat-$CHILD" \
  -v "onedrive_conf_spike_$CHILD:/onedrive/conf" \
  -v "$SPIKE/data-flat-$CHILD:/onedrive/data" \
  -v "$FLAT:/onedrive/data/$REMOTE" \
  -e ONEDRIVE_UID="$OD_UID" -e ONEDRIVE_GID="$OD_GID" \
  -e ONEDRIVE_SYNC_ONCE=1 -e ONEDRIVE_DRYRUN=1 -e ONEDRIVE_VERBOSE=1 \
  -e ONEDRIVE_SINGLE_DIRECTORY="$REMOTE" \
  driveone/onedrive:latest 2>&1 | tail -40
```

- [ ] It reports **no uploads and no deletions**. **If it plans to delete or upload anything, stop
      here and send me the output** — do not continue to step 5.

## 5. Two-way, with test files only

From here the client may write to OneDrive. Only `zz-spike-*` files are touched.

**Check the folder name first.** With a folder set, the client *creates it online if it cannot find
it*, so a typo in `REMOTE` would make a stray empty folder in the child's OneDrive instead of an
error. Run `echo "$REMOTE"` and compare it, character by character, with the path you see in
OneDrive. (Steps 1–4 could not do this: they are download-only.)

Define a helper:

```bash
twoway() {
  sudo docker run --rm --name "onedrive-spike-flat-$CHILD" \
    -v "onedrive_conf_spike_$CHILD:/onedrive/conf" \
    -v "$SPIKE/data-flat-$CHILD:/onedrive/data" \
    -v "$FLAT:/onedrive/data/$REMOTE" \
    -e ONEDRIVE_UID="$OD_UID" -e ONEDRIVE_GID="$OD_GID" \
    -e ONEDRIVE_SYNC_ONCE=1 -e ONEDRIVE_VERBOSE=1 \
    -e ONEDRIVE_SINGLE_DIRECTORY="$REMOTE" \
    driveone/onedrive:latest 2>&1 | tail -25
}
```

**5a. NAS → OneDrive.** Make a file the way the scanner does: root-owned, **mode 664** (the
scan module sets 664 on every PDF). Do not skip the `chmod`: root's default here is `600`, which
the sync client (a different user) cannot read, so the upload fails — this was hit in the first run
of this spike and is an artefact of the test file, not of the real scans.

```bash
sudo sh -c "echo nas-side > '$FLAT/maths/zz-spike-nas.txt' && chmod 664 '$FLAT/maths/zz-spike-nas.txt'"
ls -ln "$FLAT/maths/zz-spike-nas.txt"
twoway
```

- [ ] `zz-spike-nas.txt` appears in the child's OneDrive, in `maths` (check in the browser).

**5b. OneDrive → NAS.** In the OneDrive web page, create a text file `zz-spike-web.txt` in `maths`.

```bash
twoway
ls -ln "$FLAT/maths" | grep zz-spike
```

- [ ] `zz-spike-web.txt` is now on the NAS, owned by `OD_UID:OD_GID`.

**5c. A rename — what classify does when a child accepts a scan.** Classify moves a file into a
course folder with a rename. Do the same:

```bash
sudo mv "$FLAT/maths/zz-spike-nas.txt" "$FLAT/francais/zz-spike-nas.txt"
twoway
```

- [ ] In OneDrive the file is now in `francais` and **no longer in `maths`** (moved, not duplicated).

**5d. Deleting propagates, and OneDrive can undo it.** Delete only the two test files:

```bash
sudo rm "$FLAT/francais/zz-spike-nas.txt" "$FLAT/maths/zz-spike-web.txt"
twoway
```

- [ ] Both are gone from OneDrive, and **both are in OneDrive's recycle bin** (browser → Recycle
      bin). This is the recovery ADR-0038 relies on, so it matters that it works.

**5e. A case collision (the reason for ADR-0039).**

```bash
sudo sh -c "mkdir '$FLAT/Maths' && chown $OD_UID:$OD_GID '$FLAT/Maths'"
twoway
```

- [ ] Write down what happened (an error? a renamed `Maths-…` folder? silently merged with `maths`?).
- [ ] Then remove it: `sudo rmdir "$FLAT/Maths"` (it is empty; if it was renamed, remove that empty
      folder instead) and run `twoway` once more.

## 6. Live mode (what would really run)

Continuous sync with a restart policy, watching the folder as changes happen:

```bash
sudo docker run -d --restart unless-stopped --name "onedrive-spike-live-$CHILD" \
  -v "onedrive_conf_spike_$CHILD:/onedrive/conf" \
  -v "$SPIKE/data-flat-$CHILD:/onedrive/data" \
  -v "$FLAT:/onedrive/data/$REMOTE" \
  -e ONEDRIVE_UID="$OD_UID" -e ONEDRIVE_GID="$OD_GID" \
  -e ONEDRIVE_VERBOSE=1 -e ONEDRIVE_SINGLE_DIRECTORY="$REMOTE" \
  driveone/onedrive:latest

sudo docker logs -f --tail 20 "onedrive-spike-live-$CHILD"    # Ctrl-C to stop watching
```

While watching, in another SSH session: `sudo sh -c "echo live > '$FLAT/maths/zz-spike-live.txt'"`.

- [ ] It notices the new file **within about a minute** (inotify works on the Synology volume), or
      only at its next poll (note the interval it logs).
- [ ] From a Windows PC, drop a file into the share's `maths` folder over SMB: it syncs too, and
      you can rename and delete it from Windows.
- [ ] `sudo docker restart "onedrive-spike-live-$CHILD"` does not ask you to sign in again.
- [ ] `sudo docker stats --no-stream "onedrive-spike-live-$CHILD"` — note memory and CPU when idle.

Then delete `zz-spike-live.txt` (and any other `zz-spike-*`).

## 7. Clean up

```bash
sudo docker rm -f "onedrive-spike-live-$CHILD"
sudo docker volume rm "onedrive_conf_spike_$CHILD"       # forgets the sign-in
sudo docker image inspect driveone/onedrive:latest --format '{{index .RepoDigests 0}}'   # note this
# Only when everything you want from the scratch folders is recorded:
#   sudo rm -rf "$SPIKE"
```

To withdraw the app's access completely: account.microsoft.com → Privacy → Apps and services.

## What to send back

1. The output of step 0 (it contains nothing secret).
2. For each `- [ ]` above: ✅ / ❌, and for any ❌ the last ~20 lines of the output.
3. From step 1: the exact path where the course folders landed. From step 5e: what happened.
4. From step 6: the idle memory/CPU line and the digest from step 7.

Do **not** send the sign-in link or the pasted address.

## What each result decides

| Result | Decides |
|---|---|
| 1 sign-in works headless over SSH | the how-to can be written as is |
| 2 no re-prompt | token persistence — no extra volume tricks needed |
| 3 flat layout works | ADR-0038 §4 stands unchanged; if not, classify gets a configurable course root |
| 4 dry run plans nothing | safe to go two-way on a first sync |
| 5c rename moves, not duplicates | the shared layout (a kiosk "accept" reaches OneDrive) works |
| 5d recycle bin holds the deletes | "recovery is OneDrive's" is really true |
| 5e case collision | how bad the `Maths`/`maths` risk is (ADR-0039 already avoids creating it) |
| 6 inotify / idle cost | polling interval, and whether the NAS can carry one engine per child |
