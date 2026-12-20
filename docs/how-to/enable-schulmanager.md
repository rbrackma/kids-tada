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

## 1. Add the children to `.env`

One block per child. `SCHULMANAGER_CHILD_N_ID` must match the kiosk's own `CHILD_N_ID`.

```bash
SCHULMANAGER_CHILD_1_ID=child1
SCHULMANAGER_CHILD_1_NAME=Lena
SCHULMANAGER_CHILD_1_EMAIL=parent@example.com
SCHULMANAGER_CHILD_1_PASSWORD=...
SCHULMANAGER_CHILD_1_STUDENT=Lena
SCHULMANAGER_CHILD_1_GRADE_SCALE=noten
```

- **One parent login, several children.** Repeat the same email and password in each block, and
  set `STUDENT` to the child's first name as Schulmanager spells it (or the numeric student id).
  The module logs in once for all of them. With only one child on the login, `STUDENT` can stay
  empty.
- **`GRADE_SCALE`:** `noten` (1 to 6, most classes) or `punkte` (0 to 15, Oberstufe).
- **`INSTITUTION_ID`:** only if your login belongs to several schools. The module's status in
  Admin then lists them with their ids.
- **Two-factor login** is not supported. The status in Admin says so if it is on.

## 2. Switch the module on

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

## 3. Check it in Admin

Admin → **📚 Devoirs** → **🏫 École**:

- the tab shows `kids-tada-school-schulmanager` *en marche*;
- **Module devoirs** shows each child's last sync and class (e.g. `7b`). An error names the reason
  (wrong password, several students on the login, two-factor);
- **↻ Synchroniser** pulls at once instead of waiting for the next half-hour poll.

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
