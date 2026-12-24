"""Time played per game and day, for the backend's stats (ADR-0088). Never a real call to Steam."""

from datetime import date, timedelta

from app.models import GameBaseline
from app.services import games
from app.services import protobuf_lite as pb
from app.services.steam_client import SteamClient
from tests.conftest import CHILD
from tests.test_playtime import api, steam  # noqa: F401 - fixtures

MONDAY = date(2026, 12, 14)


def test_the_totals_per_game_and_their_sum(monkeypatch):
    def entry(who, game, seconds):
        return pb.message(1, [pb.fixed64(1, who), pb.varint(2, game), pb.varint(5, seconds)])

    client = SteamClient(None)
    monkeypatch.setattr(client, "get_family", lambda: {"family_groupid": "7"})
    monkeypatch.setattr(client, "_call", lambda *a: pb.encode([entry(1, 620, 60), entry(1, 400, 30), entry(2, 620, 5)]))
    assert client.get_playtime_games() == {"1": {620: 60, 400: 30}, "2": {620: 5}}
    assert client.get_playtime_totals() == {"1": 90, "2": 5}


def test_a_day_is_the_difference_per_game(db):
    games.ensure_game_baselines(db, "child1", MONDAY - timedelta(days=1), {620: 1000})
    games.ensure_game_baselines(db, "child1", MONDAY, {620: 1600, 400: 300})
    games.ensure_game_baselines(db, "child1", MONDAY, {620: 9999})  # later that day: the first look stays
    now = {620: 1600, 400: 900, 70: 60, 80: 500_000}  # 80: all its past at once, so not today's
    assert games.played_games(db, "child1", MONDAY - timedelta(days=5), MONDAY, now) == {
        "2026-12-13": {620: 600, 400: 300}, "2026-12-14": {400: 600, 70: 60}}


def test_a_day_without_the_next_one_is_left_out_and_old_ones_go(db):
    games.ensure_game_baselines(db, "child1", MONDAY - timedelta(days=20), {620: 1})
    games.ensure_game_baselines(db, "child1", MONDAY - timedelta(days=3), {620: 5})
    games.ensure_game_baselines(db, "child1", MONDAY, {620: 50})
    assert games.played_games(db, "child1", date(2026, 1, 1), MONDAY, {620: 50}) == {"2026-12-14": {}}
    assert db.query(GameBaseline).count() == 2


def test_the_page_gets_names_asked_once_in_the_shop(api, steam, monkeypatch):  # noqa: F811 - fixtures
    asked = []
    monkeypatch.setattr(games, "_ask_the_shop", lambda appid: asked.append(appid) or {620: "Portal 2"}.get(appid))
    steam.totals = {CHILD: {620: 1000}}

    def day():
        from app.services.pause import pause
        pause.forget()
        answer = api.get("/people/child1/usage", params={"since": "2026-12-14"})
        assert answer.status_code == 200, answer.text
        return answer.json()["days"]

    assert day() == [{"day": "2026-12-14", "total_seconds": 0, "apps": []}]
    steam.totals = {CHILD: {620: 1600, 999: 30}}
    assert [(a["id"], a["label"], a["seconds"]) for a in day()[0]["apps"]] == [("620", "Portal 2", 600), ("999", None, 30)]
    day()
    assert asked.count(620) == 1


def test_the_shop_not_answering_costs_only_the_names(api, steam, monkeypatch):  # noqa: F811 - fixtures
    def down(appid):
        raise OSError("down")

    monkeypatch.setattr(games, "_ask_the_shop", down)
    steam.totals = {CHILD: {620: 0}}
    api.get("/people/child1/usage", params={"since": "2026-12-14"})
    from app.services.pause import pause
    pause.forget()
    steam.totals = {CHILD: {620: 90}}
    assert api.get("/people/child1/usage", params={"since": "2026-12-14"}).json()["days"][0]["apps"] == [
        {"id": "620", "label": None, "icon": None, "seconds": 90}]


def test_a_child_steam_tells_nothing_about_starts_no_count(api, steam, db):  # noqa: F811 - fixtures
    steam.totals = {}
    assert api.get("/people/child1/usage", params={"since": "2026-12-14"}).json()["days"][0]["total_seconds"] == 0
    assert db.query(GameBaseline).count() == 0
    steam.totals = None
    assert api.get("/people/nobody/usage", params={"since": "2026-12-14"}).status_code == 422
