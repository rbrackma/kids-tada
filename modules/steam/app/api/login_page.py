"""The Steam sign-in page, in the household's four languages (ADR-0051). Each `%key%` is a text below."""

from __future__ import annotations

import json

TEXTS: dict[str, dict[str, str]] = {
    "fr": {
        "locale": "fr-FR",
        "title": "Connexion Steam",
        "intro": "Kids-TaDa se connecte au compte <b>parent</b> Steam pour ajouter du temps de jeu aux enfants quand ils ont fini leurs listes. Aucun mot de passe : tu valides avec l’application Steam.",
        "show": "Afficher le QR code",
        "qr": "QR code de connexion Steam",
        "how": "Dans l’application <b>Steam</b> du téléphone (compte parent) : onglet <b>Steam Guard</b> (le bouclier) → <b>scanner un QR code</b> → <b>Approuver</b>.",
        "asking": "Demande à Steam…",
        "waiting": "En attente de ta validation dans l’application Steam…",
        "done": "Connecté : {name} — valable jusqu’au {date}.",
        "parent": "compte parent",
        "refused": "Refusé : seul un compte parent de la famille Steam peut connecter Kids-TaDa.",
        "expired": "Le QR code a expiré. Clique à nouveau sur le bouton.",
        "failed": "Ça n’a pas marché. Réessaie dans quelques minutes.",
    },
    "en": {
        "locale": "en-GB",
        "title": "Steam sign-in",
        "intro": "Kids-TaDa signs in to the <b>parent</b> Steam account to add playtime for the children once they have finished their lists. No password: you approve it in the Steam app.",
        "show": "Show the QR code",
        "qr": "QR code to sign in to Steam",
        "how": "In the <b>Steam</b> app on your phone (parent account): <b>Steam Guard</b> tab (the shield) → <b>Scan a QR code</b> → <b>Approve</b>.",
        "asking": "Asking Steam…",
        "waiting": "Waiting for you to approve in the Steam app…",
        "done": "Connected: {name} — valid until {date}.",
        "parent": "parent account",
        "refused": "Refused: only a parent account of the Steam Family can connect Kids-TaDa.",
        "expired": "The QR code has expired. Click the button again.",
        "failed": "That didn’t work. Try again in a few minutes.",
    },
    "de": {
        "locale": "de-DE",
        "title": "Steam-Anmeldung",
        "intro": "Kids-TaDa meldet sich beim <b>Eltern</b>-Konto von Steam an, um den Kindern Spielzeit zu geben, wenn sie ihre Listen erledigt haben. Kein Passwort: Du bestätigst in der Steam-App.",
        "show": "QR-Code anzeigen",
        "qr": "QR-Code für die Steam-Anmeldung",
        "how": "In der <b>Steam</b>-App auf dem Handy (Elternkonto): Reiter <b>Steam Guard</b> (der Schild) → <b>QR-Code scannen</b> → <b>Bestätigen</b>.",
        "asking": "Frage bei Steam an…",
        "waiting": "Warte auf deine Bestätigung in der Steam-App…",
        "done": "Verbunden: {name} — gültig bis {date}.",
        "parent": "Elternkonto",
        "refused": "Abgelehnt: Nur ein Elternkonto der Steam-Familie kann Kids-TaDa verbinden.",
        "expired": "Der QR-Code ist abgelaufen. Klick noch einmal auf den Knopf.",
        "failed": "Das hat nicht geklappt. Versuch es in ein paar Minuten noch einmal.",
    },
    "nl": {
        "locale": "nl-BE",
        "title": "Aanmelden bij Steam",
        "intro": "Kids-TaDa meldt zich aan bij het Steam-account van een <b>ouder</b> om de kinderen speeltijd te geven als hun lijsten klaar zijn. Geen wachtwoord: je keurt het goed in de Steam-app.",
        "show": "De QR-code tonen",
        "qr": "QR-code om aan te melden bij Steam",
        "how": "In de <b>Steam</b>-app op je gsm (account van de ouder): tabblad <b>Steam Guard</b> (het schild) → <b>QR-code scannen</b> → <b>Goedkeuren</b>.",
        "asking": "Vragen aan Steam…",
        "waiting": "Wachten op je goedkeuring in de Steam-app…",
        "done": "Verbonden: {name} — geldig tot {date}.",
        "parent": "account van de ouder",
        "refused": "Geweigerd: alleen een ouderaccount van het Steam-gezin kan Kids-TaDa verbinden.",
        "expired": "De QR-code is verlopen. Klik nog eens op de knop.",
        "failed": "Dat is niet gelukt. Probeer het over enkele minuten opnieuw.",
    },
}

_PAGE = """<!doctype html>
<html lang="%lang%"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kids-TaDa · %title%</title>
<style>
  body{font-family:system-ui,sans-serif;background:#1b2838;color:#e8eef5;display:flex;justify-content:center;padding:2rem}
  main{max-width:28rem;text-align:center}
  img{background:#fff;border-radius:12px;width:16rem;height:16rem;margin:1rem auto;display:block} img[hidden]{display:none}
  button{font-size:1rem;padding:.7rem 1.4rem;border-radius:10px;border:0;background:#66c0f4;color:#10202f;font-weight:600;cursor:pointer}
  p{line-height:1.45} .muted{color:#9fb2c4;font-size:.9rem} .ok{color:#8bd17c} .err{color:#ff9a8a}
</style></head><body><main>
<h1>%title%</h1>
<p>%intro%</p>
<button id="go">%show%</button>
<img id="qr" alt="%qr%" hidden>
<p id="msg" class="muted"></p>
<p class="muted">%how%</p>
</main><script>
const T = %TEXTS%;
const qr = document.getElementById('qr'), msg = document.getElementById('msg'), go = document.getElementById('go');
let timer = null;
async function post(path) {
  const r = await fetch(path, {method: 'POST'});
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.status);
  return r.json();
}
go.onclick = async () => {
  clearInterval(timer); msg.className = 'muted'; msg.textContent = T.asking;
  try {
    const s = await post('login/start');
    qr.src = s.qr_svg; qr.hidden = false; msg.textContent = T.waiting;
    timer = setInterval(async () => {
      try {
        const p = await post('login/poll');
        if (p.qr_svg) qr.src = p.qr_svg;
        if (p.status === 'done') {
          clearInterval(timer); qr.hidden = true; msg.className = 'ok';
          msg.textContent = T.done.replace('{name}', p.account_name || T.parent).replace('{date}', new Date(p.expires_at).toLocaleDateString(T.locale));
        } else if (p.status === 'refused') {
          clearInterval(timer); qr.hidden = true; msg.className = 'err';
          msg.textContent = T.refused;
        } else if (p.status === 'expired' || p.status === 'idle') {
          clearInterval(timer); qr.hidden = true; msg.className = 'err';
          msg.textContent = T.expired;
        }
      } catch (e) { clearInterval(timer); msg.className = 'err'; msg.textContent = `${T.failed} (${e.message})`; }
    }, 3000);
  } catch (e) { msg.className = 'err'; msg.textContent = `${T.failed} (${e.message})`; }
};
</script></body></html>
"""


def page_language(lang: str | None, accept_language: str | None) -> str:
    """Admin's link says which (`?lang=de`). Opened by hand, the browser's own first known language."""
    wanted = [lang or "", *(accept_language or "").split(",")]
    return next((w.strip()[:2].lower() for w in wanted if w.strip()[:2].lower() in TEXTS), "fr")


def page(language: str) -> str:
    texts = TEXTS[language]
    html = _PAGE.replace("%lang%", language).replace("%TEXTS%", json.dumps(texts, ensure_ascii=False))
    for key, text in texts.items():
        html = html.replace(f"%{key}%", text)
    return html
