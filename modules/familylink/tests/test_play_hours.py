"""Bedtime and school time turned into "you can play from … to …" (app/services/play_hours.py)."""

from app.services.play_hours import play_hours

MONDAY, TUESDAY = 0, 1


def week(bedtime=None, school=None, bedtime_on=True, days=None):
    """Every day the same bedtime/school, unless `days` overrides one."""
    out = []
    for name in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"):
        d = {"day": name, "bedtime": bedtime, "school": school}
        d.update((days or {}).get(name, {}))
        out.append(d)
    return {"bedtime_on": bedtime_on, "days": out}


def window(a, b, on=True):
    return {"on": on, "from": a, "to": b, "slot": "x"}


def test_bedtime_across_midnight_gives_one_play_range():
    assert play_hours(week(bedtime=window("21:40", "06:30")), TUESDAY) == {"mode": "range", "from": "06:30", "to": "21:40"}


def test_the_morning_comes_from_yesterdays_bedtime():
    # Monday night ends at 07:00 Tuesday; Tuesday night starts at 20:00.
    schedule = week(days={"monday": {"bedtime": window("22:00", "07:00")}, "tuesday": {"bedtime": window("20:00", "06:00")}})
    assert play_hours(schedule, TUESDAY) == {"mode": "range", "from": "07:00", "to": "20:00"}


def test_school_time_cuts_the_day_in_two():
    schedule = week(bedtime=window("21:00", "07:00"), school=window("08:30", "16:30"))
    assert play_hours(schedule, MONDAY) == {"mode": "custom", "ranges": [["07:00", "08:30"], ["16:30", "21:00"]]}


def test_nothing_set_is_all_day_and_bedtime_switched_off_is_ignored():
    assert play_hours(week(), MONDAY) == {"mode": "all"}
    assert play_hours(week(bedtime=window("21:00", "07:00"), bedtime_on=False), MONDAY) == {"mode": "all"}
    assert play_hours(week(bedtime=window("21:00", "07:00", on=False)), MONDAY) == {"mode": "all"}


def test_a_bedtime_within_the_day_and_a_day_fully_locked():
    assert play_hours(week(bedtime=window("13:00", "15:00")), MONDAY) == {
        "mode": "custom", "ranges": [["00:00", "13:00"], ["15:00", "24:00"]],
    }
    assert play_hours(week(bedtime=window("00:00", "23:59"), school=window("23:59", "00:00")), MONDAY) == {"mode": "none"}


def test_no_schedule_says_nothing_wrong():
    assert play_hours({}, MONDAY) == {"mode": "all"}
