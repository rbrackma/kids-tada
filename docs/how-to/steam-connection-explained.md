# How the Steam connection works (for parents)

This page explains, in plain words, what happens when you connect Kids-TaDa to Steam: what you'll
see on your phone, what Kids-TaDa keeps, and how to take it back. The step-by-step setup is in
[Enable the Steam module](enable-steam.md); the Steam-side setup (family, children's accounts,
limits) is in [Set up a Steam Family](set-up-steam-family.md).

---

## In one minute

- Kids-TaDa connects to **your** (the parent's) Steam account, because only a parent can change a
  child's playtime.
- You connect it **once**, by scanning a QR code with the **Steam app on your phone**, like signing
  in to Steam on a new PC. **You never type your password into Kids-TaDa.**
- The connection lasts **about 7 months**. Kids-TaDa's Admin warns you two weeks before it ends;
  reconnecting is the same QR scan.
- After that, when a child finishes their task list and taps the 🎮 card on the kiosk, Kids-TaDa
  adds the minutes to **today's** limit in Steam. At midnight Steam goes back to the normal limit
  by itself.
- - You can manage Steam playtime from Admin too (the allowed hours and time limit for each day, plus
  today's extra time), without opening Steam: Admin → Famille → 📱 Écrans → **🎮 Temps de jeu Steam**.
- You can cut the connection at any time from Steam (see [Taking it back](#taking-it-back)).

```mermaid
sequenceDiagram
    autonumber
    actor Parent as You (parent)
    participant Phone as Steam app on your phone
    participant KT as Kids-TaDa (Steam module, at home)
    participant Steam as Steam

    Note over Parent,Steam: Once, to connect (about 1 minute)
    Parent->>KT: Open /admin/login, click "Afficher le QR code"
    KT->>Steam: "A device called Kids-TaDa wants to sign in"
    Steam-->>KT: A QR code (valid a few minutes)
    Parent->>Phone: Steam Guard → scan the QR code → Sign in
    Phone->>Steam: Approved by the account owner
    Steam-->>KT: A sign-in for Kids-TaDa (about 7 months)
    Note over KT: Stored only on the module's own disk

    Note over Parent,Steam: Every time a child earns a reward
    KT->>Steam: Read the child's limit for today (e.g. 120 min)
    KT->>Steam: Set today's limit to 120 + 30 = 150 min, until midnight
    KT->>Steam: Read it back: 150 min? Then it's granted
    Note over Steam: At midnight Steam drops the extra time by itself
```

---

## What you'll see on your phone

### 1. Steam Guard in the Steam app (once, if it isn't set up yet)

The QR sign-in uses the **Steam Guard mobile authenticator**: the Steam app on your phone that
approves sign-ins. If yours isn't set up, the Steam app's **Steam Guard** tab (the shield) offers
**Add authenticator**.

<img src="assets/steam/01-add-authenticator.png" width="240" alt="Steam app, Steam Guard tab: Add authenticator">

Steam then asks for a **phone number** and sends a code by SMS…

<img src="assets/steam/02-phone-number.png" width="240" alt="Steam app asking for a phone number">

…and first asks you to **confirm by email**: Steam sends a link ("Ajout d'un numéro de
téléphone à votre compte Steam"). Click it, then enter the SMS code in the app.

<img src="assets/steam/03-confirm-email.png" width="240" alt="Steam app: confirm this account change by clicking the link in your email">

> ⚠️ When the authenticator is added, Steam shows a **recovery code** (it starts with an R). Write
> it down somewhere safe: it's how you get back into your account if you lose your phone. It has
> nothing to do with Kids-TaDa.

This is Steam's own account security, done once. Kids-TaDa never sees your phone number, email
or codes.

### 2. Scan the QR code

On Kids-TaDa's **Connexion Steam** page, click **Afficher le QR code**. In the Steam app: **Steam
Guard** tab → the QR scanner. The first time, your phone asks to let the Steam app use the
**camera**. Allow it.

<img src="assets/steam/04-camera-permission.png" width="240" alt="Steam app: this app needs access to the camera to scan a QR code">

Steam may ask you to **scan again "for security purposes"**. That's normal; scan the same code
(or click **Afficher le QR code** for a fresh one if it has expired).

<img src="assets/steam/05-scan-qr.png" width="240" alt="Steam app: for security purposes, please scan the Steam QR code again">

### 3. Approve the sign-in

Steam shows who is asking: **"A mobile app"**, with the place and the internet address it comes
from. **Check that the place is your home**: the request comes from Kids-TaDa on your own network.
Then tap **Sign in to Steam**.

<img src="assets/steam/06-approve-sign-in.png" width="240" alt="Steam app: you scanned a QR code to sign in, a mobile app, Sign in to Steam">

> **Why "a mobile app"?** Kids-TaDa signs in the way the Steam mobile app does, because that is
> the only kind of sign-in Steam lets a device keep and renew on its own. A browser sign-in, for
> example, stops working within a day.

### 4. Connected

Back on Kids-TaDa's page: **Connecté**, with the account name and the date the connection ends.

<img src="assets/steam/07-connected.png" width="360" alt="Kids-TaDa Connexion Steam page: Connecté, valable jusqu'au …">

---

## What Kids-TaDa keeps, and what it can do

| | |
|---|---|
| **What it stores** | A sign-in token from Steam (and nothing else from your account), in one file on the Steam module's own disk on your NAS. Not in `.env`, not in the main Kids-TaDa backend, never in a log. |
| **What it does with it** | Reads your Steam Family (who's a child), reads each child's playtime limits, and raises **today's** limit when a reward is claimed. |
| **What it never does** | Buy anything, read messages, change your password or a child's other settings (store, chat, library…). The module checks after every write that only today's playtime changed. |
| **How long** | About 7 months from the QR scan. Admin's module panel warns 14 days before the end. |
| **Your password** | Never asked, never stored. |
| **Family PIN** | Not needed: the spike showed Steam accepts the change without it. |

The token *could* technically do more than this, because Steam doesn't offer a "playtime only"
permission. That's why it stays on the module's own disk, at home, and why you can revoke it in
one tap.

## Every day, after that

1. A child finishes their list on the kiosk; a 🎮 card appears: *"Tu as gagné 30 min de jeu Steam"*.
2. They tap it. Kids-TaDa reads their limit for today in Steam, adds 30 minutes until midnight, and
   checks Steam really shows the new limit. The card turns into *"C'est activé"*.
3. If anything goes wrong (Steam unreachable, connection expired), the reward is **not lost**: it
   waits in Admin's **À accorder** list, and you add the time yourself in the Steam app.
4. At midnight Steam drops the extra time by itself. Two rewards on one day add up.
5. **On a day where Steam allows no hours** (*None*), the minutes would be useless, so Kids-TaDa
   asks you instead. Admin shows **Décision requise**: *Autoriser quand même aujourd'hui* (opens
   today's hours until midnight, plus the minutes) or *Refuser*. Meanwhile the child's card says
   *Papa ou Maman décide…*, then shows your answer.

The minutes count for **everything** the child plays on Steam: Steam has no per-game limit. The
game a rule names is just a word on the card.

## What your child sees

Next to their name on the kiosk there's a small **🎮**. Tapping it shows *Mon temps de jeu
aujourd'hui*:
- their allowed hours today and today's limit;
- about how long they've already played, and how long is left. It's an estimate for Steam,
  which doesn't report play per day;
- what they can still earn, for example *+30 min de jeu Steam en finissant la liste 2*.

It shows only their own numbers: no account, nothing to change.

## Taking it back

Any of these ends the connection at once:

- In Steam: **Account details → Manage Steam Guard → Sign out of all other devices**.
- Changing your Steam password.
- Removing Kids-TaDa's sign-in from Steam's list of authorized devices.

Kids-TaDa then shows "Connexion Steam expirée" in Admin, and rewards fall back to the **À
accorder** list until you scan a new QR code.

## Renewing from the kiosk

The kiosk's top bar has a small **⚙️**. It turns orange with **🎮⚠️** when the Steam connection
has expired or ends within two weeks. Tap it: *Connexions · Réservé aux parents* shows until
when it's valid and four steps, and **Afficher le QR code** shows the same QR code as the module's page. Scan it
with your Steam app, as in steps 2 to 4 above. No Admin, no computer needed.

**Why that's safe on a child's screen:** the QR code is only a *request*.
- It completes only when someone approves it in their own Steam app, and Kids-TaDa then checks
  that the account is an **adult of the Steam Family that holds your children**.
- If your child scans it with their own Steam app, it's refused (*"seul un compte parent… Rien n'a
  changé"*) and your connection stays as it was.
- The kiosk never opens Admin, and never shows a token or an account name.

## When it asks again

About every 7 months, or after you revoke it: Admin's module panel says *"La connexion Steam
expire dans N jour(s)"* or *"Connexion Steam expirée"*, and the kiosk's ⚙️ turns orange. Tap the
⚙️ on the kiosk (or open the module's `/admin/login` page) and scan a new QR code. Steps 2 to 4 above, about one minute. Steam Guard (step 1) is already done.
