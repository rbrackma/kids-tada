"""Homework display policy and coin rules (ADR-0023).

The provider module is stubbed out entirely — these tests are about *our*
policy (what is visible, what a tick is worth), not about Pronote.
"""

from datetime import date, timedelta

import pytest

from app.core.config import ChildConfig, settings
from app.models import CoinTransaction, HomeworkCompletion
from app.services import homework as homework_service
from app.services.coins import get_balance
from app.services.homework import (
    AlreadyCompletedError,
    AlreadyUndoneError,
    HomeworkNotFoundError,
    HomeworkNotOwnedError,
    ProviderUnavailableError,
    complete_homework,
    get_homework,
    set_ahead_bonus,
    undo_homework,
)

TODAY = date(2026, 9, 11)


@pytest.fixture(autouse=True)
def child(monkeypatch):
    monkeypatch.setitem(
        settings.__pydantic_private__,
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
        "pending_sync": False,
    }


@pytest.fixture
def provider(monkeypatch):
    """Stub the provider; `posted` records what we told it.

    `_post` mirrors the real module: a completion is recorded locally before
    the call returns, so the next fetch reports it as done with nothing
    queued. A stub that ignored the write would look exactly like an upstream
    un-tick and trip the ADR-0024 reconciliation.
    """
    state = {"items": [], "posted": []}

    def post(path: str, payload: dict) -> dict:
        state["posted"].append((path, payload))
        homework_id = path.split("/")[2]
        for raw in state["items"]:
            if raw["id"] == homework_id:
                raw["done"] = payload["done"]
                raw["pending_sync"] = False
        return {"pushed_upstream": True}

    monkeypatch.setattr(homework_service, "_fetch_window", lambda *_a, **_k: state["items"])
    monkeypatch.setattr(homework_service, "_post", post)
    return state


class TestDisplayPolicy:
    def test_links_pass_through_and_default_to_empty(self, db, provider):
        with_links = item(1, "SVT")
        with_links["links"] = ["https://youtu.be/xyz", 42]  # junk entries are dropped
        provider["items"] = [with_links, item(1)]  # the second omits `links` entirely

        view = get_homework(db, "child1")

        links = {i.id: i.links for i in view.items}
        assert links == {"hw-SVT-1": ["https://youtu.be/xyz"], "hw-FRANCAIS-1": []}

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
        """While the provider still has the tick queued (pending_sync), its
        done:false is lag rather than disagreement — the local tick holds."""
        provider["items"] = [dict(item(1), done=False, pending_sync=True)]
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
        self, db, provider
    ):
        set_ahead_bonus(db, 0)
        provider["items"] = [item(1), item(3, "MATHS")]
        view = get_homework(db, "child1", extra_days=2)
        assert view.items[1].coin_value == 1
        assert view.ahead_bonus_coins == 0
        assert view.max_extra_days == 7

    def test_a_parent_can_choose_how_many_coins(self, db, provider):
        provider["items"] = [item(1), item(4, "MATHS")]
        set_ahead_bonus(db, 3)
        awarded, _, _, _ = complete_homework(db, "child1", "hw-MATHS-4")
        assert awarded == 4

    def test_changing_it_later_does_not_change_what_an_undo_takes_back(self, db, provider):
        provider["items"] = [item(1), item(4, "MATHS")]
        complete_homework(db, "child1", "hw-MATHS-4")
        set_ahead_bonus(db, 0)
        removed, balance, _, _ = undo_homework(db, "child1", "hw-MATHS-4")
        assert (removed, balance) == (2, 0)


class TestCompletion:
    def test_completing_awards_coins_and_tells_the_provider(self, db, provider):
        provider["items"] = [item(1)]

        awarded, balance, gained_today, lost_today = complete_homework(db, "child1", "hw-FRANCAIS-1")

        assert (awarded, balance, gained_today, lost_today) == (1, 1, 1, 0)
        assert provider["posted"] == [("/homework/hw-FRANCAIS-1/completion", {"done": True})]

    def test_completing_ahead_awards_the_bonus_and_is_labelled_in_the_ledger(self, db, provider):
        provider["items"] = [item(1), item(4, "MATHS")]

        awarded, balance, _, _ = complete_homework(db, "child1", "hw-MATHS-4")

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


class TestUndo:
    """Reversing a mistaken tick, from Admin or from an upstream un-tick (ADR-0024)."""

    def test_admin_undo_gives_the_coins_back_and_tells_the_provider(self, db, provider):
        provider["items"] = [item(1)]
        complete_homework(db, "child1", "hw-FRANCAIS-1")
        provider["posted"].clear()

        removed, balance, gained_today, lost_today = undo_homework(db, "child1", "hw-FRANCAIS-1")

        assert (removed, balance, gained_today, lost_today) == (1, 0, 1, 1)
        assert provider["posted"] == [("/homework/hw-FRANCAIS-1/completion", {"done": False})]

    def test_the_work_ahead_bonus_is_reversed_in_full(self, db, provider):
        provider["items"] = [item(1), item(4, "MATHS")]
        complete_homework(db, "child1", "hw-MATHS-4")

        removed, balance, _, _ = undo_homework(db, "child1", "hw-MATHS-4")

        assert (removed, balance) == (2, 0)

    def test_an_undone_item_is_a_to_do_again(self, db, provider):
        provider["items"] = [item(1)]
        complete_homework(db, "child1", "hw-FRANCAIS-1")
        assert get_homework(db, "child1").items[0].done is True

        undo_homework(db, "child1", "hw-FRANCAIS-1")

        assert get_homework(db, "child1").items[0].done is False

    def test_the_completion_row_survives_as_an_audit_trail(self, db, provider):
        provider["items"] = [item(1)]
        complete_homework(db, "child1", "hw-FRANCAIS-1")
        undo_homework(db, "child1", "hw-FRANCAIS-1")

        row = db.query(HomeworkCompletion).one()
        assert row.undone_at is not None
        # Ledger is append-only: the award and its reversal both remain.
        amounts = sorted(t.amount for t in db.query(CoinTransaction).all())
        assert amounts == [-1, 1]

    def test_undoing_twice_is_refused(self, db, provider):
        provider["items"] = [item(1)]
        complete_homework(db, "child1", "hw-FRANCAIS-1")
        undo_homework(db, "child1", "hw-FRANCAIS-1")

        with pytest.raises(AlreadyUndoneError):
            undo_homework(db, "child1", "hw-FRANCAIS-1")

    def test_another_childs_completion_cannot_be_undone(self, db, provider):
        provider["items"] = [item(1)]
        complete_homework(db, "child1", "hw-FRANCAIS-1")

        with pytest.raises(HomeworkNotOwnedError):
            undo_homework(db, "child2", "hw-FRANCAIS-1")

    def test_no_coins_move_when_the_provider_rejects_the_undo(self, db, provider, monkeypatch):
        provider["items"] = [item(1)]
        complete_homework(db, "child1", "hw-FRANCAIS-1")

        def boom(*_a, **_k):
            raise ProviderUnavailableError("down")

        monkeypatch.setattr(homework_service, "_post", boom)

        with pytest.raises(ProviderUnavailableError):
            undo_homework(db, "child1", "hw-FRANCAIS-1")

        assert db.query(HomeworkCompletion).one().undone_at is None
        assert get_balance(db, "child1") == 1


class TestUpstreamUntick:
    """The "I fixed it in Pronote" path."""

    def test_an_upstream_untick_reverses_the_coins_automatically(self, db, provider):
        provider["items"] = [item(1)]
        complete_homework(db, "child1", "hw-FRANCAIS-1")
        assert get_balance(db, "child1") == 1

        # Un-ticked on the Pronote website; the module has caught up, so
        # nothing is queued for it any more.
        provider["items"] = [dict(item(1), done=False, pending_sync=False)]
        view = get_homework(db, "child1")

        assert get_balance(db, "child1") == 0
        assert view.items[0].done is False
        assert db.query(HomeworkCompletion).one().undone_at is not None

    def test_a_tick_still_queued_upstream_is_not_mistaken_for_an_untick(self, db, provider):
        """The race this guard exists for: right after a kiosk tick the provider
        legitimately still reports done:false, because its push has not landed."""
        provider["items"] = [item(1)]
        complete_homework(db, "child1", "hw-FRANCAIS-1")

        provider["items"] = [dict(item(1), done=False, pending_sync=True)]
        view = get_homework(db, "child1")

        assert get_balance(db, "child1") == 1
        assert view.items[0].done is True
        assert db.query(HomeworkCompletion).one().undone_at is None

    def test_an_item_that_vanishes_upstream_keeps_its_coins(self, db, provider):
        """Aged out of the window, or withdrawn by a teacher — no evidence of an
        un-tick, so the child keeps what they earned."""
        provider["items"] = [item(1)]
        complete_homework(db, "child1", "hw-FRANCAIS-1")

        provider["items"] = []
        get_homework(db, "child1")

        assert get_balance(db, "child1") == 1
        assert db.query(HomeworkCompletion).one().undone_at is None

    def test_the_reversal_happens_once_not_on_every_poll(self, db, provider):
        provider["items"] = [item(1)]
        complete_homework(db, "child1", "hw-FRANCAIS-1")

        provider["items"] = [dict(item(1), done=False, pending_sync=False)]
        for _ in range(3):
            get_homework(db, "child1")

        assert get_balance(db, "child1") == 0
        assert db.query(CoinTransaction).count() == 2  # one award, one reversal


class TestReEarning:
    def test_doing_the_work_after_a_mistaken_tick_pays_again(self, db, provider):
        provider["items"] = [item(1)]
        complete_homework(db, "child1", "hw-FRANCAIS-1")
        undo_homework(db, "child1", "hw-FRANCAIS-1")
        assert get_balance(db, "child1") == 0

        awarded, balance, _, _ = complete_homework(db, "child1", "hw-FRANCAIS-1")

        assert (awarded, balance) == (1, 1)

    def test_undo_redo_cannot_be_farmed_for_coins(self, db, provider):
        provider["items"] = [item(1)]
        for _ in range(4):
            try:
                complete_homework(db, "child1", "hw-FRANCAIS-1")
            except AlreadyCompletedError:
                pass
            undo_homework(db, "child1", "hw-FRANCAIS-1")

        # Two awards at most, both since reversed.
        assert get_balance(db, "child1") == 0
        assert db.query(HomeworkCompletion).one().times_awarded == 2

    def test_the_capped_re_completion_still_ticks_upstream(self, db, provider):
        """Past the cap it stops paying, but it must still mark the homework
        done — the child did the work, the coins are just not repeatable."""
        provider["items"] = [item(1)]
        for _ in range(2):
            complete_homework(db, "child1", "hw-FRANCAIS-1")
            undo_homework(db, "child1", "hw-FRANCAIS-1")
        provider["posted"].clear()

        awarded, _, _, _ = complete_homework(db, "child1", "hw-FRANCAIS-1")

        assert awarded == 0
        assert provider["posted"] == [("/homework/hw-FRANCAIS-1/completion", {"done": True})]
        assert get_homework(db, "child1").items[0].done is True


class TestAdminList:
    """Admin's undo list: today's ticks open, older ones paged behind « Historique » (ADR-0053)."""

    def add(self, db, id_: str, completed_at):
        db.add(HomeworkCompletion(id=id_, child_id="child1", subject="MATHS", due_date=TODAY,
                                  coins_awarded=1, completed_at=completed_at))
        db.commit()

    def test_today_and_earlier_are_split_and_the_history_pages(self, db, monkeypatch):
        from datetime import datetime

        midnight = datetime(2026, 9, 11, 0, 0)
        monkeypatch.setattr("app.services.coins.start_of_today_utc_naive", lambda: midnight)
        self.add(db, "today", midnight + timedelta(hours=8))
        for n in range(5):  # two share a time: the id breaks the tie
            self.add(db, f"old-{n}", midnight - timedelta(days=1 + n // 2 * 2))

        list_ = homework_service.list_completions
        assert [c.id for c in list_(db, 50, "current")] == ["today"]
        first = list_(db, 2, "history")
        assert [c.id for c in first] == ["old-1", "old-0"]
        rest = list_(db, 50, "history", first[-1].completed_at, first[-1].id)
        assert [c.id for c in rest] == ["old-3", "old-2", "old-4"]
        assert len(list_(db, 50)) == 6  # no scope: as before
