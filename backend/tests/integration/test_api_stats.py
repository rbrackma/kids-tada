"""GET /stats and GET /stats.csv (ADR-0064, step 2)."""
from datetime import date, datetime

from app.models import RewardPurchase
from app.services import stats as stats_service


def _with_db(monkeypatch, db):
    from app.core.config import ChildConfig, settings
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "Lina", "", "#000000", "t.json"),
    ])
    real = stats_service.stats

    def in_this_thread(_db, who, period, day=None):
        # The test database is in memory, one per thread: work the figures out here, in the
        # test's thread, then hand them to the endpoint.
        return answers[(who, period)]

    answers = {}
    monkeypatch.setattr(stats_service, "stats", in_this_thread)
    return lambda who, period, day: answers.__setitem__((who, period), real(db, who, period, day))


def test_json_figures_for_a_period(client, db, monkeypatch):
    prepare = _with_db(monkeypatch, db)
    prepare("child1", "week", date(2026, 12, 16))
    body = client.get("/stats", params={"who": "child1", "period": "week", "date": "2026-12-16"}).json()
    assert body["current"]["period"]["start"] == "2026-12-14"
    assert body["previous"]["period"]["start"] == "2026-12-07"


def test_unknown_child_and_period(client, db, monkeypatch):
    from app.core.config import ChildConfig, settings
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "Lina", "", "#000000", "t.json"),
    ])
    assert client.get("/stats", params={"who": "nobody"}).status_code == 404
    assert client.get("/stats", params={"period": "decade"}).status_code == 422


def test_csv_download_never_starts_a_cell_with_a_formula(client, db, monkeypatch):
    prepare = _with_db(monkeypatch, db)
    db.add(RewardPurchase(reward_id=1, owner_id="child1", child_id="child1", title="Cinéma", coin_cost=30,
                          purchased_at=datetime(2026, 12, 16, 12)))
    db.commit()
    prepare("child1", "week", date(2026, 12, 16))
    response = client.get("/stats.csv", params={"who": "child1", "period": "week", "date": "2026-12-16"})
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert "reward 2026-12-16: Cinéma,30," in response.text
    assert "coins_earned,0,0" in response.text


def test_cell_guard():
    from app.api.stats import _cell
    assert _cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert _cell("@sum") == "'@sum"
    assert _cell(-5) == "-5"
    assert _cell("Cinéma") == "Cinéma"


def test_year_review_answers_and_refuses(client, monkeypatch):
    from app.core.config import ChildConfig, settings
    from app.services import year_review as year_review_service
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "Lina", "", "#000000", "t.json"),
    ])
    assert client.get("/stats/year-review", params={"who": "nobody"}).status_code == 404
    assert client.get("/stats/year-review", params={"who": "family"}).status_code == 404
    assert client.get("/stats/year-review", params={"who": "child1", "period": "week"}).status_code == 422
    asked = []
    monkeypatch.setattr(year_review_service, "year_review", lambda _db, *args: asked.append(args) or {"child": "child1"})
    assert client.get("/stats/year-review", params={"who": "child1", "date": "2025-05-01"}).json() == {"child": "child1"}
    assert asked == [("child1", "year", date(2025, 5, 1))]
