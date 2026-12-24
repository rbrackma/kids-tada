# Spike runbook: Microsoft Family Safety (ADR-0066)

Checks, on a real family, that Microsoft behaves as
[ADR-0066](../adr/0066-microsoft-family-safety-and-combined-rewards.md) assumes. About 20 minutes.

**You need:** this computer, the **parent's** Microsoft account, and the child's Windows PC for steps 5
and 6. Run every command in PowerShell, from the repository's folder.

**With several children**, add the child's number at the end of a command, e.g. `settings 2`. Step 2 shows
the numbers. With one child, leave it out.

## 1. Sign in as the parent

1. Start the module, and leave this window open:

   ```powershell
   modules/familysafety/.venv/Scripts/python -m uvicorn app.main:app --app-dir modules/familysafety --port 8008 --env-file modules/familysafety/dev.env
   ```

2. Open <http://localhost:8008/admin/login> in a browser.
3. Click **Ouvrir la page de Microsoft** and sign in with the **parent's** account.
4. You land on a **blank page**. That is normal. Click in the browser's address bar and copy the **whole
   address** (Ctrl+A, Ctrl+C).
5. Back on the Kids-TaDa page, paste it and click **Connecter**. It must say **Connecté !**
6. In the module's window, press **Ctrl+C** to stop it.

If it refuses the address, start again at 3: each address works only once.

## 2. Is it the right family? (changes nothing)

```powershell
modules/familysafety/.venv/Scripts/python scripts/familysafety_spike.py family
```

**Good:** your children are listed, each with a number.

## 3. Are the limits right? (changes nothing)

```powershell
modules/familysafety/.venv/Scripts/python scripts/familysafety_spike.py settings
```

**Good:** the 7 days match *Screen time → Windows* in the Family Safety app, and the time used today is close.
If it says there is no Windows schedule, check whether the app uses **one limit for all devices**.

## 4. Does the sign-in renew itself? (changes no limit)

Run it **twice**:

```powershell
modules/familysafety/.venv/Scripts/python scripts/familysafety_spike.py refresh
```

**Good:** "Renewed" both times.

## 5. Add 5 minutes to today's limit

This **changes the child's real limit**, then puts it back.

```powershell
modules/familysafety/.venv/Scripts/python scripts/familysafety_spike.py daily-test
```

1. It says **WORKS** or **DID NOT APPLY**, then waits.
2. Look at the Family Safety app: is today's limit 5 minutes higher?
3. If the child's PC was locked because the time was used up: did it open? After how long?
4. Press **Enter** to put the limit back.

## 6. Open Windows for 5 minutes

This **really opens the child's PC**, for 5 minutes. It ends by itself.

```powershell
modules/familysafety/.venv/Scripts/python scripts/familysafety_spike.py window-test
```

1. Does a PC whose time is used up open?
2. While it is open, does **Steam** start, or does Windows ask for permission?

To end it early:

```powershell
modules/familysafety/.venv/Scripts/python scripts/familysafety_spike.py window-test --close
```

## 7. Afterwards

Put the answers in a "Spike results" section of the ADR, choose `FAMILYSAFETY_GRANT_METHOD` from them, and
change its status to Accepted.

**On the NAS, sign in again** on its own page. Never copy the sign-in file there: Microsoft changes its key at
each renewal, so two copies would break each other.

## Limits per app (ADR-0082, step 3): run on 2026-12-24

**Goal:** see whether Microsoft's activity report has every app with a limit, and what a limit looks like in it, for
Windows, Xbox and phones. `scripts/familysafety_apps_check.py` only reads, and refuses any other request.

On the NAS, in the deployment directory. No rebuild is needed: it uses the running module and its sign-in.

```
sudo docker exec -i kids-tada-familysafety python - < scripts/familysafety_apps_check.py
```

What it prints has no names in it. To compare with the Family Safety app, add `--names` after the `-`; keep that output
to yourself.

**Result:** the same Windows apps over one day and over six, used or not, each with its rule; a blocked one says `BlockedAlways`. A limit is an
`allowance` for each weekday. Nothing for Xbox; phones are refused (HTTP 400). Reading is enough to show the list in Admin. Still to compare with the app:

- [ ] Every app with a limit in the Family Safety app is marked `limit/rule`.
- [ ] An app with a limit that wasn't used in the last days is there too.
- [ ] The minutes of a rule match the app (`allowance`, in milliseconds).
