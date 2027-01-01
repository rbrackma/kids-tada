# Security: where your passwords are, and how they are protected

Kids-TaDa runs on your own NAS and signs in to services for you: the school, Giphy, Google, Steam,
Microsoft. This page says, for each password, where it is on the NAS, who can read it, and what you can do.

## In short

- **You type a password once, in Admin.** It is tried with the service right away. If it works, it is kept
  encrypted. No page ever shows it again, not even to you. Only the NAS itself can, [with one command](#reading-back-what-is-kept).
- **Somebody who steals a database file, or a backup of it, can't read the passwords in it.** The key that
  opens them is a separate file, in another folder.
- **Somebody who has your whole NAS can.** Kids-TaDa starts by itself after a power cut, so everything it
  needs is on the NAS.
- **The Google, Family Link, Steam and Family Safety sign-ins are encrypted too.** Only OneDrive's is not: the program
  that uses it can't open an encrypted one.
- **No password belongs in `.env`.**

## Where everything is

"The project folder" is the folder with `compose.yml`, for example `/volume1/docker/kids-tada`. A *volume* is a
folder Docker looks after, usually under `/volume1/@docker/volumes/`.

| What | Where it is on the NAS | Protected how |
|---|---|---|
| Giphy key | Volume `kids-tada-backend-data`, in `kids-tasks.db` | **Encrypted** |
| Pronote logins | Volume `kids-tada-school-pronote-data`, in `pronote.db` | **Encrypted**, username and password |
| Schulmanager logins | Volume `kids-tada-school-schulmanager-data`, in `schulmanager.db` | **Encrypted**, email and password |
| The key for Giphy | `secrets/database.key` in the project folder | A file only the NAS administrator can read |
| The key for each school | `secrets/pronote/database.key`, `secrets/schulmanager/database.key` | Same; each module sees only its own |
| The code of Admin | Volume `kids-tada-backend-data`, in `kids-tasks.db` | A fingerprint only, **encrypted** as well. Nobody can read it back |
| Google Tasks token | `secrets/google-api-token-….json` | **Encrypted** |
| The key for Google | Volume `kids-tada-backend-data`, `google.key` | On purpose not in `secrets/`, beside the token |
| Google app file | `secrets/google-api-credentials-….json` | Plain text. Opens no account by itself, and the NAS doesn't need it: you can delete it there |
| Family Link session | Volume `kids-tada-familylink-data`, `familylink-cookie.txt` | **Encrypted**. It opens the parent's Google account |
| Steam and Family Safety sign-ins | Volumes `kids-tada-steam-data`, `kids-tada-familysafety-data` | **Encrypted**. Only a sign-in token: you type your password on Steam's or Microsoft's own page |
| The keys for these three | `secrets/familylink/`, `secrets/steam/`, `secrets/familysafety/`, `signin.key` in each | Each module sees only its own |
| OneDrive sign-in | Volume `kids-tada-storage-onedrive-…-data` | **Plain text**, a sign-in token as well. It opens that child's OneDrive |
| Children's names and accounts, tasks, coins, homework, grades, screen time with the apps and games used | The databases above | Readable: not passwords, but private. A parent can delete the apps and games under Écrans → Écran stats |
| `.env` | The project folder | Plain text: which modules start, NAS folders. **No password.** An older one also holds names and account ids |

## What happens behind the scenes

1. You paste a password in Admin and tap « Connecter ». It goes to the part of Kids-TaDa that needs it, and only
   there: a school login goes to the school module, not to the main one.
2. That part signs in to the service with it. If the service refuses, nothing is kept, and an older password that
   works stays in place.
3. If it works, the password is encrypted with [Fernet](https://cryptography.io/en/latest/fernet/) (AES, a
   standard cipher, plus a check that nobody changed the value) and written to the database.
4. The key for that is `database.key`. Kids-TaDa makes it by itself the first time, at random. If it can't,
   the password is refused rather than stored in plain text.
5. When it's needed, for the next homework update for example, the password is opened in memory and sent to the
   service over HTTPS.

**Why not "hashed", like on a website?** A website only checks your password, so it can keep a one-way
fingerprint. Kids-TaDa has to *use* it at the school's door, so it must be able to get it back.

## Reading back what is kept

A connection fails and you wonder whether you gave the right thing? First look under its form in Admin: « Ça ne marche
pas ? » says what is probably wrong and what a right one looks like. If that isn't enough, the NAS can show what it holds. For your
security, this is the only way ([ADR-0080](adr/0080-secrets-are-read-back-only-on-the-nas.md)).

On the NAS, over SSH, in the project folder, see what is kept, without any value:

```bash
sudo sh scripts/show-secrets.sh
```

Then ask for one by its name (`giphy`, `google`, `pronote`, `schulmanager`, `familylink`, `steam`, `familysafety`, `onedrive`):

```bash
sudo sh scripts/show-secrets.sh pronote
```

It shows the real values on your screen. Close the window afterwards, and never paste them in a chat or a GitHub issue.

## What it protects against, and what it doesn't

| Somebody has | Can they read your passwords? |
|---|---|
| One database file, or a backup of the volumes | **No**, except OneDrive's sign-in, in a backup of its volume. Backups made before this version still hold the others |
| The `secrets/` folder alone | **No**: the Google token in it is encrypted, with a key kept elsewhere |
| A `database.key` alone | No, there is nothing in it to open |
| The whole NAS, or an administrator account on it | **Yes** |
| Your Wi-Fi, for example a child on a tablet | They can't read them. But **unless you set [a code](#a-code-on-admin)**, anyone on the Wi-Fi can open Admin, and replace or erase a login |
| Your Wi-Fi, and the skill to record its traffic | They could see a password **while you type it**: between your phone and the NAS, Admin uses plain `http`. Afterwards it never crosses the Wi-Fi again. Accept it, or [use a tunnel](how-to/encrypt-home-traffic.md) ([ADR-0075](adr/0075-no-https-at-home-a-tunnel-instead.md)) |
| A tool that floods Kids-TaDa with requests, on your Wi-Fi | No, but they can make it slow or freeze the kiosk. Calls to the school, Google, Steam, Microsoft and Giphy are paused, so it can hardly use up a quota; the requests themselves have no limit yet. What is planned, and what to do meanwhile: [ADR-0081](adr/0081-protection-against-floods-of-requests.md) |

## A code on Admin

Admin → Système → Réglages → 🔒 **Code d'Admin**. Each device asks for the six digits once, then remembers. The kiosk never does.

- **A cookie remembers the device** for 400 days, the longest browsers allow, and each visit to Admin starts them again. The code is asked
  again once the cookies are cleared, in another browser, in the installed app, and after the code is changed.
- **After five wrong codes**, nobody can try for 15 minutes. Devices that are already in go on working.
- **Forgotten?** On the NAS, over SSH: `sudo docker exec kids-tada-backend python -m app.admin_code_off`. Admin opens without a code at
  once, and nothing else changes. The same if a child has set one.
- **It covers the modules too** (school, scans, files, screen time): they have no address of their own on your network, and
  only Admin leads to them.
- **What it doesn't cover yet:** the code crosses the Wi-Fi in plain `http` while you type it
  ([ADR-0084](adr/0084-https-at-home-with-lets-encrypt.md) says how that could change).

## A child's own screen

`http://<nas>:12345/emma` shows Emma alone ([ADR-0079](adr/0079-one-screen-per-child.md)). **That is comfort, not a lock:** anybody on
your Wi-Fi who types another child's address, or none, sees that screen. What it does give:

- **Emma's screen can only get Emma's data.** The backend refuses the rest.
- **The kiosk's address doesn't lead to Admin's data**, whether Admin has a code or not. Admin itself is at port 9999: give it a code.
- **Two ports are open on the home network:** 12345 (the kiosk) and 9999 (Admin). Port 8000 answers on the NAS only.

## What you can do

- **Set a code on Admin**, above all with children old enough to look for it.

- **Never open the ports to the internet.** Kids-TaDa is made for your home network only.
- **Back up the keys apart from the databases.** Both in one place is like leaving the key in the door.
- **Encrypt the NAS volume** if you worry about theft. On Synology you choose it when you create the volume (DSM 7.2
  or later). It protects everything on this page if the *disks* are stolen. A stolen *NAS* unlocks the volume by
  itself when it starts, unless the volume's key is kept on a second NAS
  ([Synology's explanation](https://kb.synology.com/en-global/DSM/help/DSM/StorageManager/volume_create_volume?version=7)).
- **Encrypt what crosses your Wi-Fi** with a tunnel, on the phone you use for Admin:
  [how to](how-to/encrypt-home-traffic.md).
- **Give your NAS administrator account a strong password** and two-factor sign-in.
- **Prefer the child's own school account** to a parent's, if the school gives one: it opens less.
- **Never paste a password, a cookie or `.env` in a chat or a GitHub issue.**

## Moving away from an older set-up

School passwords used to be in `.env`. Nothing reads those lines any more, but they still hold the passwords in plain
text, so [take them out](how-to/migrate-nas-deployment.md#tidy-an-older-env-adr-0078):

1. In Admin → École → « Connexion », check that each child shows **OK**.
2. Delete the lines that start with `PRONOTE_CHILD_` or `SCHULMANAGER_CHILD_`, and `FAMILYLINK_INITIAL_COOKIE` if you
   have it. An old copy of `.env` in a backup still holds them.
3. Run `sudo docker compose up -d`.

## If something goes wrong

| What happens | What to do |
|---|---|
| `signin.key` or `google.key` is lost | Sign in to that service again. For Google, copy the token from your computer to `secrets/` again |
| `database.key` is lost, or a database is restored without it | Admin says « À reconnecter ». Enter that password again; nothing else is lost |
| You think somebody has read a password | Change it at the service first, then in Admin |
| Admin says the key's folder is missing | `compose.yml` is an older one. `git pull`, then start Kids-TaDa again |
| You stop using a service | « Déconnecter » in Admin erases the login from the NAS. Already switched off? Admin → Aujourd'hui offers to erase it: the key is deleted, so what is left can't be read again ([ADR-0089](adr/0089-sign-in-of-a-switched-off-module.md)). Older backups of the NAS still hold both |

## For developers

- A column that holds a password, key, token or cookie has the type `EncryptedString`; call `ensure_key()` before
  accepting one. A test in the backend and in each school module fails on such a column in plain text.
- Reading back: `app/show_secret.py` in the backend and each module, called by `scripts/show-secrets.sh`. Never import it in the
  running app.
- An endpoint never returns a password, a username or a key. It returns a state: `ok`, `broken`, `disconnected`.
- Code: `backend/app/db/secret_store.py`, `modules/pronote/app/db/secret_store.py`,
  `modules/schulmanager/app/db/secret_store.py`. For sign-ins in files: `app/services/secret_file.py` in the Steam,
  Family Safety and Family Link modules, `backend/app/services/google_token.py`.
- Pictures: [what happens to a password](../doc-as-code-specifications/#functional-flows) (Flow 11) and
  [where each one is](../doc-as-code-architecture/#passwords-and-keys).
- Every table, and which columns are encrypted: [the database page](../doc-as-code-database/).
- Adding something that handles sensitive data: the [`sensitive-data`](../.claude/skills/sensitive-data/SKILL.md)
  checklist. The short answers for parents are in the FAQ, `frontend/packages/i18n/src/faq/`
  ([ADR-0074](adr/0074-frequently-asked-questions.md)).
- Decisions: [ADR-0069](adr/0069-passwords-in-the-database-are-encrypted.md) (encryption),
  [ADR-0071](adr/0071-school-logins-entered-in-admin.md) (school logins),
  [ADR-0076](adr/0076-sign-ins-in-files-are-encrypted.md) (sign-ins in files).
