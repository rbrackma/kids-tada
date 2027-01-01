# ADR-0089: A Switched-Off Module's Sign-In Is Kept or Erased, by a Parent

**Date:** 2027-01-01
**Status:** **Proposed**: built and tested, not yet tried on a real NAS.

**See also:** [ADR-0043](0043-admin-modules-panel-and-tabs.md) (no control of Docker) · [ADR-0071](0071-school-logins-entered-in-admin.md) and
[ADR-0076](0076-sign-ins-in-files-are-encrypted.md) (the keys) · [ADR-0078](0078-settings-in-admin-not-in-env.md) (problems shown on the kiosk)

## Context

Taking a module out of `COMPOSE_PROFILES` and removing its container leaves its volume, with the encrypted password or session, and
its key in `secrets/<module>/`. « Déconnecter » would have erased the sign-in, but it is the module that does it, so it is out of
reach once the container is gone. Nothing said so, and nobody thinks of it.

The backend can't see the modules' volumes and doesn't control Docker. It does see the whole `secrets/` folder.

## Decision

**Erasing a sign-in is deleting its key.** What is left on the volume can then never be read again, by anybody. It needs no Docker,
and works with or without the container.

- **Found:** the module is switched off and its key is still there. For Pronote, Schulmanager, Family Link, Steam and Family Safety.
- **Asked:** in Admin → Aujourd'hui, among what waits for a parent: « Garder » or « Effacer la connexion ».
- **Shown:** on the kiosk, in ⚙️, so that anybody notices. It says where to decide. Nothing can be erased from there: a child
  reads that screen.
- **Keep** is remembered, and nobody is asked again. The module's card in Système → Modules still offers to erase. Switching the
  module on again forgets that choice.
- **Only while it is switched off.** The backend refuses for a module in use.
- **The school modules delete their key with their last login**, so « Déconnecter » before switching off leaves nothing to ask about.

## Not chosen

- **Erasing without asking.** A module switched off for a holiday would need every sign-in again.
- **Mounting the modules' volumes in the backend, or giving it Docker,** to erase the rest as well: far more power than this needs.
  The card shows the two commands instead.

## Consequences

- Homework, grades and the rest stay on the volume until somebody types those commands.
- A backup or a snapshot of the NAS made earlier still holds the key and the volume.
- OneDrive's sign-in belongs to another program, which has no key: it isn't covered. See
  [Turning it off](../how-to/enable-storage.md#turning-it-off).
- A sign-in from before ADR-0076 that was never encrypted has no key either, so it isn't found.
