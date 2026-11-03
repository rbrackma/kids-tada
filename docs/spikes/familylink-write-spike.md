# Family Link spike: writes (ADR-0046 step 2)

> **Status: questions 1 and 2 run on 2026-11-03.** Results are in
> [ADR-0046](../adr/0046-screen-time-rewards-and-family-link.md#spike-results-step-2). Questions 3
> and 4 are still open — see "What's still open" below. This runbook is kept as the procedure to
> repeat them, or to re-run 1 and 2 after Google changes something.

**Goal:** answer ADR-0046 step 2's four questions against the real family group, before writing
`modules/familylink` (step 3). `scripts/familylink_list.py` (read-only) already answered "can we
list children, devices and apps" in an earlier run; this spike is the two write questions plus the
groundwork for the other two.

**Safety.** Every write this spike makes is paired with a restore in the same run, and the script
prints exactly what it changed. Still, treat every run as live: it changes real settings on a real
child's device. Pick a low-stakes app you can verify by eye (one that already has a limit set, so
there is a known value to restore to).

**Never put real names, child ids, device ids or cookie values in this file, in any script, or in
a commit.** They go in `.env` only (already gitignored) — see `.env.example`'s
"Family Link spike" section for the variable names.

## 0. Get a fresh cookie file

Manually copying cookies from DevTools turned out to be unreliable (easy to miss a cookie, or to
grab the wrong domain's value when the same cookie name exists for `.google.com` and a regional
TLD like `.google.fr`). The reliable way, confirmed this run:

1. Start Edge with remote debugging, into a throwaway profile (never your normal one):
   ```
   & "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --remote-debugging-port=9222 --user-data-dir="$env:TEMP\edge-familylink-debug"
   ```
   If Edge was already running, this flag is silently ignored — fully close every Edge window
   first, then run the command again from a cold start.
2. Sign in to <https://familylink.google.com> in that window **by hand**. Do not let any
   automation tool launch or drive this browser — Google's sign-in flow blocks
   WebDriver-controlled browsers outright ("This browser or app may not be secure").
3. Export cookies straight from that live session (never by eye from DevTools):
   ```
   python3 scripts/export_live_cookies.py   # writes live_cookies.txt next to itself
   ```
   Point `FAMILYLINK_COOKIE_FILE` in `.env` at that file.

This matters for question 4 too: a cookie file reused a day later, from a browser window that had
since been closed, came back `401`. We don't yet know whether that was the closed window or
ordinary expiry — that's exactly why question 4 needs more data points over time, not one.

## 1. App daily limit — raise, read back, restore

Fill in `.env` (see `.env.example`): `FAMILYLINK_TEST_CHILD_ID`, `FAMILYLINK_TEST_APP_PACKAGE` (an
app that already has a limit, e.g. one of the entries `scripts/familylink_list.py` printed with a
`limit {...}` suffix).

```
python3 scripts/familylink_write_spike.py --app-limit
```

- [x] Raises the limit by 5 minutes, reads it back, restores the original value, and the final
      read-back matches the original exactly.

## 2. Bonus time — device-wide or per-app?

Also fill in `FAMILYLINK_TEST_DEVICE_ID`.

```
python3 scripts/familylink_write_spike.py --bonus
```

It prints every app with a limit or a block, before and after granting 5 minutes of bonus time on
the device, then cancels the bonus. Compare the two printouts by eye.

- [x] The per-app list is **identical** before and after — bonus time did not touch any app's own
      limit or block.

**If the auto-cancel says it couldn't find the override id:** the bonus is still active. Don't
wait — cancel it immediately, either by hand in the Family Link app, or with the override id
printed in the grant response (`response[1][0][0]`):

```
python3 -c "
import sys; sys.path.insert(0, 'scripts')
from familylink_write_spike import call, load_env, require, ENV_FILE
from familylink_list import auth_headers, load_cookies
from pathlib import Path
env = load_env(ENV_FILE)
headers = auth_headers(load_cookies(Path(require(env, 'FAMILYLINK_COOKIE_FILE'))))
child_id = require(env, 'FAMILYLINK_TEST_CHILD_ID')
print(call('POST', f'people/{child_id}/timeLimitOverride/OVERRIDE_ID_HERE', headers, http_method_override='DELETE'))
"
```

## 3. Writes from a second, non-managing parent account — not yet run

Needs the **other** parent (whichever one Family Link does *not* list as the family manager) to
sign in and export their own cookies (step 0, repeated with their account). Then run
`--app-limit` with `FAMILYLINK_COOKIE_FILE` pointed at their export, and compare: does the raise
actually show up when read back with the *managing* parent's cookies, or does Google silently
accept the write and then ignore it?

## 4. Cookie longevity — ongoing, not a single run

`scripts/familylink_write_spike.log` timestamps every call's HTTP status on every run of this
script (not `familylink_list.py`, which doesn't log). Over the coming weeks, a `401`/`403` in that
log — together with a note of what the cookie file's age was at that point — is the actual answer
to "how long do cookies survive in practice." One data point so far (see step 0) isn't enough and
is confounded by the browser window having been closed; needs more runs over time, ideally without
closing the signed-in window in between so expiry-vs-closed can be told apart.

## What each result decided

| Result | Decides |
|---|---|
| 1 raise/read-back/restore works | the `apps:updateRestrictions` mechanism ADR-0046 step 3 needs for "N minutes on app XYZ" is real |
| 2 bonus time is device-wide | confirms the ADR's existing assumption; step 3 should not try to use bonus time for a per-app reward |
| 3 (open) | whether step 3's cookie should belong to the managing parent or can safely be a second, dedicated account |
| 4 (open, ongoing) | how often step 3's module will need a fresh cookie paste in practice |
