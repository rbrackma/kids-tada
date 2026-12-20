"""The records ADR-0064's family stats need (step 1): a reward's title and price at purchase,
each day's task count per list, and minutes played per day copied from the Steam module."""
from datetime import date

import httpx
import pytest

from app.models import PlayTimeDay, Reward, RewardPurchase, TaskDayCount


def _children(monkeypatch):
    from app.core.config import ChildConfig, settings
    monkeypatch.setitem(settings.__pydantic_private__, "_children", [
        ChildConfig("child1", "Lina", "", "#000000", "c.json", "t.json"),
        ChildConfig("child2", "Hugo", "", "#000000", "c.json", "t.json"),
    ])


class TestRewardPurchases:
    def test_a_purchase_keeps_the_title_and_price_of_that_day(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import (
            create_reward,
            redeem_reward,
            undo_redeem_reward,
            update_reward,
        )

        reward = create_reward(db, "child1", title="Cinéma", coin_cost=30)
        redeem_reward(db, reward.id)
        undo_redeem_reward(db, reward.id)
        update_reward(db, reward.id, title="Cinéma + pop-corn", coin_cost=40)
        redeem_reward(db, reward.id)

        purchases = db.query(RewardPurchase).order_by(RewardPurchase.id).all()
        assert [(p.title, p.coin_cost, p.child_id, p.owner_id) for p in purchases] == [
            ("Cinéma", 30, "child1", "child1"),
            ("Cinéma + pop-corn", 40, "child1", "child1"),
        ]
        assert purchases[0].undone_at is not None and purchases[1].undone_at is None
        assert db.get(Reward, reward.id).title == "Cinéma + pop-corn"

    def test_undoing_a_purchase_made_before_the_record_existed_still_works(self, db, monkeypatch):
        _children(monkeypatch)
        from app.services.rewards import create_reward, redeem_reward, undo_redeem_reward

        reward = create_reward(db, "child1", title="Glace", coin_cost=5)
        redeem_reward(db, reward.id)
        db.query(RewardPurchase).delete()  # as if bought before ADR-0064
        db.commit()

        undo_redeem_reward(db, reward.id)
        assert db.get(Reward, reward.id).redeemed_at is None


class TestTaskDayCounts:
    DAY = date(2026, 12, 20)

    def _tasks(self, done):
        titles = [("l1", "Avant de jouer"), ("l1", "Avant de jouer"), ("l1", "Avant de jouer"), ("l2", "Le soir")]
        return [{"section_id": lid, "section_label": label, "completed": i < done}
                for i, (lid, label) in enumerate(titles)]

    def test_counts_each_list_and_updates_them_during_the_day(self, db):
        from app.services.stats_records import record_task_day_counts

        record_task_day_counts(db, "child1", self.DAY, self._tasks(done=0))
        record_task_day_counts(db, "child1", self.DAY, self._tasks(done=2))

        rows = {r.list_id: r for r in db.query(TaskDayCount).all()}
        assert (rows["l1"].label, rows["l1"].tasks_total, rows["l1"].tasks_done) == ("Avant de jouer", 3, 2)
        assert (rows["l2"].tasks_total, rows["l2"].tasks_done) == (1, 0)

    def test_a_list_gone_later_in_the_day_keeps_what_was_seen(self, db):
        from app.services.stats_records import record_task_day_counts

        record_task_day_counts(db, "child1", self.DAY, self._tasks(done=1))
        record_task_day_counts(db, "child1", self.DAY, self._tasks(done=1)[:3])
        assert db.get(TaskDayCount, ("child1", "l2", self.DAY)).tasks_total == 1

    def test_never_breaks_the_tasks_it_rides_along_with(self, db, monkeypatch):
        from app.services import stats_records

        def boom(*_):
            raise RuntimeError("disk full")

        monkeypatch.setattr(stats_records, "record_task_day_counts", boom)
        stats_records.record_task_day_counts_best_effort(db, "child1", self.DAY, self._tasks(done=1))


class _Response:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body

    @property
    def is_error(self):
        return self.status_code >= 400

    def json(self):
        return self._body


class TestSteamPlayTime:
    TODAY = date(2026, 12, 20)

    @pytest.fixture
    def module(self, monkeypatch):
        _children(monkeypatch)
        from app.core.config import settings
        monkeypatch.setattr(settings, "steam_provider_url", "http://steam:8005")
        answers = {}
        calls = []

        def fake_get(url, params=None, timeout=None):
            calls.append((url, params))
            answer = answers.get(url.split("/people/")[1].split("/")[0])
            if isinstance(answer, Exception):
                raise answer
            return answer
        monkeypatch.setattr(httpx, "get", fake_get)
        return answers, calls

    def test_copies_the_days_and_updates_a_changed_one(self, db, module):
        from app.services.stats_records import sync_steam_play_time

        answers, calls = module
        answers["child1"] = _Response(200, [{"day": "2026-12-18", "minutes": 45}, {"day": "2026-12-19", "minutes": 0}])
        answers["child2"] = _Response(422, {"detail": "not linked"})
        assert sync_steam_play_time(db, self.TODAY) == 2
        assert calls[0][1] == {"since": "2026-12-06"}

        answers["child1"] = _Response(200, [{"day": "2026-12-18", "minutes": 50}, {"day": "2026-12-19", "minutes": 0}])
        assert sync_steam_play_time(db, self.TODAY) == 1
        assert db.get(PlayTimeDay, ("child1", "steam", date(2026, 12, 18))).minutes == 50
        assert db.query(PlayTimeDay).filter(PlayTimeDay.child_id == "child2").count() == 0

    def test_a_module_down_is_skipped_until_next_time(self, db, module):
        from app.services.stats_records import sync_steam_play_time

        answers, _ = module
        answers["child1"] = httpx.ConnectError("refused")
        answers["child2"] = _Response(500)
        assert sync_steam_play_time(db, self.TODAY) == 0

    def test_does_nothing_without_the_steam_module(self, db, monkeypatch):
        _children(monkeypatch)
        from app.core.config import settings
        from app.services.stats_records import sync_steam_play_time
        monkeypatch.setattr(settings, "steam_provider_url", "")
        assert sync_steam_play_time(db, self.TODAY) == 0
