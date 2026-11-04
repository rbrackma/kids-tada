"""The cookie health-transition log line (ADR-0046 follow-up, app/main.py).

Logs only the moment the cookie's validity changes, so the container's own logs become
a timestamped answer to "how long did this cookie actually survive."
"""
from app.main import _cookie_health_transition


def test_no_message_when_nothing_changed():
    assert _cookie_health_transition(True, True) is None
    assert _cookie_health_transition(False, False) is None


def test_a_message_the_first_time_validity_is_known():
    assert _cookie_health_transition(None, True) is not None
    assert _cookie_health_transition(None, False) is not None


def test_a_message_when_it_stops_working():
    message = _cookie_health_transition(True, False)
    assert message is not None
    assert "stopped working" in message


def test_a_message_when_it_starts_working_again():
    message = _cookie_health_transition(False, True)
    assert message is not None
    assert "valid again" in message
