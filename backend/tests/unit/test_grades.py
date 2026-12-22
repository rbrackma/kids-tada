"""Grades display policy and coin rules (ADR-0028).

The provider module is stubbed out entirely — these tests are about *our*
policy (what clears the admin's threshold, what a tap is worth), not about
Pronote. Unlike homework there is no upstream push and no undo to cover.
"""


import pytest

from app.core.config import settings
from app.models import CoinTransaction, GradeAcknowledgement
from app.services import grades as grades_service
from app.services.grades import (
    GradeNotEligibleError,
    InvalidGradeSettingsError,
    acknowledge_grade,
    get_grade_settings,
    list_grades,
    update_grade_settings,
)


@pytest.fixture(autouse=True)
def config(monkeypatch):
    monkeypatch.setattr(settings, "homework_provider_url", "http://pronote:8001")
    monkeypatch.setattr(settings, "grade_coin_value", 1)


def grade(subject: str, value: float, out_of: float = 20, id_: str | None = None, day: str = "2026-09-15"):
    return {
        "id": id_ or f"grade-{subject}-{value}",
        "subject": subject,
        "color": "#4EC2EE",
        "grade_value": value,
        "out_of": out_of,
        "date": day,
        "comment": "",
    }


@pytest.fixture
def provider(monkeypatch):
    state = {"grades": []}
    monkeypatch.setattr(grades_service, "_get", lambda path, params=None: state["grades"])
    return state


class TestThresholdFilter:
    def test_default_range_shows_only_16_to_20(self, db, provider):
        provider["grades"] = [grade("FRANCAIS", 18), grade("MATHS", 12)]

        items = list_grades(db, "child1")

        assert [i.subject for i in items] == ["FRANCAIS"]

    def test_a_narrower_out_of_is_normalised_to_the_scale(self, db, provider):
        """9/10 normalises to 18/20 — inside the default 16-20 range."""
        provider["grades"] = [grade("FRANCAIS", 9, out_of=10)]

        items = list_grades(db, "child1")

        assert len(items) == 1
        assert items[0].grade_value == 9
        assert items[0].out_of == 10

    def test_a_narrowed_admin_range_excludes_a_previously_eligible_grade(self, db, provider):
        update_grade_settings(db, scale_max=20, coin_threshold_min=19, coin_threshold_max=20)
        provider["grades"] = [grade("FRANCAIS", 18)]

        assert list_grades(db, "child1") == []

    def test_a_different_scale_is_respected(self, db, provider):
        """A household using a 0-10 scale: the same slider values now mean
        something different once scale_max changes."""
        update_grade_settings(db, scale_max=10, coin_threshold_min=8, coin_threshold_max=10)
        provider["grades"] = [grade("FRANCAIS", 9, out_of=10)]

        items = list_grades(db, "child1")

        assert len(items) == 1


class TestAcknowledgement:
    def test_acknowledging_an_eligible_grade_awards_a_coin(self, db, provider):
        provider["grades"] = [grade("FRANCAIS", 18, id_="g1")]

        awarded, balance, _, _ = acknowledge_grade(db, "child1", "g1")

        assert awarded == 1
        assert balance == 1
        row = db.get(GradeAcknowledgement, "g1")
        assert row is not None
        assert row.coins_awarded == 1
        assert db.query(CoinTransaction).filter_by(reason="grade_acknowledgement").count() == 1

    def test_an_acknowledged_grade_never_reappears(self, db, provider):
        provider["grades"] = [grade("FRANCAIS", 18, id_="g1")]
        acknowledge_grade(db, "child1", "g1")

        assert list_grades(db, "child1") == []

    def test_acknowledging_twice_is_rejected_not_double_paid(self, db, provider):
        provider["grades"] = [grade("FRANCAIS", 18, id_="g1")]
        acknowledge_grade(db, "child1", "g1")

        with pytest.raises(GradeNotEligibleError):
            acknowledge_grade(db, "child1", "g1")

        assert db.query(CoinTransaction).filter_by(reason="grade_acknowledgement").count() == 1

    def test_acknowledging_an_out_of_range_grade_is_rejected(self, db, provider):
        provider["grades"] = [grade("MATHS", 12, id_="g1")]

        with pytest.raises(GradeNotEligibleError):
            acknowledge_grade(db, "child1", "g1")

    def test_acknowledging_an_unknown_id_is_rejected(self, db, provider):
        provider["grades"] = [grade("FRANCAIS", 18, id_="g1")]

        with pytest.raises(GradeNotEligibleError):
            acknowledge_grade(db, "child1", "nope")


class TestSettings:
    def test_defaults_are_16_to_20_on_a_0_20_scale(self, db):
        row = get_grade_settings(db)
        assert (row.scale_max, row.coin_threshold_min, row.coin_threshold_max) == (20, 16, 20)

    def test_update_persists(self, db):
        update_grade_settings(db, scale_max=20, coin_threshold_min=14, coin_threshold_max=18)
        row = get_grade_settings(db)
        assert (row.coin_threshold_min, row.coin_threshold_max) == (14, 18)

    def test_min_above_max_is_rejected(self, db):
        with pytest.raises(InvalidGradeSettingsError):
            update_grade_settings(db, scale_max=20, coin_threshold_min=18, coin_threshold_max=16)

    def test_max_above_scale_is_rejected(self, db):
        with pytest.raises(InvalidGradeSettingsError):
            update_grade_settings(db, scale_max=20, coin_threshold_min=16, coin_threshold_max=25)


class TestGermanScale:
    """1 is the best grade and 6 the worst (ADR-0067). Schulmanager sends points out of 15."""

    @pytest.fixture(autouse=True)
    def scale(self, db):
        update_grade_settings(db, scale_max=1, scale_worst=6, coin_threshold_min=1, coin_threshold_max=2)

    @pytest.mark.parametrize(("points", "shown"), [
        (15, True), (14, True), (13, True), (12, True), (11, True),  # 1+, 1, 1-, 2+, 2
        (10, False), (8, False), (5, False), (0, False),  # 2-, 3, 4, 6
    ])
    def test_one_to_two_pays_for_exactly_those_grades(self, db, provider, points, shown):
        provider["grades"] = [grade("DEUTSCH", points, out_of=15)]
        assert bool(list_grades(db, "child1")) is shown

    def test_the_kiosk_gets_the_grade_as_the_school_wrote_it(self, db, provider):
        provider["grades"] = [{**grade("DEUTSCH", 12, out_of=15), "comment": "2+ · Diktat"}]
        assert list_grades(db, "child1")[0].grade_text == "2+"

    def test_without_the_written_grade_the_converted_one_is_shown(self, db, provider):
        provider["grades"] = [{**grade("MATHE", 14, out_of=15), "comment": "10 Aufgaben"}]
        assert list_grades(db, "child1")[0].grade_text == "1"

    def test_a_grade_out_of_20_lands_on_the_scale_too(self, db, provider):
        provider["grades"] = [grade("FRANCAIS", 20), grade("MATHS", 4)]
        assert [i.subject for i in list_grades(db, "child1")] == ["FRANCAIS"]


class TestScaleEnds:
    def test_a_page_that_sends_no_worst_grade_keeps_it(self, db):
        update_grade_settings(db, scale_max=1, scale_worst=6, coin_threshold_min=1, coin_threshold_max=2)
        update_grade_settings(db, scale_max=1, coin_threshold_min=1, coin_threshold_max=3)
        assert get_grade_settings(db).scale_worst == 6

    def test_worst_and_best_must_differ(self, db):
        with pytest.raises(InvalidGradeSettingsError):
            update_grade_settings(db, scale_max=6, scale_worst=6, coin_threshold_min=6, coin_threshold_max=6)

    def test_the_range_must_be_on_the_scale(self, db):
        with pytest.raises(InvalidGradeSettingsError):
            update_grade_settings(db, scale_max=1, scale_worst=6, coin_threshold_min=0, coin_threshold_max=2)

    def test_where_higher_is_better_the_kiosk_text_is_unchanged(self, db, provider):
        provider["grades"] = [grade("FRANCAIS", 18)]
        assert list_grades(db, "child1")[0].grade_text is None
