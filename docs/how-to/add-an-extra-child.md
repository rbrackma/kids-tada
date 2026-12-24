# How-To: Add, Change or Remove a Child

Everything about a child is in **Admin → Système → 👧 Enfants**. No file to edit, nothing to restart.

## Add a child

1. Open **Admin → Système → 👧 Enfants** and touch **Ajouter un enfant**.
2. Give a **first name** and a **colour** for their column.
3. Tick **Pièces dans la cagnotte familiale** if their coins go into a pot shared with the other ticked children
   ([ADR-0013](../adr/0013-configurable-coin-pooling.md)). Unticked, the coins are their own.
4. Touch **Ajouter**.

**Check it worked:** the child's column is on the kiosk within a minute.

## Then, their tasks and accounts

Under each child, a few lines show what is linked and what isn't. Touch one:

| Line | What it does |
|---|---|
| Tasks | Goes to Famille → 📋 Listes: make their lists. Kids-TaDa's own lists need no account; Google Tasks is a choice per child |
| School | Goes to École → Devoirs → **Connexion**: their login ([Pronote](enable-homework.md), [Schulmanager](enable-schulmanager.md)) |
| Steam, Family Safety, Family Link | **À relier** opens right there: tap the child's account. None in the list? Add it to your family at that service first, then **Relire les comptes**. The same choice is in Famille → 📱 Écrans ([Steam](enable-steam.md), [Family Safety](enable-familysafety.md), [Family Link](enable-familylink.md)) |

A line that says **module non activé** leads to the steps that switch the module on.

## Change a child

Touch their name. Name, colour and pot can change at any time; coins and history stay.

> **With scans or OneDrive:** the child's folder on the NAS carries their name. After a new name, rename that folder
> too, and `STORAGE_CHILD1_FOLDER` in `.env` if you use [OneDrive](enable-storage.md).

## Hide a child from the main screen

Under each child, switch off **Sur l'écran principal**. Their column leaves the kiosk within a minute, and the others get
the room. Tasks, coins and history stay, and you still see the child everywhere in Admin. A super-hero mission running for
them is called off, without penalty, and Admin starts none for them until they are back. Switch it on again to bring them back.

Below it, **Super-héros** decides whether the child has the 🦸 button beside their name on the kiosk. Without it, you can
still start a mission for them in Admin. It is the same switch as in Famille → Super-héros.

## A screen of their own

Every child also has an address that shows them alone, for their own tablet: `http://<nas>:12345/emma`. There is nothing to
switch on ([ADR-0079](../adr/0079-one-screen-per-child.md)).

1. Under the child, touch **📱 Son propre écran**.
2. Scan the QR code with the child's tablet, or copy the address.
3. To keep it as an app, follow ❓ Aide → Premiers pas on that tablet: the icon opens the child's own screen.

- **The address is the first name** in small letters, without accents, spaces or hyphens: « Anne-Lise » is `/annelise`. A
  second Emma is `/emma2`.
- **Two children on one screen:** put a hyphen between them, `/emma-leo`.
- **On the wall as well, or not:** that is the switch **Sur l'écran principal**. It changes nothing on the child's own screen.
- **It only gets that child's data.** The server refuses the others', and starts super-hero missions for this child only.
- **The ⚙️ and its pop-ups** (a connection to renew, a database to update) stay on the main screen: they are for parents.
- **After a new first name, the address is new too.** Open it again on the tablet, and allow it again in its parental control.

> **It is not a lock.** Whoever types another address, or none, sees that screen. If the tablet has Family Link, you can try
> « only approved sites » with exactly this address; whether its app accepts a home address isn't tested yet.

## Remove a child

Touch the 🗑 beside their name and **type the name** to confirm. They leave the kiosk, but nothing is lost: **Enfants retirés**, at the bottom of
the page, brings them back with their coins and history (**Remettre**).

**So that nobody can do it from Admin**, which anybody on the Wi-Fi can open, add this line to `.env`, then run
`sudo docker compose up -d`:

```
CHILD_DELETION_ONLY_ON_NAS=true
```

The 🗑 then only shows the command to run on the NAS, over SSH, in the project folder. It asks for the name and restarts Kids-TaDa:

```bash
sudo sh scripts/remove-child.sh child1
```

Without `child1`, it lists the children and their ids.

## With Google Tasks (optional)

Only if the lists come from the Google Tasks app
([ADR-0063](../adr/0063-lists-managed-in-kids-tada-google-tasks-optional.md)). In the child's form, open
**Google Tasks**:

1. **Connexion Google**: choose the account that holds the child's lists. None yet? Make its file first
   ([Test locally, section 3](test-locally.md#3-first-time-oauth-token)), then **Ajouter une connexion Google** and
   pick that `token.json`. Kids-TaDa checks and encrypts it. Children on the same Google account share one connection.
2. **Début du nom de ses listes Google**: usually their first name. Empty means the first name.
3. **Enregistrer**, then name the lists as below.

## Naming your task lists (ADR-0019)

A list's title tells kids-tada three things: which child it belongs to, which
days of the week it's active, and the label shown as its section header on
the kiosk and Admin. The format is:

```
DAYCODE - Childname - Label
```

For example: `LM-JV-- - Charlie - Ranger sa chambre` (active Monday, Tuesday,
Thursday, Friday — no Wednesday, Saturday, or Sunday).

**`DAYCODE`** is exactly 7 letters, one per weekday **Monday through Sunday**,
in that order. Each position is either that day's own initial (to make the
list active that day) or `-` (to make it inactive). You can write the initial
in French or English — pick whichever you find easier to remember, even
mixing them across positions if you like, kids-tada checks both:

| Day | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|-----|-----|-----|-----|-----|-----|-----|-----|
| French  | `L` | `M` | `M` | `J` | `V` | `S` | `D` |
| English | `M` | `T` | `W` | `T` | `F` | `S` | `S` |

Some examples:

| Title | Meaning |
|-------|---------|
| `LMMJVSD - Charlie - Petit-déjeuner` | Active every day |
| `LM-JV-- - Charlie - Devoirs` | Active Mon/Tue/Thu/Fri (school days, no Wednesday) |
| `MTWTF-- - Charlie - Cartable` | Same days, written in English |
| `-----SD - Charlie - Grasse matinée` | Active weekends only |

**`Childname`** is the start of the list names set for the child in Admin (their first
name if you left it empty), in capitals or not. **`Label`** is free text shown as the section header — it
can itself contain " - ", e.g. `Devoirs - Maths`.

There is no time-of-day segment. Google Tasks has no per-task time field, so
a schedule time no longer belongs on the list title — if one task genuinely
needs a precise time, put it directly in *that task's own* title instead
(e.g. "Se coucher à 19h25"), same as before.

**What if I don't rename my existing lists?** Nothing breaks. A list not in
this format still gets matched to its child (via the plain prefix, as
above) and keeps showing up every day — kids-tada just can't tell which days
it should run on until you rename it. The kiosk shows a small nudge to that
child ("Demande à un parent de vérifier tes tâches") and the Admin app shows
an explicit banner at the top of the page naming exactly which list to
rename and what to rename it to.
