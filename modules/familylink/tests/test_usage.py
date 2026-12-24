"""Seconds used per app and day, for the backend's stats (ADR-0088). Never a real call to Google."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.services.familylink_client import parse_usage
from tests.test_app_limits import api, google  # noqa: F401 - fixtures


def used(package, usage, day, month=12):
    return {"appId": {"androidAppPackageName": package}, "usage": usage, "date": {"year": 2026, "month": month, "day": day}}


def test_googles_sessions_are_added_up_per_day():
    answer = {
        "apps": [{"packageName": "video", "title": "Video", "iconUrl": "https://icons.test/v"}],
        "appUsageSessions": [used("video", "600.4s", 24), used("video", "60s", 24), used("gone", "30s", 23), used("video", "0.2s", 23),
                             used("video", "900s", 20), used("video", "?", 24), used("video", "5s", 40), {"usage": "5s"}],
    }
    assert parse_usage(answer, date(2026, 12, 23)) == {
        "2026-12-23": [{"id": "gone", "label": "gone", "icon": None, "seconds": 30}],
        "2026-12-24": [{"id": "video", "label": "Video", "icon": "https://icons.test/v", "seconds": 660}],
    }
    assert parse_usage({}, date(2026, 12, 23)) == {}


def test_today_is_there_with_nothing_used_and_google_is_asked_once(api, google):  # noqa: F811 - fixtures
    today = datetime.now(ZoneInfo(settings.familylink_timezone)).date().isoformat()
    for _ in range(3):
        answer = api.get("/people/child1/usage", params={"since": today}).json()
    assert answer == {"child": "child1", "days": [{"day": today, "total_seconds": 0, "apps": []}]}
    assert google.reads == 1
    assert api.get("/people/nobody/usage", params={"since": today}).status_code == 422
