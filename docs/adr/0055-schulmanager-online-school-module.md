# ADR-0055: Schulmanager Online as a Second School Module, the German Sibling of Pronote

**Date:** 2026-12-13
**Status:** Accepted, **built against sample data only**. The `kids-tada-school-schulmanager` module
is built, off by default, and tested on sample answers. It has not yet talked to a real
Schulmanager account (see "Not verified yet").

**See also:** [ADR-0022](0022-pluggable-homework-provider-module.md) (the provider contract this
module speaks) · [ADR-0026](0026-timetable-on-the-kiosk.md) (timetable) ·
[ADR-0028](0028-grades-on-the-kiosk.md) (grades) ·
[Enable the Schulmanager module](../how-to/enable-schulmanager.md)

## Context

ADR-0022 put homework behind a provider contract precisely so that another country's school
system could be "a sibling container speaking the same contract". Pronote is France's. In
Germany, many schools use **Schulmanager Online** (login.schulmanager-online.de): a parent or
student logs in and sees the Stundenplan (with Vertretungen), Hausaufgaben, Noten and
Klassenarbeiten, depending on which modules the school has switched on.

What we knew before building (December 2026):

- **Schulmanager publishes no API.** Its web app talks JSON to its own server. Two MIT-licensed Home
  Assistant integrations document the calls:
  [rwunsch/schulmanager-online-hass](https://github.com/rwunsch/schulmanager-online-hass) and
  [MrIcemanLE/Schulmanager-homeassistant](https://github.com/MrIcemanLE/Schulmanager-homeassistant).
- **The free "Testzugang" is for schools**, not parents: an empty school for evaluating the
  product, with nothing to sync. A real account from the child's school is the only way to test.
- **Login is one call.** `POST /api/login` returns a JWT (about an hour) and the user, whose
  `associatedParents[].student` lists the parent's children. Far simpler than Pronote's
  ENT/EduConnect chain.
- **Every read is one endpoint.** `POST /api/calls` takes a batch of
  `{moduleName, endpointName, parameters}` and answers one result per request, each with its own
  status.
- **Homework has no "done" state** in Schulmanager that a parent account can write.

## Decision

1. **A sibling module, `modules/schulmanager`, container `kids-tada-school-schulmanager`, port
   8006.** It copies the Pronote module's structure and serves **the same contract**
   (`/provider`, `/homework`, `/homework/{id}/completion`, `/timetable`, `/grades`, `/sync`) and
   the same Admin surface (`/admin/status`, `/admin/subjects`, `/admin/school-years`). The kiosk
   does not change.
2. **One school module at a time.** The backend still reads one `HOMEWORK_PROVIDER_URL`. compose
   fills it from `SCHOOL_MODULE_URL` when set, otherwise Pronote as before. The Schulmanager
   container sits behind its own `schulmanager` profile, so a Pronote household sees no change.
   A family with one child in France and one in Germany is not covered. That would need the
   backend to route per child, which is a decision of its own.
3. **Admin asks the backend which module to open.** Admin talks to the module's admin surface
   directly (ADR-0022), and used to assume Pronote's 8001. `GET /homework/provider` now returns the
   module's container and port, taken from `HOMEWORK_PROVIDER_URL`. Each module publishes the same
   port on the NAS as inside compose.
4. **Ticks stay local.** A kiosk completion is stored in the module and reported as
   `pushed_upstream: true` and `pending_sync: false`, because there is nothing upstream to
   retry. A later pull never overwrites it.
5. **German grades become points.** The kiosk compares `grade_value / out_of` with the parent's
   range, and higher must mean better. A Note runs the other way (1 is best), so every grade is
   reported on the 0–15 point scale with the standard table (1+ = 15, 1 = 14 … 5- = 1, 6 = 0).
   An Oberstufe child (`GRADE_SCALE=punkte`) already has points. The grade as written ("2-") opens
   the comment. In Admin, a parent sets the scale to 15 and picks a range, for example 11–15 for
   "2 or better".
6. **Each read fails on its own.** Homework, timetable and grades come in one batch, but a failed
   call fails only its own part. The school may have switched grades off. Homework failing fails
   the sync, as with Pronote.
7. **Two login variants are tried.** The plain login first; on a 401, the older documented
   variant with a salted PBKDF2-SHA512 hash. Two-factor login and several schools on one login are
   reported clearly, not attempted.

## Not verified yet

Everything below comes from the two community projects and needs a real account to confirm:

- which login variant the server accepts today;
- whether `bundleVersion` (read from the web app's JavaScript, `0000000000` as a fallback) is
  really needed;
- the exact shapes of `get-actual-lessons` (flat list or grouped by day), `get-homework`
  (`subject` as text, `date` as the due date) and the grade book (`gradingEvents`,
  `indiviualGrades`);
- whether a homework id stays the same from one pull to the next.

`modules/schulmanager/tests/samples.py` holds the sample answers. Once an account is available,
a few read-only calls should replace them with real, anonymised ones.

## Consequences

- A household in Germany gets homework, the timetable and grades on the kiosk with two lines
  in `.env`.
- Klassenarbeiten (`exams/get-exams`) are not shown yet. The contract has no place for them,
  so adding them is a contract change for both modules.
- The API is unofficial and can change without notice. As with Pronote, a breakage only
  degrades the school strip on the kiosk, never chores and coins.
