# Spike runbook: Steam Families playtime (ADR-0048 step 2)

Answers the open questions of [ADR-0048](../adr/0048-steam-playtime-rewards.md) against the real
Steam Family, before `STEAM_PROVIDER_URL` is switched on. Results go in the ADR's "Spike
results" section.

[`scripts/steam_spike.py`](../../scripts/steam_spike.py) reuses the module's own client, so what
passes here is exactly the code the module runs. Run it with the module's virtualenv, from the
repo root. **Only step 4 writes anything**, and it cleans up after itself.

Prior art: [ha-steam-parental](https://github.com/nathanloehlein/ha-steam-parental) (MIT) already
does this from Home Assistant. Its findings are why the sign-in is a QR code and the wire format
is protobuf.

## 1. Sign in (QR code)

Either start the module locally (`.claude/launch.json` → `steam`) and open
<http://localhost:8005/admin/login>, or:

```powershell
modules/steam/.venv/Scripts/python scripts/steam_spike.py login
```

That writes `scripts/steam_qr.svg`. Scan it in the **Steam mobile app** (parent account) →
Steam Guard → scan a QR code → Approve, within 3 minutes. Both ways save the sign-in to
`modules/steam/data/steam-credentials.json` (gitignored).

## 2. Reads — questions 1 and 4

```powershell
modules/steam/.venv/Scripts/python scripts/steam_spike.py family
```

Lists the members, their `role` numbers and SteamIDs. This also proves that the refresh token
derives access tokens (question 4).

## 3. A child's settings — question 3

```powershell
modules/steam/.venv/Scripts/python scripts/steam_spike.py settings <child steamid>
```

Prints every weekday's cap and allowed hours, Sunday first, and marks today. It must match the
child's **Playtime** page in Steam. The last line is the limit the module computes for today.

## 4. Writes — question 2

Each one raises today by 5 minutes, reads it back, and prints `WORKS` or `DID NOT APPLY`.

```powershell
modules/steam/.venv/Scripts/python scripts/steam_spike.py grant-test <child steamid> --method temporary
modules/steam/.venv/Scripts/python scripts/steam_spike.py grant-test <child steamid> --method approve_playtime
modules/steam/.venv/Scripts/python scripts/steam_spike.py grant-test <child steamid> --method weekly
```

- `temporary` / `approve_playtime` leave a one-day override that expires 15 minutes later.
- `weekly` puts today's cap straight back, and checks it did.

If one fails with *EResult 15*, Steam wants the Family PIN. Put it in a file outside the repo,
and pass the file's path, never the PIN itself:

```powershell
$env:STEAM_PIN_FILE = "$env:TEMP\steam-pin.txt"
```

Run `settings` again after each write. Everything but the playtime part must be unchanged.

## 5. Effect on the child's PC — question 5

With Steam running on the child's PC, run a `grant-test` and watch the time left in the child's
client. Does it update at once, or only after a restart?

## When it's done

Set `STEAM_GRANT_METHOD` to the method that worked, and update the ADR's status and "Spike
results". `scripts/steam_spike.log` keeps a timestamped line per run.
