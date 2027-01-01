#!/usr/bin/env python3
"""Start everything the Admin dashboard talks to, with a made-up family and every module on.

    backend/.venv/Scripts/python scripts/admin_demo_backend.py [fr|en|de] [--modules-off | --problems | --empty]

--problems: some modules are down, signed out or without a child, and one was switched off with its sign-in still saved. --empty: no child yet.

To look at Admin with all its pages filled in — on a phone-sized window, for screenshots —
without any account. It is the real backend on :8000 with a fresh temporary database, plus
stand-ins for the optional modules (school 8001, scans 8002, OneDrive 8003, and one on 8010 for
Family Link, Steam and Family Safety) that answer with invented data and forget what they are told.

Never reads the household's .env and never talks to Google, Microsoft, Steam, Pronote or Giphy.
Then run Admin as usual: `pnpm --filter admin dev`, http://localhost:9999.
"""
from __future__ import annotations

import base64
import copy
import json
import os
import random
import socket
import sys
import tempfile
import threading
from datetime import UTC, date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

NOW = datetime.now(UTC)
TODAY = date.today()
WEEKDAY = (TODAY.weekday() + 1) % 7  # Steam's order: 0 = Sunday
PIXEL = base64.b64decode("R0lGODlhAQABAPAAAPWeC////ywAAAAAAQABAAACAkQBADs=")
GOOGLE_WEEK = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def iso(**ago) -> str:
    return (NOW - timedelta(**ago)).isoformat()


# ─── The optional modules' answers ───────────────────────────────────────────────────────────


def screen_use(db, m, rng: random.Random) -> None:
    """Écran stats (ADR-0088): Emma on the tablet, Leo on the tablet and the PC, where Steam and Family Safety see the same game.
    Evenings, more at the weekend, less of it these last weeks. The hours only since 40 days ago."""
    apps = {
        ("child1", "family_link"): [("Vidéos", 9), ("Dessin et coloriage", 5), ("Musique", 3), ("Atelier de pixels", 4), ("Messages", 2)],
        ("child2", "family_link"): [("Vidéos", 4), ("Course de karts", 4), ("Échecs", 1)],
        ("child2", "steam"): [("Ville en briques", 7), ("Course de fusées", 5)],
        ("child2", "family_safety"): [("Ville en briques", 7), ("Course de fusées", 5), ("Navigateur", 2)],
    }
    for provider, name in sorted({(provider, name) for (_, provider), named in apps.items() for name, _ in named}):
        db.add(m.UsageApp(provider=provider, app_id=name, label=name, icon=None))
    now = datetime.now()
    for back in range(75):
        day = TODAY - timedelta(days=back)
        free = day.weekday() in (2, 5, 6)
        for (child, provider), named in apps.items():
            if provider == "family_safety":
                continue  # written with Steam, below
            seconds, per_hour = {}, {}
            for hour, share in ((10, 5), (11, 6), (14, 9), (15, 9), (17, 11), (18, 13), (19, 7), (20, 3)) if free else ((7, 2), (17, 12), (18, 14), (19, 8), (20, 3)):
                if back == 0 and hour > max(now.hour, 11):
                    continue
                for name, weight in named:
                    used = int(share * weight * rng.uniform(0, 1.5) * (16 + back / 12) / (2 if provider == "steam" else 1.6))
                    if rng.random() < 0.65 and used > 40:
                        per_hour[hour, name] = min(used, 1500)
                        seconds[name] = seconds.get(name, 0) + per_hour[hour, name]
            seen = [(provider, 1.0)] + ([("family_safety", 0.94)] if provider == "steam" else [])
            for who, part in seen:
                more = {"Navigateur": rng.randint(120, 900)} if who == "family_safety" else {}
                figures = {k: int(v * part) for k, v in seconds.items()} | more
                for name, value in (figures | {"": sum(figures.values())}).items():
                    db.add(m.UsageDay(child_id=child, day=day, provider=who, app_id=name, seconds=value))
                if back > 40:
                    continue
                sums: dict = {}
                for (hour, name), value in per_hour.items():
                    at = datetime(day.year, day.month, day.day, hour).astimezone(UTC).replace(tzinfo=None)
                    db.add(m.UsageHour(child_id=child, hour=at, provider=who, app_id=name, seconds=int(value * part)))
                    sums[at] = min(3600, sums.get(at, 0) + int(value * part))
                for at, value in sums.items():
                    db.add(m.UsageHour(child_id=child, hour=at, provider=who, app_id="", seconds=value))
    read = datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=6)
    for child in ("child1", "child2"):
        for provider in ("family_link", "family_safety", "steam"):
            linked = (child, provider) in apps
            db.add(m.UsageCheck(child_id=child, provider=provider, state="ok" if linked else "not_linked", read_at=read if linked else None))


def word(text: str, source: str = "builtin", removed: bool = False) -> dict:
    return {"word": text, "source": source, "removed": removed}


def playtime(child: str) -> dict:
    days = [{"day": d, "minutes": m, "hours": h} for d, (m, h) in enumerate([
        (120, {"mode": "range", "from": "10:00", "to": "20:00"}), (0, {"mode": "none"}),
        (30, {"mode": "range", "from": "17:30", "to": "19:30"}), (90, {"mode": "range", "from": "14:00", "to": "20:00"}),
        (30, {"mode": "range", "from": "17:30", "to": "19:30"}), (60, {"mode": "range", "from": "17:00", "to": "21:00"}),
        (None, {"mode": "all"}),
    ])]
    return {"child": child, "limits_on": True, "days": days, "today": {
        "day": WEEKDAY, "minutes": days[WEEKDAY]["minutes"], "playable": True, "locked": False, "extra": None}}


def play_today(path: str) -> dict:
    """How the day stands: Emma's tablet in use, Leo's PC nearly used up and no Steam hours today."""
    if path.startswith("/familylink"):
        return {"hours": {"mode": "range", "from": "06:30", "to": "21:40"}, "limit_minutes": 75, "used_minutes": 30,
                "remaining_minutes": 45, "locked": False}
    if path.startswith("/steam"):
        return {"hours": {"mode": "none"}, "playable": False, "limit_minutes": 0, "played_minutes": 0, "remaining_minutes": 0}
    return {"hours": {"mode": "range", "from": "17:00", "to": "21:00"}, "playable": True, "limit_minutes": 90,
            "played_minutes": 80, "played_is_estimate": True, "remaining_minutes": 10, "locked": "child1" in path}


def family_link(child: str) -> dict:
    return {"child": child, "source": "live", "error": None, "synced_at": NOW.isoformat(), "limits_on": True,
            "resets_at": "03:00", "bedtime_on": True, "days": [{
                "day": day, "slot": f"s{i}", "limited": True, "minutes": 120 if i > 4 else 45,
                "bedtime": {"on": True, "from": "21:40", "to": "06:30", "slot": f"b{i}"},
                "school": {"on": i < 5, "from": "08:00", "to": "16:00"}} for i, day in enumerate(GOOGLE_WEEK)]}


SIGNED_IN = {"configured_children": ["child1", "child2"], "signed_in": True, "sign_in_valid": True,
             "account_name": "demo_parent", "expires_at": (NOW + timedelta(days=90)).isoformat(),
             "cookie_valid": True, "detail": ""}
SUBJECTS = [("Mathématiques", "#2563eb"), ("Français", "#dc2626"), ("Histoire-Géographie", "#d97706"),
            ("Anglais LV1", "#7c3aed"), ("Sciences de la vie et de la Terre", "#059669")]
FOLDERS = ["Maths", "Français", "Histoire-Géographie", "Anglais", "Sciences"]


def scan(i: int, **changes) -> dict:
    return {"id": f"d{i}", "filename": f"2026-12-{20 - i:02d}_17-4{i}-12.pdf", "scanned_at": iso(hours=5 + i * 20),
            "state": "pending", "status": "ready", "child_id": "child1" if i % 2 else "child2",
            "subject": SUBJECTS[i % 5][0], "confidence": 0.93 - i * 0.07, "alternatives": ["Physique-Chimie"],
            "doc_type": "Contrôle", "reasons": ["child child1: Emma (en-tête)", "équation, fraction"],
            "filed_subject": None, "filed_path": None, "trashed_at": None, "purge_at": None} | changes


def filed_file(i: int, at: str) -> dict:
    kind = ("new", "updated", "removed")[i % 3]
    return {"id": 100 - i, "child_id": "child1" if i % 2 else "child2", "kind": kind, "at": at,
            "path": f"Cours/{FOLDERS[i % 5]}/file{i}.docx", "folder": FOLDERS[i % 5],
            "name": f"Exposé sur les volcans d'Auvergne, version {i + 1}.docx", "size": 184_000 + i * 90_000}


# port -> {path: answer}. A path is matched without its query; anything else answers {}.
SCANS_RULES = {
    "children": [{"id": "child1", "name": "Emma", "aliases": ["Emmy", "Emma M."], "forced": False},
                 {"id": "child2", "name": "Leo", "aliases": [], "forced": False}],
    "subjects": [{"name": name, "builtin": True, "customised": i == 0, "language": None,
                  "strong": [word("théorème de Pythagore"), word("équation"), word("Mme Bernard", "custom")],
                  "keywords": [word(w) for w in ("calcul", "fraction", "géométrie", "triangle", "nombre")]
                  + [word("problème", removed=True)]} for i, (name, _) in enumerate(SUBJECTS)],
    "customised": True, "languages": ["fr", "en", "de"]}
MODULES = {
    8001: {
        "/admin/status": [{"child_id": c, "name": n, "school_class": k, "status": s, "detail": d, "homework_total": 24,
                           "last_run_at": iso(minutes=12), "last_success_at": iso(minutes=12), "pending_sync": p}
                          for c, n, k, s, d, p in [("child1", "Emma", "4e B", "ok", "", 0),
                                                   ("child2", "Leo", "CM2", "error", "ConnectionError: timed out", 2)]],
        "/admin/logins": [{"child_id": c, "state": "ok", "type_user": "eleve",
                           "url": "https://demo.index-education.net/pronote/eleve.html"} for c in ("child1", "child2")],
        "/admin/subjects": [{"id": i, "school_year_id": 1, "name": n.upper(), "display_name": n, "color": c,
                             "homework_count": 9 - i} for i, (n, c) in enumerate(SUBJECTS)],
        "/admin/school-years": [
            {"id": 1, "label": "2026–2027", "starts_on": "2026-09-01", "ends_on": "2027-07-05", "is_active": True, "homework_count": 31},
            {"id": 2, "label": "2025–2026", "starts_on": "2025-09-01", "ends_on": "2026-07-05", "is_active": False, "homework_count": 212}],
    },
    8002: {
        "/admin/rules": SCANS_RULES,
        "/admin/documents": [
            scan(0), scan(1, status="needs_child", child_id=None), scan(2, status="needs_subject", subject=None),
            scan(3, state="filed", filed_subject="Français", filed_path="Cours/Français/2026-12-17_17-43-12.pdf"),
            scan(4, state="trashed", trashed_at=iso(days=1), purge_at=iso(days=-29)), scan(5), scan(6)],
        "/admin/courses": {"enabled": True, "ignore": [], "children": [{
            "id": c, "name": n, "folders": FOLDERS, "subjects": [
                {"name": s, "suggested": [FOLDERS[i]], "override": None, "effective": [FOLDERS[i]] if i < 4 else []}
                for i, (s, _) in enumerate(SUBJECTS)]} for c, n in [("child1", "Emma"), ("child2", "Leo")]]},
        "/admin/schema": {"up_to_date": True, "pending": [], "blocked": []},
    },
    8003: {
        "/admin/provider": {"scan_seconds": 300, "children": [
            {"id": c, "name": n, "folder": f"/data/{c}", "exists": True, "baselined": True, "truncated": False, "files": 420}
            for c, n in [("child1", "Emma"), ("child2", "Leo")]]},
        "/admin/files": [filed_file(i, iso(minutes=9 + i * 11)) for i in range(8)],
    },
    8010: {
        **{f"/{m}/admin/status": SIGNED_IN for m in ("steam", "familysafety", "familylink")},
        **{f"/{m}/admin/links": {"links": {"child1": f"{n}1"}, "accounts": [
            {"id": f"{n}1", "name": name("Emma"), "child": True}, {"id": f"{n}2", "name": name("Leo"), "child": True},
            {"id": f"{n}3", "name": name("Alex"), "child": False}]}
           for m, n, name in (("steam", "7656119000000000", lambda _: ""), ("familysafety", "900", str), ("familylink", "100", str))},
        **{f"/{m}/people/{c}/schedule": playtime(c) for m in ("steam", "familysafety") for c in ("child1", "child2")},
        **{f"/familylink/people/{c}/schedule": family_link(c) for c in ("child1", "child2")},
        **{f"/familysafety/people/{c}/apps": {"child": c, "limits_on": c == "child1", "apps": [
            {"id": str(i), "label": label, "icon": None, "state": state, "days": days, "hours": hours}
            for i, (label, state, days, hours) in enumerate([
                ("Minecraft", "limited", [120, 60, 60, 60, 60, 60, 120], False), ("Paint", "limited", [90] * 7, True),
                ("Roblox", "limited", [180, 0, 0, 0, 0, None, 180], False), ("Terraria", "limited", None, False),
                *[(f"Jeu {n}", "blocked", None, False) for n in range(1, 5)], *[(f"Outil {n}", "free", None, False) for n in range(1, 20)]])]}
           for c in ("child1", "child2")},
        **{f"/familylink/people/{c}/catalog": {
            "devices": [{"id": "t1", "label": "Galaxy Tab A9"}, {"id": "p1", "label": "Pixel 8a"}],
            "apps": [{"package": f"app.{a.lower()}", "label": a} for a in ("Minecraft", "YouTube", "Duolingo", "Spotify")]}
           for c in ("child1", "child2")},
        "/familylink/admin/sessions": {"check_seconds": 900, "rotate_seconds": 600, "sessions": [
            {"id": i, "started_at": iso(hours=5 + i * 40), "source": "paste", "ended_at": iso(hours=i * 40) if i else None,
             "end_reason": "check-failed" if i else None, "lasted_minutes": 300 + i * 60, "last_ok_at": iso(minutes=4),
             "refreshable": True, "cookie_count": 21, "rotated": 28, "psidts_renewed": 28, "unchanged": 0, "refused": 0,
             "failed": 1, "events": [{"at": iso(hours=4 + i * 40), "kind": "rotated", "detail": ""}]} for i in range(3)]},
    },
}


# What --problems shows: one module of each kind that needs a parent.
PROBLEMS = {
    "kids-tada-school-pronote": "school_login_broken", "kids-tada-school-schulmanager": "kiosk_reads_pronote",
    "kids-tada-steam": "no_child_linked", "kids-tada-familylink": "familylink_expired", "kids-tada-storage": "no_answer",
    "kids-tada-scanner-classifier": "scan_dir_missing",
}

DELETED: set[int] = set()
FILE_HISTORY = [filed_file(i + 20, iso(days=1 + i)) for i in range(6)]


def delete_history(path: str) -> dict:
    """The two modules with a history: OneDrive's files, Family Link's sign-ins (never the one in use)."""
    every = path.endswith("/history")
    if path.startswith("/admin/files/"):
        DELETED.update(f["id"] for f in FILE_HISTORY if every or path.endswith(f"/{f['id']}"))
    elif path.startswith("/familylink/admin/sessions/"):
        journal = MODULES[8010]["/familylink/admin/sessions"]
        journal["sessions"] = [s for i, s in enumerate(journal["sessions"])
                               if i == 0 or not (every or path.endswith(f"/{s['id']}"))]
    return {"deleted": 1}


def school_login(method: str, path: str, sent: bytes) -> tuple[int, dict]:
    """Connect or disconnect a child: the password "wrong" is refused, any other works."""
    child, school = path.rsplit("/", 1)[1], MODULES[8001]
    if method == "PUT" and json.loads(sent)["password"] == "wrong":
        return 422, {"detail": {"code": "refused", "message": ""}}
    for key in ("/admin/logins", "/admin/status"):
        school[key] = [row for row in school[key] if row["child_id"] != child]
    if method == "PUT":
        school["/admin/logins"].append({"child_id": child, "state": "ok", "type_user": "eleve", "url": ""})
        school["/admin/status"].append({"child_id": child, "name": child, "school_class": "4e B", "status": "ok", "detail": "",
                                        "homework_total": 12, "last_run_at": iso(), "last_success_at": iso(), "pending_sync": 0})
    return 200, {}


class Handler(BaseHTTPRequestHandler):
    def _answer(self) -> None:
        sent = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        path = self.path.split("?")[0]
        code = 200
        body = MODULES[self.server.server_port].get(path, {})
        if path == "/admin/files" and "before=" in self.path:
            body = [f for f in FILE_HISTORY if f["id"] not in DELETED]
        if self.command == "DELETE":
            body = delete_history(path)
        if path.endswith("/today") and self.command == "GET":  # the kiosk's 🎮, and Admin's overview
            body = play_today(path)
        elif path.endswith("/today"):  # Steam and Family Safety answer with the whole schedule
            body = copy.deepcopy(MODULES[8010][path.replace("/today", "/schedule")])
        if self.command != "GET" and path == "/admin/rules":
            body = {"rules": SCANS_RULES, "reclassified": {"checked": 4, "changed": 1}}
        if "/admin/links/" in path:
            links, child = path.rsplit("/", 1)
            body = MODULES[8010][links]
            body["links"].pop(child, None)
            if account := json.loads(sent)["account_id"]:
                body["links"][child] = account
        if path.startswith("/admin/logins/") and self.command != "GET":
            code, body = school_login(self.command, path, sent)
        payload = json.dumps(body).encode()
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _answer

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors()
        self.end_headers()

    def _cors(self) -> None:
        for name in ("Origin", "Methods", "Headers"):
            self.send_header(f"Access-Control-Allow-{name}", "*")

    def log_message(self, *_) -> None:
        pass


class ServerV6(ThreadingHTTPServer):
    address_family = socket.AF_INET6


# ─── The family's database ───────────────────────────────────────────────────────────────────


def seed(db, language: str) -> None:
    from app import models as m
    from app.services import gifs
    from app.services.language import update_language

    rng = random.Random(7)
    naive = NOW.replace(tzinfo=None)
    update_language(db, language)
    db.add(m.TaskSourceSettings(id="global", source="builtin"))

    lists = {
        "child1": [("Matin", "1111111", ["Se brosser les dents 🪥", "S'habiller 👕", "Faire son lit"]),
                   ("Devoirs et cartable", "1111100", ["Préparer le cartable pour demain", "Lire vingt minutes dans son livre"]),
                   ("Soir", "1111111", ["Prendre la douche 🚿", "Mettre le linge sale dans le panier"])],
        "child2": [("Matin", "1111111", ["Se brosser les dents 🪥", "Nourrir le chat 🐈"]),
                   ("Rangement", "0010011", ["Ranger la chambre", "Vider le lave-vaisselle"])],
    }
    for child, child_lists in lists.items():
        for position, (label, days, titles) in enumerate(child_lists):
            list_id = f"{child}-l{position}"
            db.add(m.TaskList(id=list_id, child_id=child, label=label, days=days, position=position, origin="builtin"))
            for i, title in enumerate(titles):
                db.add(m.TaskItem(id=f"{list_id}-t{i}", list_id=list_id, title=title, position=i,
                                  time="07:30" if position == 0 and i == 0 else None))
            for back in range(60):
                day = TODAY - timedelta(days=back)
                if days[day.weekday()] == "0":
                    continue
                done = 1 if back == 0 and position == 0 else 0 if back == 0 else rng.randint(1, len(titles))
                db.add(m.TaskDayCount(child_id=child, list_id=list_id, day=day, label=label, tasks_total=len(titles),
                                      tasks_done=done, updated_at=naive))
                for i in range(done):
                    occurrence = f"{list_id}-t{i}_{day.isoformat()}"
                    at = naive - timedelta(days=back, minutes=5)
                    db.add(m.TaskOccurrence(id=occurrence, child_id=child, google_task_id=f"{list_id}-t{i}",
                                            occurrence_date=day, title=titles[i], completed_at=at))
                    db.add(m.CoinTransaction(child_id=child, task_occurrence_id=occurrence, amount=1,
                                             reason="task_completion", created_at=at))

    for owner, titles in {"child1": [("Une glace chez le glacier", 15), ("Soirée cinéma avec une amie", 60), ("Nouveau livre de la série", 40)],
                          "child2": [("Choisir le repas du samedi soir", 20)],
                          "common": [("Journée au parc d'attractions", 300), ("Soirée pizza en famille", 80)]}.items():
        for i, (title, cost) in enumerate(titles):
            db.add(m.Reward(child_id=owner, title=title, coin_cost=cost, position=i + 1,
                            redeemed_at=naive if i == 2 else None))
    for i in range(12):
        db.add(m.Reward(child_id="common", title=f"Sortie en famille n° {i + 1}", coin_cost=30 + i, position=10 + i,
                        redeemed_at=naive - timedelta(days=7 * (i + 1))))
    for i, (owner, title, cost, back) in enumerate([
        ("child1", "Une place de cinéma", 40, 52), ("child1", "Nouveau livre de la série", 40, 20), ("child2", "Choisir le film", 15, 11),
        ("common", "Soirée pizza en famille", 80, 4), *[("child2", f"Glace n° {n}", 8, 40 - n) for n in range(1, 10)]]):
        db.add(m.RewardPurchase(reward_id=900 + i, owner_id=owner, child_id="child2" if owner == "common" else owner, title=title,
                                coin_cost=cost, purchased_at=naive - timedelta(days=back)))
    for i in range(14):
        db.add(m.CoinBonus(child_id="child1" if i % 2 else "child2", amount=2 + i % 3, time_band="18:00",
                           message="Tu as aidé ta sœur sans qu'on te le demande" if i % 3 == 0 else None,
                           created_at=naive - timedelta(days=13 - i), claimed_at=naive if i % 4 == 1 else None))
        db.add(m.Countdown(child_id="child1" if i % 2 else "child2", label="Éteindre la tablette et venir à table",
                           duration_seconds=900, penalty_coins=3, mode="stop", source="kiosk",
                           started_at=naive - timedelta(days=13 - i),
                           acknowledged_at=naive - timedelta(days=13 - i) if 0 < 13 - i and i % 3 else None,
                           cancelled_at=naive if 13 - i and i % 3 == 0 else None))
        db.add(m.HomeworkCompletion(id=f"hw{i}", child_id="child1", subject=SUBJECTS[i % 5][0], due_date=TODAY + timedelta(days=2),
                                    coins_awarded=1 + i % 2, ahead_of_horizon=bool(i % 2), completed_at=naive - timedelta(days=13 - i)))
    for child, label in [("child1", "La tablette"), ("child1", "Lire une BD au lit"), ("child2", "La console")]:
        db.add(m.SuperStopOption(child_id=child, label=label))

    def rule(child, provider, position, label, device, minutes, bundle=None):
        row = m.ScreenTimeRule(child_id=child, provider=provider, task_list_id=f"{child}-l{position}", task_list_label=label,
                               device=device, minutes=minutes, bundle_id=bundle)
        db.add(row)
        db.flush()
        return row
    tablet = rule("child1", "family_link", 1, "Devoirs et cartable", "Galaxy Tab A9", 30)
    computer = rule("child2", "family_safety", 1, "Rangement", "PC", 45, "b1")
    steam = rule("child2", "steam", 1, "Rangement", "Steam", 45, "b1")
    for i, (r, held) in enumerate([(tablet, None), (steam, "not_playable_today"), *[(tablet, None), (computer, None)] * 4]):
        db.add(m.ScreenTimeReward(rule_id=r.id, child_id=r.child_id, reward_date=TODAY - timedelta(days=i), provider=r.provider,
                                  task_list_id=r.task_list_id, task_list_label=r.task_list_label, device=r.device, minutes=r.minutes,
                                  claimed_at=naive, held_reason=held, granted_at=naive if i > 1 else None))
    for back in range(40):
        db.add(m.PlayTimeDay(child_id="child2", provider="steam", day=TODAY - timedelta(days=back), minutes=rng.randint(0, 90), updated_at=naive))
    screen_use(db, m, random.Random(3))
    # Memory over 100 days: the backend grows, the NAS was short of it once, Steam was off for a week.
    seen = datetime.now(UTC).replace(tzinfo=None)
    sizes = {"nas-available": 1600, "kids-tada-backend": 210, "kids-tada-school-pronote": 72, "kids-tada-scanner-classifier": 71,
             "kids-tada-storage": 59, "kids-tada-familylink": 63, "kids-tada-steam": 62}
    for back in range(100 * 24 * 2):
        days = back / 48
        for name, size in sizes.items():
            if name == "kids-tada-steam" and 20 < days < 27:
                continue
            level = size - (days * 0.6 if name == "kids-tada-backend" else 0) - (900 if name[0] == "n" and 12 < days < 12.2 else 0)
            db.add(m.MemorySample(container=name, taken_at=seen - timedelta(minutes=30 * back + 1), mib=round(level * rng.uniform(0.95, 1.05))))
    # Disk space over 100 days: the main database grows most, with the memory figures and the GIFs beside it.
    mib = 1024 ** 2
    parts = {
        ("nas", "free"): (1_900_000 * mib, -1500 * mib), ("nas", "total"): (3_600_000 * mib, 0),
        ("kids-tada-backend", "kids-tasks.db"): (19 * mib, 0.17 * mib), ("kids-tada-backend", "files"): (mib, 0), ("kids-tada-backend", "gifs"): (520 * mib, 4 * mib), ("kids-tada-backend", "exports"): (59 * mib, 0),
        ("kids-tada-backend", "program"): (246 * mib, 0), ("kids-tada-kiosk-ui", "program"): (84 * mib, 0),
        ("kids-tada-admin-ui", "program"): (86 * mib, 0), ("kids-tada-scanner-scansnap", "program"): (610 * mib, 0),
    }
    for name, file, size in (("school-pronote", "pronote", 1.4), ("scanner-classifier", "classify", 0.9), ("storage", "storage", 0.6),
                             ("familylink", "familylink", 0.09), ("steam", "steam", 0.07), ("familysafety", "familysafety", 0.06)):
        parts[(f"kids-tada-{name}", f"{file}.db")] = (size * mib, size * mib / 400)
        parts[(f"kids-tada-{name}", "program")] = (190 * mib, 0)
    for back in range(100):
        for (name, item), (size, a_day) in parts.items():
            db.add(m.DiskDay(day=TODAY - timedelta(days=back), container=name, item=item, bytes=int(size - a_day * back)))
    for i in range(10):
        child, status = ("child1", "child2")[i % 2], "pending" if i < 6 else "approved"
        db.add(m.GifCandidate(giphy_id=f"g{i}", child_id=child, keyword="chat", title="Chat qui danse", status=status))
        path = (gifs.pending_path if i < 6 else gifs.approved_path)(child, f"g{i}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(PIXEL)
    db.commit()


def main() -> None:
    args = sys.argv[1:]
    language = next((a for a in args if a in ("fr", "en", "de", "nl")), "fr")
    on = "--modules-off" not in args
    problems = PROBLEMS if "--problems" in args else {}

    work = Path(tempfile.mkdtemp(prefix="kids-tada-admin-demo-"))
    env = [f"DATABASE_URL=sqlite:///{(work / 'demo.db').as_posix()}", f"SECRETS_DIR={work.as_posix()}", "MEMORY_SAMPLE_SECONDS=0",
           "DEMO_MODE=true"]
    if on:
        env += [f"{name}_PROVIDER_URL=http://127.0.0.1:8010/{path}" for name, path in
                (("STEAM", "steam"), ("FAMILYLINK", "familylink"), ("FAMILYSAFETY", "familysafety"))]
        env += [f"{name}_PROVIDER_URL=http://127.0.0.1:{port}" for name, port in
                (("HOMEWORK", 8001), ("DOCUMENTS", 8002), ("STORAGE", 8003))]
    (work / ".env").write_text("\n".join(env) + "\n", encoding="utf-8")
    os.environ["KIDS_TADA_ENV_FILE"] = str(work / ".env")
    os.chdir(work)  # out of the repository, so no real token file is ever found

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    import uvicorn
    from app.api import memory as memory_api
    from app.api import modules as modules_api
    from app.db.session import SessionLocal, init_db
    from app.main import app
    from app.services import modules as modules_service
    from app.services.modules import REGISTRY, ModuleStatus

    # Nothing runs in Docker here: say what a household with every module on would see.
    def statuses() -> list[ModuleStatus]:
        out = []
        for spec in REGISTRY:
            state = "up" if not spec.optional else ("up" if on else "off")
            if spec.container.endswith(("watchtower", "<id>")) and state == "up":
                state = "unknown"
            warning = problems.get(spec.container)
            if spec.container.endswith("schulmanager") and not warning:
                state = "off"
            if problems and spec.container == "kids-tada-familysafety":
                state = "off"
            if warning == "no_answer":
                state, warning = "down", None
            out.append(ModuleStatus(container=spec.container, title=spec.title, description=spec.description, optional=spec.optional,
                                    profile=spec.profile, state=state, docs=spec.docs, version="1.150.0", git_sha="0000000", started_at=iso(hours=3),
                                    warning=warning or "", warning_note={"code": warning, "params": {}} if warning else None))
        return out
    modules_api.module_statuses = modules_service.module_statuses = statuses
    if problems:  # Family Safety was switched off, its sign-in still there (ADR-0089)
        from app.services import household
        household._connect_modules = lambda: None  # the addresses above stay
        os.environ["COMPOSE_PROFILES"] = "scan,classify,storage,schulmanager,familylink,steam"
        (work / "familysafety").mkdir()
        (work / "familysafety" / "signin.key").write_text("made up", encoding="utf-8")
    memory_api.nas_total_mib = lambda: 3780

    # No Giphy either: a key starting with « demo » is accepted, any other refused, and nothing is found.
    from app.services import gifs

    def fake_search(api_key: str, *_args, **_kwargs) -> list:
        if not api_key.startswith("demo"):
            raise gifs.GiphyKeyRefusedError
        return []
    gifs.search_giphy = fake_search
    # A second Admin (another worktree) may run beside the usual one, on another port.
    for layer in app.user_middleware:
        if "allow_origin_regex" in layer.kwargs:
            layer.kwargs["allow_origin_regex"] = r"^http://localhost:\d+$"

    init_db()
    if "--empty" not in args:
        from app.models import HouseholdChild
        with SessionLocal() as db:
            db.add_all([
                HouseholdChild(id="child1", name="Emma", color="#8e24aa", position=1),
                HouseholdChild(id="child2", name="Leo", color="#0288d1", position=2, coin_pool="--no-pot" not in args),
            ])
            seed(db, language)
    if on:
        for port in MODULES:
            for server in (ThreadingHTTPServer, ServerV6):  # Windows tries ::1 first for "localhost"
                host = "::1" if server is ServerV6 else "127.0.0.1"
                threading.Thread(target=server((host, port), Handler).serve_forever, daemon=True).start()
    print(f"Admin demo ({language}, modules {'on' if on else 'off'}), data in {work}", flush=True)
    uvicorn.run(app, host="localhost", port=8000, log_level="warning")


if __name__ == "__main__":
    main()
