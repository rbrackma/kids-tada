"""Disk space, measured from inside each container and kept once a day (ADR-0086)."""
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from app import disk as own
from app.models import DiskDay
from app.services import disk_space
from app.services.disk_space import FREE, NAS, TOTAL, history, read_all, write_down
from app.services.memory import BACKEND, DISK, set_keep_days

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
TODAY = date(2026, 12, 24)
STEAM = "kids-tada-steam"


def test_every_module_measures_the_same_way():
    root = Path(__file__).resolve().parents[3]
    ours = (root / "backend/app/disk.py").read_bytes()
    copies = {path.parents[1].name: path.read_bytes() for path in root.glob("modules/*/app/disk.py")}
    assert set(copies) == {path.parent.name for path in root.glob("modules/*/Dockerfile")}
    assert [name for name, copy in copies.items() if copy.replace(b"\r\n", b"\n") != ours.replace(b"\r\n", b"\n")] == []


def test_a_database_counts_with_what_sqlite_keeps_beside_it(tmp_path, monkeypatch):
    monkeypatch.setattr(own, "program_bytes", lambda: 200)  # not the whole disk of the computer the tests run on
    for name, size in {"steam.db": 100, "steam.db-wal": 20, "secret.key": 3, "gifs/a.gif": 7}.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_bytes(b"x" * size)
    found = own.disk(str(tmp_path))
    assert found["databases"] == {"steam.db": 120} and found["files_bytes"] == 10
    assert own.disk(str(tmp_path / "nothing"))["databases"] == {}


def test_the_program_leaves_out_folders_of_the_nas(monkeypatch):
    """Off Linux there is no such file: a made-up container stands in."""
    tree = {"/": (["app", "proc"], ["init"]), "/app": (["data"], ["main.py", ".env"]), "/app/data": ([], ["steam.db"]), "/proc": ([], ["1"])}
    seen = []

    def walk(top):
        folders, files = tree[top]
        folders = list(folders)
        seen.append(top)
        yield top, folders, files
        for name in folders:
            yield from walk(f"{top.rstrip('/')}/{name}")

    mounts = "\n".join(f"1 0 0:1 / {place} rw - x x rw" for place in ("/", "/proc", "/app/data", "/app/.env"))
    monkeypatch.setattr(own.Path, "read_text", lambda self: mounts)
    monkeypatch.setattr(own.os, "walk", walk)
    monkeypatch.setattr(own.os.path, "join", lambda a, b: f"{a.rstrip('/')}/{b}")
    monkeypatch.setattr(own, "_size", lambda path: 10)
    own.program_bytes.cache_clear()
    try:
        assert own.program_bytes() == 20 and seen == ["/", "/app"]
    finally:
        own.program_bytes.cache_clear()


def test_reads_every_part_that_answers(monkeypatch, tmp_path):
    for name, size in {"gifs/approved/child1/a.gif": 30, "exports/kids-tada-offline-1.zip": 8, "gif.key": 2}.items():
        (tmp_path / "data" / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / "data" / name).write_bytes(b"x" * size)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(disk_space, "disk_urls", lambda: {STEAM: "u1", "kids-tada-familylink": "u2", "kids-tada-admin-ui": "u3"})
    monkeypatch.setattr(own, "program_bytes", lambda: 200)
    (tmp_path / "data" / "kids-tasks.db").write_bytes(b"x" * 50)
    answers = {"u1": {"databases": {"steam.db": 5}, "files_bytes": 1, "program_bytes": None}, "u3": {"version": "1.0.0", "program_bytes": 60}}
    figures = read_all(fetch=answers.get)
    assert figures.pop((NAS, FREE)) > 0 and figures.pop((NAS, TOTAL)) > 0
    assert figures == {
        (BACKEND, "kids-tasks.db"): 50, (BACKEND, "program"): 200,
        (BACKEND, "gifs"): 30, (BACKEND, "exports"): 8, (BACKEND, "files"): 2, (STEAM, "steam.db"): 5, (STEAM, "files"): 1,
        ("kids-tada-admin-ui", "program"): 60,
    }


def test_asks_modules_at_disk_and_web_servers_for_their_version():
    urls = disk_space.disk_urls()
    assert urls["kids-tada-kiosk-ui"].endswith("/version.json")
    assert all(url.endswith(("/disk", "/version.json")) for url in urls.values())


def test_one_figure_a_day_the_last_one(db):
    for size in (100, 130):
        write_down(db, {(STEAM, "steam.db"): size}, today=TODAY)
    write_down(db, {(STEAM, "steam.db"): 90}, today=TODAY - timedelta(days=4000))
    write_down(db, {(STEAM, "steam.db"): 140}, today=TODAY)
    assert [(row.day, row.bytes) for row in db.query(DiskDay).all()] == [(TODAY, 140)]


def test_history_starts_where_the_figures_do(db):
    for back in range(3):
        write_down(db, {(STEAM, "steam.db"): 100 - back}, today=TODAY - timedelta(days=back))
    past = history(db, 90, now=NOW)
    (line,) = past.lines
    assert [size for _, size in line.points] == [98, 99, 100]
    assert past.step_seconds == 86400 and 7 <= (past.end - past.start) / 86400 <= 8
    assert line.points[-1][0] <= past.end


def test_a_long_history_keeps_the_last_figure_of_each_step(db):
    for back in range(1000):
        db.add(DiskDay(day=TODAY - timedelta(days=back), container=STEAM, item="steam.db", bytes=5000 - back))
    db.commit()
    past = history(db, 0, now=NOW)
    assert past.step_seconds == 5 * 86400 and len(past.lines[0].points) == 200
    assert past.lines[0].points[-1][1] == 5000
    assert history(db, 30, now=NOW).step_seconds == 86400 and len(history(db, 30, now=NOW).lines[0].points) == 30


def test_the_address_admin_asks(client):
    body = client.get("/disk/history", params={"days": 30}).json()
    assert {"start", "end", "step_seconds", "measure_seconds", "keep_days", "lines"} == set(body)
    assert client.get("/disk/history", params={"days": -1}).status_code == 422


def test_forgets_after_ninety_days_or_what_the_parent_chose(db):
    def kept():
        return [d.bytes for d in db.query(DiskDay).order_by(DiskDay.day)]

    for back in (120, 91, 90, 20, 0):
        write_down(db, {(STEAM, "steam.db"): back}, TODAY - timedelta(days=back))
    assert kept() == [90, 20, 0]
    set_keep_days(db, 14, DISK)
    write_down(db, {(STEAM, "steam.db"): 1}, TODAY)
    assert kept() == [1]


def test_the_parent_chooses_apart_from_the_memory(client):
    assert client.get("/disk/history").json()["keep_days"] == 90
    assert client.put("/admin/disk/keep-days", json={"keep_days": 14}).status_code == 200
    assert client.get("/disk/history").json()["keep_days"] == 14
    assert client.get("/memory").json()["keep_days"] == 90
    assert client.put("/admin/disk/keep-days", json={"keep_days": 3}).status_code == 422
    client.put("/admin/disk/keep-days", json={"keep_days": 90})
