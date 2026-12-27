"""The Microsoft sign-in page, in the household's four languages (ADR-0051). Each `%key%` is a text below."""

from __future__ import annotations

import html as html_lib
import json

TEXTS: dict[str, dict[str, str]] = {
    "fr": {
        "title": "Connexion Microsoft Family Safety",
        "intro": "Kids-TaDa se connecte au compte Microsoft d’un <b>parent</b> pour ajouter du temps d’ordinateur aux enfants quand ils ont fini leurs listes. Le mot de passe se tape chez Microsoft, jamais ici.",
        "open": "Ouvrir la page de Microsoft",
        "signIn": "Connecte-toi avec le compte du parent.",
        "blank": "Tu arrives sur une <b>page blanche</b> : c’est normal. Copie toute son adresse, en haut du navigateur. Elle commence par",
        "paste": "Colle-la ici, sans attendre : elle ne sert qu’une fois.",
        "address": "Adresse de la page blanche",
        "connect": "Connecter",
        "limits": "Cette connexion n’ouvre que Family Safety : ni les e-mails, ni les fichiers. Pour la couper : account.microsoft.com → Confidentialité → applications et services, ou change le mot de passe.",
        "checking": "Vérification chez Microsoft…",
        "wrongAddress": "Cette adresse n’est pas la bonne : copie celle de la page blanche, juste après la connexion.",
        "failed": "Ça n’a pas marché. Recommence à l’étape 1.",
        "done": "Connecté ! Tu peux fermer cette page.",
        "refused": "Refusé : seul un parent de la famille Microsoft des enfants peut connecter Kids-TaDa. Rien n’a changé.",
        "silent": "Le module ne répond pas. Réessaie plus tard.",
    },
    "en": {
        "title": "Microsoft Family Safety sign-in",
        "intro": "Kids-TaDa signs in to a <b>parent’s</b> Microsoft account to add computer time for the children once they have finished their lists. You type the password on Microsoft’s site, never here.",
        "open": "Open Microsoft’s page",
        "signIn": "Sign in with the parent’s account.",
        "blank": "You land on a <b>blank page</b>: that is normal. Copy its whole address, at the top of the browser. It starts with",
        "paste": "Paste it here right away: it works only once.",
        "address": "Address of the blank page",
        "connect": "Connect",
        "limits": "This sign-in opens only Family Safety: no e-mails, no files. To end it: account.microsoft.com → Privacy → apps and services, or change the password.",
        "checking": "Checking with Microsoft…",
        "wrongAddress": "This is not the right address: copy the one of the blank page, right after signing in.",
        "failed": "That didn’t work. Start again at step 1.",
        "done": "Connected! You can close this page.",
        "refused": "Refused: only a parent of the children’s Microsoft family can connect Kids-TaDa. Nothing has changed.",
        "silent": "The module does not answer. Try again later.",
    },
    "de": {
        "title": "Anmeldung bei Microsoft Family Safety",
        "intro": "Kids-TaDa meldet sich beim Microsoft-Konto eines <b>Elternteils</b> an, um den Kindern Computerzeit zu geben, wenn sie ihre Listen erledigt haben. Das Passwort gibst du bei Microsoft ein, nie hier.",
        "open": "Seite von Microsoft öffnen",
        "signIn": "Melde dich mit dem Konto des Elternteils an.",
        "blank": "Du landest auf einer <b>leeren Seite</b>: Das ist normal. Kopiere ihre ganze Adresse oben im Browser. Sie beginnt mit",
        "paste": "Füge sie gleich hier ein: Sie gilt nur einmal.",
        "address": "Adresse der leeren Seite",
        "connect": "Verbinden",
        "limits": "Diese Anmeldung öffnet nur Family Safety: keine E-Mails, keine Dateien. So beendest du sie: account.microsoft.com → Datenschutz → Apps und Dienste, oder ändere das Passwort.",
        "checking": "Wird bei Microsoft geprüft…",
        "wrongAddress": "Das ist nicht die richtige Adresse: Kopiere die der leeren Seite, direkt nach der Anmeldung.",
        "failed": "Das hat nicht geklappt. Fang noch einmal bei Schritt 1 an.",
        "done": "Verbunden! Du kannst diese Seite schließen.",
        "refused": "Abgelehnt: Nur ein Elternteil der Microsoft-Familie der Kinder kann Kids-TaDa verbinden. Nichts wurde geändert.",
        "silent": "Das Modul antwortet nicht. Versuch es später noch einmal.",
    },
    "nl": {
        "title": "Aanmelden bij Microsoft Family Safety",
        "intro": "Kids-TaDa meldt zich aan bij het Microsoft-account van een <b>ouder</b> om de kinderen computertijd te geven als hun lijsten klaar zijn. Het wachtwoord typ je bij Microsoft, nooit hier.",
        "open": "De pagina van Microsoft openen",
        "signIn": "Meld je aan met het account van de ouder.",
        "blank": "Je komt op een <b>lege pagina</b>: dat is normaal. Kopieer het volledige adres, bovenaan in de browser. Het begint met",
        "paste": "Plak het hier meteen: het werkt maar één keer.",
        "address": "Adres van de lege pagina",
        "connect": "Verbinden",
        "limits": "Deze aanmelding opent alleen Family Safety: geen e-mails, geen bestanden. Zo stop je ze: account.microsoft.com → Privacy → apps en services, of verander het wachtwoord.",
        "checking": "Controleren bij Microsoft…",
        "wrongAddress": "Dit is niet het juiste adres: kopieer dat van de lege pagina, meteen na het aanmelden.",
        "failed": "Dat is niet gelukt. Begin opnieuw bij stap 1.",
        "done": "Verbonden! Je mag deze pagina sluiten.",
        "refused": "Geweigerd: alleen een ouder van het Microsoft-gezin van de kinderen kan Kids-TaDa verbinden. Er is niets veranderd.",
        "silent": "De module antwoordt niet. Probeer het later opnieuw.",
    },
}

_PAGE = """<!doctype html>
<html lang="%lang%"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kids-TaDa · %title%</title>
<style>
  body{font-family:system-ui,sans-serif;background:#0b2a4a;color:#e8eef5;display:flex;justify-content:center;padding:2rem}
  main{max-width:34rem} li{margin:.8rem 0;line-height:1.45}
  a.go,button{display:inline-block;font-size:1rem;padding:.7rem 1.4rem;border-radius:10px;border:0;background:#4cc2ff;color:#0b2a4a;font-weight:600;cursor:pointer;text-decoration:none}
  button:disabled{opacity:.5} input{width:100%;box-sizing:border-box;font-size:1rem;padding:.6rem;border-radius:8px;border:0;margin:.5rem 0}
  .muted{color:#a9bfd4;font-size:.9rem} .ok{color:#8bd17c} .err{color:#ff9a8a}
</style></head><body><main>
<h1>%title%</h1>
<p>%intro%</p>
<ol>
<li><a class="go" href="%AUTHORIZE_URL%" target="_blank" rel="noreferrer">%open%</a><br>
%signIn%</li>
<li>%blank% <code>https://login.live.com/oauth20_desktop.srf?code=</code></li>
<li>%paste%
<form id="f"><input id="a" autocomplete="off" spellcheck="false" aria-label="%address%" required>
<button id="b">%connect%</button></form></li>
</ol>
<p id="msg" class="muted" role="status"></p>
<p class="muted">%limits%</p>
</main><script>
const T = %TEXTS%;
const f = document.getElementById('f'), a = document.getElementById('a'), b = document.getElementById('b'), msg = document.getElementById('msg');
const say = (cls, text) => { msg.className = cls; msg.textContent = text; };
f.onsubmit = async e => {
  e.preventDefault(); b.disabled = true; say('muted', T.checking);
  try {
    const r = await fetch('login', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({address: a.value})});
    const d = await r.json().catch(() => ({}));
    if (r.status === 422) say('err', T.wrongAddress);
    else if (!r.ok) say('err', `${T.failed} (${d.detail || r.status})`);
    else if (d.status === 'done') { a.value = ''; say('ok', T.done); }
    else say('err', T.refused);
  } catch (err) { say('err', T.silent); }
  b.disabled = false;
};
</script></body></html>
"""


def page_language(lang: str | None, accept_language: str | None) -> str:
    """Admin's link says which (`?lang=de`). Opened by hand, the browser's own first known language."""
    wanted = [lang or "", *(accept_language or "").split(",")]
    return next((w.strip()[:2].lower() for w in wanted if w.strip()[:2].lower() in TEXTS), "fr")


def page(language: str, authorize_url: str) -> str:
    texts = TEXTS[language]
    html = _PAGE.replace("%lang%", language).replace("%TEXTS%", json.dumps(texts, ensure_ascii=False))
    for key, text in texts.items():
        html = html.replace(f"%{key}%", text)
    return html.replace("%AUTHORIZE_URL%", html_lib.escape(authorize_url, quote=True))
