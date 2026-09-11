"""Homework display policy and coin rules (ADR-0023).

The provider module is stubbed out entirely — these tests are about *our*
policy (what is visible, what a tick is worth), not about Pronote.
"""

from datetime import date, timedelta

import pytest

from app.core.config import ChildConfig, settings
from app.models import CoinTransaction, HomeworkCompletion
from app.services import homework as homework_service
from app.services.homework import (
    AlreadyCompletedError,
    HomeworkNotFoundError,
    ProviderUnavailableError,
    complete_homework,
    get_homework,
)

TODAY = date(2026, 9, 11)


@pytest.fixture(autouse=True)
def child(monkeypatch):
    monkeypatch.setattr(
        settings,
        "_children",
        [
            ChildConfig(
                id="child1",
                name="Lina",
                task_list_prefix="Lina - ",
                color="#f6bf26",
                credentials_file="c.json",
                token_file="t.json",
            )
        ],
    )
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    monkeypatch.setattr(settings, "homework_base_horizon_days", 1)
    monkeypatch.setattr(settings, "homework_max_extra_days", 7)
    monkeypatch.setattr(settings, "homework_coin_value", 1)
    monkeypatch.setattr(settings, "homework_ahead_bonus_coins", 1)
    monkeypatch.setattr(homework_service, "_today_local", lambda: TODAY)


def item(offset_days: int, subject: str = "FRANCAIS", done: bool = False, id_: str | None = None):
    due = TODAY + timedelta(days=offset_days)
    return {
        "id": id_ or f"hw-{subject}-{offset_days}",
        "subject": subject,
        "color": "#4EC2EE",
        "description": "lire le chapitre 2",
        "due_date": due.isoformat(),
        "done": done,
    }


@pytest.fixture
def provider(monkeypatch):
    """Stub the provider; `posted` records what we told it."""
    state = {"items": [], "posted": []}

    monkeypatch.setattr(homework_service, "_fetch_window", lambda *_a, **_k: state["items"])
    monkeypatch.setattr(
        homework_service,
        "_post",
        lambda path, payload: state["posted"].append((path, payload)) or {"pushed_upstream": True},
    )
    return state


class TestDisplayPolicy:
    def test_tomorrow_is_always_visible_without_asking(self, db, provider):
        provider["items"] = [item(1)]
        view = get_homework(db, "child1")
        assert [i.id for i in view.items] == ["hw-FRANCAIS-1"]
        assert view.revealed_extra_days == 0

    def test_the_next_school_day_is_shown_even_when_tomorrow_is_empty(self, db, provider):
        """TODAY is a Friday: nothing is due Saturday, so Monday's homework is
        what "next day's homework" means, and it must not be hidden behind the
        work-ahead offer."""
        provider["items"] = [item(3, "MATHS")]

        view = get_homework(db, "child1")

        assert [i.id for i in view.items] == ["hw-MATHS-3"]
        assert view.items[0].ahead is False
        assert view.available_beyond == 0

    def test_stretching_to_the_next_school_day_does_not_drag_later_days_in(self, db, provider):
        provider["items"] = [item(3, "MATHS"), item(4, "ANGLAIS")]

        view = get_homework(db, "child1")

        assert [i.id for i in view.items] == ["hw-MATHS-3"]
        assert view.available_beyond == 1

    def test_later_homework_is_hidden_but_counted_as_an_offer(self, db, provider):
        provider["items"] = [item(1), item(3, "MATHS"), item(5, "ANGLAIS")]
        view = get_homework(db, "child1")
        assert [i.id for i in view.items] == ["hw-FRANCAIS-1"]
        assert view.available_beyond == 2

    def test_revealing_more_days_brings_them_into_view(self, db, provider):
        provider["items"] = [item(1), item(3, "MATHS"), item(5, "ANGLAIS")]
        view = get_homework(db, "child1", extra_days=2)
        assert [i.id for i in view.items] == ["hw-FRANCAIS-1", "hw-MATHS-3"]
        assert view.available_beyond == 1

    def test_a_child_cannot_hide_below_the_base_window(self, db, provider):
        provider["items"] = [item(1)]
        view = get_homework(db, "child1", extra_days=0)
        assert len(view.items) == 1

    def test_reveal_is_capped(self, db, provider):
        provider["items"] = [item(1), item(30, "MATHS")]
        view = get_homework(db, "child1", extra_days=60)
        assert view.revealed_extra_days == 7
        assert [i.id for i in view.items] == ["hw-FRANCAIS-1"]

    def test_overdue_homework_is_always_visible(self, db, provider):
        provider["items"] = [item(-3, "MATHS")]
        view = get_homework(db, "child1")
        assert [i.id for i in view.items] == ["hw-MATHS--3"]

    def test_finished_homework_from_the_past_is_not_a_to_do(self, db, provider):
        provider["items"] = [item(-3, "MATHS", done=True), item(-2, "ANGLAIS")]
        view = get_homework(db, "child1")
        # The overdue one still shows; the finished one is history.
        assert [i.id for i in view.items] == ["hw-ANGLAIS--2"]

    def test_already_offered_items_that_are_done_are_not_counted_as_an_offer(self, db, provider):
        provider["items"] = [item(1), item(4, "MATHS", done=True)]
        assert get_homework(db, "child1").available_beyond == 0

    def test_a_child_the_provider_does_not_cover_gets_no_section(self, monkeypatch):
        from app.services.homework import provider_covers_child

        monkeypatch.setattr(
            homework_service,
            "_get",
            lambda *_a, **_k: {"children": [{"id": "child1", "name": "Lina"}]},
        )
        assert provider_covers_child("child1") is True
        assert provider_covers_child("child2") is False

    def test_a_local_tick_wins_over_a_provider_that_has_not_caught_up(self, db, provider):
        provider["items"] = [item(1)]
        db.add(
            HomeworkCompletion(
                id="hw-FRANCAIS-1", child_id="child1", subject="FRANCAIS", due_date=TODAY
            )
        )
        db.commit()
        assert get_homework(db, "child1").items[0].done is True


class TestWorkAheadIncentive:
    def test_homework_inside_the_base_horizon_is_worth_the_plain_value(self, db, provider):
        provider["items"] = [item(1)]
        assert get_homework(db, "child1").items[0].coin_value == 1

    def test_homework_beyond_the_base_window_pays_the_bonus(self, db, provider):
        provider["items"] = [item(1), item(3, "MATHS")]
        ahead = get_homework(db, "child1", extra_days=2).items[1]
        assert ahead.ahead is True
        assert ahead.coin_value == 2

    def test_the_bonus_can_be_switched_off_without_disabling_the_reveal(
        self, db, provider, monkeypatch
    ):
        monkeypatch.setattr(settings, "homework_ahead_bonus_coins", 0)
        provider["items"] = [item(1), item(3, "MATHS")]
        view = get_homework(db, "child1", extra_days=2)
        assert view.items[1].coin_value == 1
        assert view.max_extra_days == 7


class TestCompletion:
    def test_completing_awards_coins_and_tells_the_provider(self, db, provider):
        provider["items"] = [item(1)]

        awarded, balance, today = complete_homework(db, "child1", "hw-FRANCAIS-1")

        assert (awarded, balance, today) == (1, 1, 1)
        assert provider["posted"] == [("/homework/hw-FRANCAIS-1/completion", {"done": True})]

    def test_completing_ahead_awards_the_bonus_and_is_labelled_in_the_ledger(self, db, provider):
        provider["items"] = [item(1), item(4, "MATHS")]

        awarded, balance, _ = complete_homework(db, "child1", "hw-MATHS-4")

        assert (awarded, balance) == (2, 2)
        row = db.query(HomeworkCompletion).one()
        assert row.ahead_of_horizon is True
        assert db.query(CoinTransaction).one().reason == "homework_ahead"

    def test_a_second_tap_does_not_pay_twice(self, db, provider):
        provider["items"] = [item(1)]
        complete_homework(db, "child1", "hw-FRANCAIS-1")

        with pytest.raises(AlreadyCompletedError):
            complete_homework(db, "child1", "hw-FRANCAIS-1")

        assert db.query(CoinTransaction).count() == 1

    def test_homework_the_provider_does_not_offer_is_refused(self, db, provider):
        provider["items"] = [item(1)]
        with pytest.raises(HomeworkNotFoundError):
            complete_homework(db, "child1", "hw-someone-elses")

    def test_no_coins_are_awarded_when_the_provider_rejects_the_tick(
        self, db, provider, monkeypatch
    ):
        provider["items"] = [item(1)]

        def boom(*_a, **_k):
            raise ProviderUnavailableError("down")

        monkeypatch.setattr(homework_service, "_post", boom)

        with pytest.raises(ProviderUnavailableError):
            complete_homework(db, "child1", "hw-FRANCAIS-1")

        assert db.query(CoinTransaction).count() == 0
        assert db.query(HomeworkCompletion).count() == 0
