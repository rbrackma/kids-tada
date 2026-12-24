# ADR-0081: Protection Against Floods of Requests

**Date:** 2026-12-23
**Status:** **Partly built**, on 2026-12-24: the kiosk keeps what it last showed, and E, the pause on calls to outside services
(see « The pause, as built »). B, C, D and F are still proposals. One measurement on the NAS decides a detail (see « Test first »).

**See also:** [ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md) (open ports, no login on Admin yet) ·
[ADR-0075](0075-no-https-at-home-a-tunnel-instead.md) (home network only) · [Security](../security.md)

## Context

Somebody runs a tool on their computer that sends Kids-TaDa thousands of requests: a denial of service. What happens today?

- **From the internet: nothing**, as long as no port is opened on the router. This is the first protection and the strongest.
- **From the Wi-Fi: nothing stops it.** Kids-TaDa has no limit on requests, on any port. The backend would be busy answering, the
  kiosk would freeze, and the NAS could become slow for everything else it does.
- **The worse harm is outside.** Some requests make Kids-TaDa call Giphy, the school, Google, Steam or Microsoft. A flood of
  those could use up a quota, or make the service lock the account. That lasts after the flood has stopped.

At home the « attacker » is a child who is curious, a visitor, or an infected device. Far more often it is a bug: a page
that asks again and again. The same protection helps against all of them.

**What no program on the NAS can do:** if a device fills the Wi-Fi itself, the requests have already taken the room. Only the
router can cut that device off.

## Options

| | Stops | Doesn't stop | Effort |
|---|---|---|---|
| **A. The NAS's own setting**: DSM → Control Panel → Security → Protection → *Enable DoS protection* | Some floods at network level | Ordinary web requests in great number. Synology doesn't say in detail what it covers | A tick, no code |
| **B. A ceiling per container** (memory, share of the processor) | The rest of the NAS becoming slow | Kids-TaDa itself being slow | A few lines in `compose.yml` |
| **C. A ceiling on simultaneous requests** (`uvicorn --limit-concurrency`: beyond it, 503 at once) | Running out of memory | One device taking all the places | One option per service |
| **D. A limit per device** in the backend (beyond it, 429) | One device blocking the others | Many devices together | A small piece of code, and a test |
| **E. A pause on calls to outside services** | Quotas used up, accounts locked | — | Small, for each such call |
| **F. No ports for the modules** (ADR-0049, layer 1) | Everything aimed at a module directly | What is aimed at the backend | Medium |
| **G. A program that bans addresses** (Fail2ban, CrowdSec) | Known attackers | It reads login failures, and Admin has no login | One more service to look after |

## Proposal

In this order, each useful alone:

1. **E first**: it is the only harm that lasts. At most one outside call of each kind per child and per minute, whoever asks; the
   last answer is given meanwhile. **Built, 2026-12-24.**
2. **B and C**: Kids-TaDa may become slow, the NAS may not. Memory limits and `cpu_shares` rather than `cpus`, which some
   Synology kernels are said not to support: to be checked on the NAS.
3. **D**: about 20 requests a second per device, with short bursts allowed. The kiosk and Admin use far less. The numbers
   come from measuring them, and `/health` is never limited.
4. **F**, with the parent lock of ADR-0049.
5. **A** is for the parent to tick. **G** is left out.

**The kiosk must never be the victim.** A limit that is too low would empty the wall screen, which is worse than the attack. So:

- generous numbers, and a line in the log each time a limit is hit;
- a kiosk that keeps what it last showed on 429 and 503. *Built 2026-12-24: homework, grades, timetable, documents, rewards,
  screen time and a running countdown stay when their request fails, whatever the reason, as the tasks already did. The column
  then says « Pas à jour depuis … », except for a countdown alone. Only a 404 empties a part: that is a backend too old to have it.*

## The pause, as built

`app/services/pause.py`, a small copy in the backend and in each module that calls outside. The pause is 55 seconds, not 60:
the kiosk asks every 60, and would otherwise get some answers twice.

| | What happens within the minute |
|---|---|
| **Reading** Steam, Family Link and Family Safety (limits, time played, members, state of the sign-in) | One call of each kind per child, for all screens together. The others get the same answer, an error included. Those who ask during the call wait for it |
| **Reading** Google Tasks (tasks, lists, diagnosis, « Check ») | The same |
| **Reading** the school (`POST /sync`) | One round for all children. The timed one is separate |
| **A school login** typed in Admin | 5 tries a minute for all children together, then « wait a minute ». An old answer would be wrong for a new password |
| **GIFs**: « Download now », and a new Giphy key | One download per child, 5 keys, then « wait a minute » |
| **A reward, a saved limit, a sign-in** | Never paused, and the next reading is a fresh one |

The price: a change made in Steam's or Google's own app shows up to a minute later on a second look, and a service that has
come back is seen up to a minute later.

**Not covered:** whatever is a change, not a reading. Somebody who sends thousands of rewards, sign-ins or ticks of a Google task
to a port directly still reaches the service. That is for D and F.

## Test first

**Does the backend see who is asking?** On a Synology NAS, Docker often shows every device with the same address, the one of
its own gateway ([report](https://forums.docker.com/t/docker-networking-on-synology/84691)). Then a limit per device would count
the whole house as one, and a flood would lock out the kiosk too. To be read in the backend's log with two devices:

- two different addresses: D as described;
- one address: no D. C, E and the router do the work.

## What a parent can do today

1. Open no port on the router. For use away from home, a tunnel ([how to](../how-to/encrypt-home-traffic.md)).
2. Tick *Enable DoS protection* in DSM.
3. Visitors on the « guest » Wi-Fi, which can't reach the NAS on most routers.
4. During a flood: block the device on the router. Kids-TaDa recovers by itself; if not,
   `sudo docker compose restart` in the project folder.

## Consequences

- Nobody is identified: these limits are not a login. Who may do what stays ADR-0049's question.
- A new endpoint that calls an outside service needs its pause; the skill `sensitive-data` asks for it.

## Sources

[Synology, first steps for security](https://kb.synology.com/en-in/DSM/tutorial/Quick_Start_Security) ·
[Uvicorn's settings](https://raw.githubusercontent.com/encode/uvicorn/master/docs/settings.md)
