# Enable the Schulmanager module

For a school in Germany that uses **Schulmanager Online** (login.schulmanager-online.de) instead
of Pronote. The module brings the same three things to the kiosk: **homework**, the **timetable**
(Stundenplan, with cancelled and changed lessons) and **grades**.

> **Status:** built and tested on sample data only ([ADR-0055](../adr/0055-schulmanager-online-school-module.md)).
> It has not talked to a real Schulmanager account yet. The first real sync may need small fixes.

You need the login your child's school gave you: the email or username and the password you use
on login.schulmanager-online.de. The free *Testzugang* on Schulmanager's website is for schools
evaluating the product and has no data in it, so it is no use here.

---

## 1. Switch the module on

Two lines in `.env`:

```bash
COMPOSE_PROFILES=schulmanager          # add it to any profiles you already have, comma-separated
SCHOOL_MODULE_URL=http://kids-tada-school-schulmanager:8006
```

The first starts the `kids-tada-school-schulmanager` container. The second points the kiosk at it
instead of Pronote. Then, on the NAS:

```bash
docker compose up -d
```

## 2. Connect each child in Admin

1. Open Admin → **École** → **Devoirs**. Under **Connexion**, tap **Connecter** next to the child.
2. Enter the email or username and the password, and how the class is graded: **1 to 6** (Noten, most classes) or
   **0 to 15** (Punkte, Oberstufe).
3. Tap **Connecter**. The login is tried right away. If it covers several children or several schools, Admin shows them:
   tap the right one.

Several children on one parent login: do this once per child, with the same email and password. When you later change
the password for one, it changes for all of them.

The password is kept encrypted and never shown again ([Security](../security.md)). **Two-factor login** is not supported;
Admin says so if it is on.

> **Coming from an older set-up?** Logins in `SCHULMANAGER_CHILD_N_*` lines of `.env` are moved here by themselves at the
> first start. Admin then asks you to delete those lines.

## 3. Check it

**Connexion** shows each child's last sync and class (e.g. `7b`), or the reason for an error.
**Synchroniser** pulls at once instead of waiting for the next half-hour poll.

### Grades

The kiosk wants "higher is better", so German grades are shown on the **15-point scale**
(1+ = 15, 1 = 14, 2 = 11, 3 = 8, 4 = 5, 5 = 2, 6 = 0), with the grade as written ("2-") in the
comment. In **🌟 Notes**, set the scale to **15** and the range to what deserves a coin. For
example, 11–15 means "2 or better".

## What is different from Pronote

- **Ticking homework off stays in kids-tada.** Schulmanager has no "done" box, so nothing is
  written back to the school.
- **Klassenarbeiten** are not shown yet.
- **Only one school module at a time.** All children use either Pronote or Schulmanager.

## Troubleshooting

```bash
docker logs kids-tada-school-schulmanager --tail 100
curl http://<nas>:8006/health
curl -X POST http://<nas>:8006/sync
```
