# How-To: Fix the Google Tasks Connection (or Stop Needing It)

The kiosk links here (QR code) when a child's task lists come from Google Tasks and
the connection to Google stops working. Meanwhile the kiosk keeps showing the tasks from
Kids-TaDa's **local copy** of your Google lists ([ADR-0063](../adr/0063-lists-managed-in-kids-tada-google-tasks-optional.md)),
so the children's routine doesn't stop. Changes made in Google Tasks don't reach the kiosk
until the connection works again.

You have two ways out:

- **Fix the connection** (below), and keep editing chores in the Google Tasks app.
- **Switch to Kids-TaDa lists**: Admin → Famille → 📋 Listes, under the child's name → **Kids-TaDa**. Each child has their own choice. The copy
  becomes your lists as it is: today's ticks, coins, history and screen-time rules carry over.
  From then on you edit lists in Admin, on the home network, and Google isn't needed at all.

## What the kiosk says, and what to do

| The pop-up says | Why | What to do |
|---|---|---|
| **Google rejects the token** | The token expired or was revoked. A Google Cloud app still in **Testing** issues tokens that expire after **7 days**. Changing the Google account's password, or removing Kids-TaDa's access in the account's security settings, revokes it. | Generate the token again ([Test locally, section 3](test-locally.md#3-first-time-oauth-token)) and add it in Admin → Système → 👧 Enfants → the child → **Google Tasks**. To stop it expiring every week, publish the app ([Test locally, section 1](test-locally.md#1-google-tasks-api-credentials), "Choose an access mode"). |
| **The token file can't be found** | The token isn't in `secrets/` any more. | In Admin → Système → 👧 Enfants, touch the child's name, open **Google Tasks**, and add the `token.json` file again. |
| **The Google Tasks API is disabled** | The API was switched off in the Google Cloud project (`Error 403: accessNotConfigured` in the backend logs). | Enable the **Google Tasks API** in the project ([Test locally, section 1](test-locally.md#1-google-tasks-api-credentials)). |
| **Google isn't answering** | The NAS has no internet, or Google is down. Shown after 10 minutes without an answer. | Check the NAS's internet connection. If Google is down, wait: the kiosk shows the copy meanwhile. |

The pop-up disappears on its own at the next poll once Google answers again (within a minute).
It can be closed with **Later**; it comes back after an hour while the problem lasts.

## Check it worked

- Admin → Famille → 📋 Listes: the red "connection isn't working" box is gone, and "Copy of Google
  updated at …" shows a recent time.
- On the kiosk, a change made in Google Tasks appears within a minute.

## Setting the connection up from scratch

See [Get started, step 2](get-started.md#step-2--google-tasks-optional) and
[Test locally, sections 1 and 3](test-locally.md#1-google-tasks-api-credentials).
