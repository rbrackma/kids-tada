#!/usr/bin/env python3
"""Record what Admin's pages ask for, with the made-up family of admin_demo_backend.py, for the « try Admin » demo.

    python scripts/record_admin_demo.py          # needs Playwright (pip install playwright)

Opens every page of Admin once per language and keeps the answers in frontend/apps/admin/src/demo/<language>.json. The demo
(`vite --mode demo`) plays them back in the browser, without a backend. Run it again when a page asks for something new.
Never reads the household's .env and never talks to an outside service (see admin_demo_backend.py).
"""
import json
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ADMIN = ROOT / "frontend/apps/admin"
PYTHON = next(p for p in (ROOT / "backend/.venv/Scripts/python.exe", ROOT / "backend/.venv/bin/python") if p.exists())
PAGES = {
    "today": [""],
    "family": ["tasks", "heroes", "screen", "screen/screens", "screen/stats", "screen/familylink", "screen/family-safety", "screen/steam", "incentives", "coins",
               "lists", "lists/child1", "lists/child2", "stats", "gifs"],
    "homework": ["school", "school/child1", "school/child2", "grades"],
    "documents": ["scans", "rules", "files"],
    "system": ["children", "security", "language", "faq", "modules", "memory", "data", "requirements", "connections", "offline", "debug", "install"],
}

# What the family typed, for a visitor who doesn't read French. The app's own texts come translated already.
WORDS = {
    "Vidéos": ("Videos", "Videos"), "Dessin et coloriage": ("Drawing", "Malen"), "Musique": ("Music", "Musik"),
    "Atelier de pixels": ("Pixel workshop", "Pixelwerkstatt"), "Messages": ("Messages", "Nachrichten"), "Course de karts": ("Kart race", "Kartrennen"),
    "Échecs": ("Chess", "Schach"), "Ville en briques": ("Brick town", "Klötzchenstadt"), "Course de fusées": ("Rocket race", "Raketenrennen"),
    "Navigateur": ("Browser", "Browser"),
    "Matin": ("Morning", "Morgen"), "Soir": ("Evening", "Abend"), "Rangement": ("Tidying up", "Aufräumen"),
    "Devoirs et cartable": ("Homework and school bag", "Hausaufgaben und Schulranzen"),
    "Se brosser les dents 🪥": ("Brush your teeth 🪥", "Zähne putzen 🪥"), "S'habiller 👕": ("Get dressed 👕", "Anziehen 👕"),
    "Faire son lit": ("Make your bed", "Bett machen"), "Préparer le cartable pour demain": ("Pack tomorrow's school bag", "Schulranzen für morgen packen"),
    "Lire vingt minutes dans son livre": ("Read for twenty minutes", "Zwanzig Minuten lesen"), "Prendre la douche 🚿": ("Take a shower 🚿", "Duschen 🚿"),
    "Mettre le linge sale dans le panier": ("Put dirty clothes in the basket", "Schmutzwäsche in den Korb legen"),
    "Nourrir le chat 🐈": ("Feed the cat 🐈", "Die Katze füttern 🐈"), "Ranger la chambre": ("Tidy your room", "Zimmer aufräumen"),
    "Vider le lave-vaisselle": ("Empty the dishwasher", "Spülmaschine ausräumen"), "Une glace chez le glacier": ("Ice cream in town", "Ein Eis in der Eisdiele"),
    "Soirée cinéma avec une amie": ("Cinema with a friend", "Kinoabend mit einer Freundin"), "Nouveau livre de la série": ("Next book of the series", "Neues Buch der Reihe"),
    "Choisir le repas du samedi soir": ("Choose Saturday's dinner", "Das Samstagsessen aussuchen"), "Choisir le film": ("Choose the film", "Den Film aussuchen"),
    "Journée au parc d'attractions": ("A day at the theme park", "Ein Tag im Freizeitpark"), "Soirée pizza en famille": ("Family pizza night", "Pizzaabend mit der Familie"),
    "Une place de cinéma": ("A cinema ticket", "Eine Kinokarte"), "La tablette": ("The tablet", "Das Tablet"), "La console": ("The console", "Die Konsole"),
    "Lire une BD au lit": ("Reading comics in bed", "Comics im Bett lesen"), "Éteindre la tablette et venir à table": ("Switch the tablet off and come to dinner", "Tablet aus und zu Tisch kommen"),
    "Tu as aidé ta sœur sans qu'on te le demande": ("You helped your sister without being asked", "Du hast deiner Schwester geholfen, ohne dass jemand fragen musste"),
    "Mathématiques": ("Maths", "Mathematik"), "Français": ("French", "Französisch"), "Histoire-Géographie": ("History", "Geschichte"),
    "Anglais LV1": ("English", "Englisch"), "Anglais": ("English", "Englisch"), "Sciences de la vie et de la Terre": ("Science", "Biologie"),
    "Physique-Chimie": ("Physics", "Physik"), "Contrôle": ("Test", "Klassenarbeit"), "chat": ("cat", "Katze"), "Chat qui danse": ("Dancing cat", "Tanzende Katze"),
    "équation": ("equation", "Gleichung"), "équation, fraction": ("equation, fraction", "Gleichung, Bruch"), "géométrie": ("geometry", "Geometrie"),
    "problème": ("problem", "Textaufgabe"), "théorème de Pythagore": ("Pythagoras' theorem", "Satz des Pythagoras"), "calcul": ("sum", "Rechnung"),
    "nombre": ("number", "Zahl"),
}
STARTS = {"Sortie en famille n° ": ("Family outing no. ", "Familienausflug Nr. "), "Glace n° ": ("Ice cream no. ", "Eis Nr. "),
          "Exposé sur les volcans d'Auvergne, version ": ("Talk on volcanoes, version ", "Referat über Vulkane, Version "),
          "Cours/Français/": ("Lessons/French/", "Unterricht/Französisch/"), "Cours/Histoire-Géographie/": ("Lessons/History/", "Unterricht/Geschichte/")}


def translated(value: object, language: str) -> object:
    if language == "fr":
        return value
    if isinstance(value, list):
        return [translated(v, language) for v in value]
    if isinstance(value, dict):
        return {k: translated(v, language) for k, v in value.items()}
    if not isinstance(value, str):
        return value
    which = ("en", "de").index(language)
    if value in WORDS:
        return WORDS[value][which]
    return next((new[which] + value[len(old):] for old, new in STARTS.items() if value.startswith(old)), value)


def wait_for(url: str) -> None:
    for _ in range(100):
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except OSError:
            time.sleep(0.3)
    raise SystemExit(f"{url} doesn't answer")


def record(browser, language: str) -> None:
    asked = {f"/{what}/history?days={days}" for what in ("memory", "disk") for days in (0, 1, 7, 30, 90, 365)}
    asked |= {f"/stats?who={who}&period={period}&date={date.today()}" for who in ("family", "child1", "child2") for period in ("week", "month", "year")}
    asked |= {f"/children/{child}/usage?period={period}" for child in ("child1", "child2") for period in ("day", "week", "month")}
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.on("request", lambda r: asked.add(r.url.split("/api", 1)[1]) if r.method == "GET" and ":9999/api/" in r.url else None)
    page.goto("http://localhost:9999/")
    page.wait_for_timeout(2500)
    for tab, subs in PAGES.items():
        for sub in subs:
            page.evaluate("where => { location.hash = where }", f"{tab}/{sub}".rstrip("/"))
            page.wait_for_timeout(450)
    page.close()

    def answer(path: str) -> object:
        try:
            with urllib.request.urlopen(f"http://localhost:9999/api{path}", timeout=20) as response:
                return json.load(response) if "json" in response.headers.get("content-type", "") else None
        except OSError:  # a page asks for some things only to find out that they aren't there
            return None

    with ThreadPoolExecutor(6) as pool:
        answers = {path: found for path, found in zip(sorted(asked), pool.map(answer, sorted(asked)), strict=True) if found is not None}
    target = ADMIN / f"src/demo/{language}.json"
    target.write_text(json.dumps({"day": date.today().isoformat(), "answers": translated(answers, language)}, ensure_ascii=False,
                                 separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(language, len(answers), "answers", target.stat().st_size // 1024, "KB")


def main() -> None:
    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    vite = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--strictPort"], cwd=ADMIN, **quiet)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for language in ("fr", "en", "de"):
                backend = subprocess.Popen([str(PYTHON), str(ROOT / "scripts/admin_demo_backend.py"), language, "--no-pot"], cwd=ROOT, **quiet)
                try:
                    wait_for("http://localhost:9999/api/health")
                    record(browser, language)
                finally:
                    backend.terminate()
                    backend.wait()
            browser.close()
    finally:
        vite.terminate()


if __name__ == "__main__":
    main()
