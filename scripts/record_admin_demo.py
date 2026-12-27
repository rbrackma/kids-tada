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

# What the family typed, for a visitor who doesn't read French: in English, German and Dutch. The app's own texts come translated already.
WORDS = {
    "Vidéos": ("Videos", "Videos", "Video’s"), "Dessin et coloriage": ("Drawing", "Malen", "Tekenen"), "Musique": ("Music", "Musik", "Muziek"),
    "Atelier de pixels": ("Pixel workshop", "Pixelwerkstatt", "Pixelatelier"), "Messages": ("Messages", "Nachrichten", "Berichten"), "Course de karts": ("Kart race", "Kartrennen", "Kartrace"),
    "Échecs": ("Chess", "Schach", "Schaken"), "Ville en briques": ("Brick town", "Klötzchenstadt", "Blokjesstad"), "Course de fusées": ("Rocket race", "Raketenrennen", "Raketrace"),
    "Navigateur": ("Browser", "Browser", "Browser"),
    "Matin": ("Morning", "Morgen", "Ochtend"), "Soir": ("Evening", "Abend", "Avond"), "Rangement": ("Tidying up", "Aufräumen", "Opruimen"),
    "Devoirs et cartable": ("Homework and school bag", "Hausaufgaben und Schulranzen", "Huiswerk en boekentas"),
    "Se brosser les dents 🪥": ("Brush your teeth 🪥", "Zähne putzen 🪥", "Tanden poetsen 🪥"), "S'habiller 👕": ("Get dressed 👕", "Anziehen 👕", "Aankleden 👕"),
    "Faire son lit": ("Make your bed", "Bett machen", "Je bed opmaken"), "Préparer le cartable pour demain": ("Pack tomorrow's school bag", "Schulranzen für morgen packen", "Boekentas voor morgen maken"),
    "Lire vingt minutes dans son livre": ("Read for twenty minutes", "Zwanzig Minuten lesen", "Twintig minuten lezen"), "Prendre la douche 🚿": ("Take a shower 🚿", "Duschen 🚿", "Douchen 🚿"),
    "Mettre le linge sale dans le panier": ("Put dirty clothes in the basket", "Schmutzwäsche in den Korb legen", "Vuile was in de mand doen"),
    "Nourrir le chat 🐈": ("Feed the cat 🐈", "Die Katze füttern 🐈", "De kat eten geven 🐈"), "Ranger la chambre": ("Tidy your room", "Zimmer aufräumen", "Je kamer opruimen"),
    "Vider le lave-vaisselle": ("Empty the dishwasher", "Spülmaschine ausräumen", "De vaatwasser leegmaken"), "Une glace chez le glacier": ("Ice cream in town", "Ein Eis in der Eisdiele", "Een ijsje bij het ijssalon"),
    "Soirée cinéma avec une amie": ("Cinema with a friend", "Kinoabend mit einer Freundin", "Naar de cinema met een vriendin"), "Nouveau livre de la série": ("Next book of the series", "Neues Buch der Reihe", "Nieuw boek van de reeks"),
    "Choisir le repas du samedi soir": ("Choose Saturday's dinner", "Das Samstagsessen aussuchen", "Het eten van zaterdagavond kiezen"), "Choisir le film": ("Choose the film", "Den Film aussuchen", "De film kiezen"),
    "Journée au parc d'attractions": ("A day at the theme park", "Ein Tag im Freizeitpark", "Een dag in het pretpark"), "Soirée pizza en famille": ("Family pizza night", "Pizzaabend mit der Familie", "Pizza-avond met het gezin"),
    "Une place de cinéma": ("A cinema ticket", "Eine Kinokarte", "Een ticket voor de cinema"), "La tablette": ("The tablet", "Das Tablet", "De tablet"), "La console": ("The console", "Die Konsole", "De console"),
    "Lire une BD au lit": ("Reading comics in bed", "Comics im Bett lesen", "Een strip lezen in bed"), "Éteindre la tablette et venir à table": ("Switch the tablet off and come to dinner", "Tablet aus und zu Tisch kommen", "De tablet uitzetten en aan tafel komen"),
    "Tu as aidé ta sœur sans qu'on te le demande": ("You helped your sister without being asked", "Du hast deiner Schwester geholfen, ohne dass jemand fragen musste", "Je hebt je zus geholpen zonder dat iemand het vroeg"),
    "Mathématiques": ("Maths", "Mathematik", "Wiskunde"), "Français": ("French", "Französisch", "Frans"), "Histoire-Géographie": ("History", "Geschichte", "Geschiedenis"),
    "Anglais LV1": ("English", "Englisch", "Engels"), "Anglais": ("English", "Englisch", "Engels"), "Sciences de la vie et de la Terre": ("Science", "Biologie", "Biologie"),
    "Physique-Chimie": ("Physics", "Physik", "Fysica"), "Contrôle": ("Test", "Klassenarbeit", "Toets"), "chat": ("cat", "Katze", "kat"), "Chat qui danse": ("Dancing cat", "Tanzende Katze", "Dansende kat"),
    "équation": ("equation", "Gleichung", "vergelijking"), "équation, fraction": ("equation, fraction", "Gleichung, Bruch", "vergelijking, breuk"), "géométrie": ("geometry", "Geometrie", "meetkunde"),
    "problème": ("problem", "Textaufgabe", "vraagstuk"), "théorème de Pythagore": ("Pythagoras' theorem", "Satz des Pythagoras", "stelling van Pythagoras"), "calcul": ("sum", "Rechnung", "berekening"),
    "nombre": ("number", "Zahl", "getal"),
}
STARTS = {"Sortie en famille n° ": ("Family outing no. ", "Familienausflug Nr. ", "Uitstap met het gezin nr. "), "Glace n° ": ("Ice cream no. ", "Eis Nr. ", "IJsje nr. "),
          "Exposé sur les volcans d'Auvergne, version ": ("Talk on volcanoes, version ", "Referat über Vulkane, Version ", "Spreekbeurt over vulkanen, versie "),
          "Cours/Français/": ("Lessons/French/", "Unterricht/Französisch/", "Lessen/Frans/"), "Cours/Histoire-Géographie/": ("Lessons/History/", "Unterricht/Geschichte/", "Lessen/Geschiedenis/")}


def translated(value: object, language: str) -> object:
    if language == "fr":
        return value
    if isinstance(value, list):
        return [translated(v, language) for v in value]
    if isinstance(value, dict):
        return {k: translated(v, language) for k, v in value.items()}
    if not isinstance(value, str):
        return value
    which = ("en", "de", "nl").index(language)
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
            for language in ("fr", "en", "de", "nl"):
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
