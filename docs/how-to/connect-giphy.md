# Connect Giphy (celebration GIFs)

When a child ticks a task, the kiosk can show a short, happy GIF. They come from [Giphy](https://giphy.com), and
a parent approves each one first. This needs a **free Giphy key**, once, about 3 minutes.

**It is optional.** Without it, everything else works; there is simply no GIF.

## Connect

On a phone or a computer:

1. Open the [Giphy developer dashboard](https://developers.giphy.com/dashboard/) and create a free account.
2. Tap **Create an API Key**. Choose **API**, not SDK. Give it any name (`Kids Tada`), fill in what it asks,
   accept Giphy's terms, and copy the key.
3. In Admin (`http://<nas>:9999`) → **Famille** → **🎞️ GIFs**, paste the key under **Connexion à Giphy** and tap
   **Connecter**.

**Check it worked:** Kids Tada tries the key with Giphy right away. The steps disappear, and **✓ connecté** shows
at the end of the page. The kiosk's ⚙️ says the same within 5 minutes.

**If it didn't:**

| You see | What to do |
|---|---|
| Giphy refuses this key | Part of it is missing, or it was deleted on Giphy's site. Copy all of it again. |
| The Giphy key no longer works | Giphy cancelled it, or `secrets/database.key` is missing (a database restored without it). Paste a key again. |
| Giphy is not answering | The NAS has no internet, or Giphy is down. Try again later. |
| Giphy accepts no more searches for now | The 100 searches of the hour are used up (see below). Try again in an hour. |

## Get the first GIFs

On the same page:

1. **Mots-clés Giphy:** write a few words per child, separated by spaces. Until you do, Kids Tada looks for
   `cute cats`. Remove every word and save: that child gets no new GIF.
2. **Télécharger maintenant** brings some at once. Otherwise they come every night at 3:00.
3. **GIFs téléchargés, pas encore approuvés:** keep the ones you like, one by one or with **Tout garder** / **Tout supprimer**. Nothing reaches the kiosk without your approval.

You can also set how many GIFs come per child each time (15 to begin with) and how many are kept (300 to begin
with). A free key allows [100 calls an hour](https://developers.giphy.com/docs/api): each search is one call and
brings up to 25 GIFs. Kids Tada never sends more than 100 an hour and shares them between the children, so the
most you can choose is 100 with one child, 50 each with two, 33 with three.

### « Télécharger maintenant » shows an error

| Message | What to do |
|---|---|
| Giphy accepts no more searches | Giphy allows 100 an hour. Wait an hour, or ask for fewer GIFs per download. |
| Giphy isn't connected, or refuses the key | Paste a new key under « Connexion à Giphy ». |
| Giphy doesn't answer, or sent no usable GIF | Try again later. If it lasts, check that the NAS has internet. |
| The GIFs can't be saved on the NAS | Free some space on the NAS. |
| An unexpected error in Kids-TaDa | The reason is in the log: `docker logs --tail 80 kids-tada-backend`. |

## The key

- **It can't be read back.** Admin and the kiosk only learn "connected" or not. To see it, go to Giphy's site, or
  [ask the NAS](../security.md#reading-back-what-is-kept).
- **Where it is:** in Kids Tada's database, on the NAS, **encrypted**. The database file alone, or a backup of it,
  gives nothing away: what opens it is another file, `secrets/database.key`
  ([ADR-0069](../adr/0069-passwords-in-the-database-are-encrypted.md)).
- **To pause:** Connexion à Giphy, at the end of the page, is a switch. Off, no new GIF arrives; the key stays on the NAS, so
  you switch it on again whenever you like. GIFs already kept still show.
- **To change it:** under the switch, open **Clé Giphy** and paste the new one. If Giphy refuses it, the old one
  stays.
- **To forget it:** **Clé Giphy → Effacer la clé** erases it from the NAS. To connect again you paste it again. GIFs already kept stay. To cancel the key itself, delete it on
  Giphy's site.
- **It is never typed on the kiosk**, a child's screen: the ⚙️ there shows the steps and a QR code to this page.

## What the kiosk shows

Never connected, the ⚙️ blinks with 🎞️ until somebody opens it once on that screen, then no more. If Giphy
stops accepting a key that worked, it blinks with 🎞️⚠️ until a new key is pasted, or the key is erased. While paused, it doesn't blink.

## Coming from an older version

The Giphy lines in `.env` (the key, each child's keywords, the numbers of GIFs) are **no longer read**. Before
updating, note the key and the keywords. After, paste them in Admin as above, and delete every `GIPHY` line from
`.env`. GIFs already kept stay.

Why it works this way: [ADR-0068](../adr/0068-giphy-connected-from-admin.md).
