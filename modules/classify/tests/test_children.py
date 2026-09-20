import httpx

from app.children import ChildrenSource
from app.rules import Child

LINA_ROWS = [{"id": "t", "name": "Lina"}]


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_the_backends_children_become_rule_children():
    rows = [{"id": "t", "name": "Lina"}, {"id": "j", "name": "Jade"}]

    source = ChildrenSource("http://b", fetch=lambda url: rows)

    assert source.get() == (Child("t", ("Lina",)), Child("j", ("Jade",)))


def test_the_answer_is_cached_until_it_expires():
    calls, clock = [], Clock()

    def fetch(url):
        calls.append(url)
        return LINA_ROWS

    source = ChildrenSource("http://b", cache_seconds=300, fetch=fetch, clock=clock)
    source.get()
    source.get()
    clock.now += 299
    source.get()
    assert len(calls) == 1

    clock.now += 2
    source.get()
    assert len(calls) == 2


def test_when_the_backend_goes_down_the_last_answer_is_kept():
    clock, up = Clock(), [True]

    def fetch(url):
        if not up[0]:
            raise httpx.ConnectError("down")
        return LINA_ROWS

    source = ChildrenSource("http://b", cache_seconds=10, fetch=fetch, clock=clock)
    assert source.get()
    up[0] = False
    clock.now += 100

    assert source.get() == (Child("t", ("Lina",)),)


def test_a_failure_is_retried_on_the_next_call_not_after_a_full_expiry():
    clock, up = Clock(), [False]

    def fetch(url):
        if not up[0]:
            raise httpx.ConnectError("down")
        return LINA_ROWS

    source = ChildrenSource("http://b", cache_seconds=300, fetch=fetch, clock=clock)
    assert source.get() == ()
    up[0] = True

    assert source.get() == (Child("t", ("Lina",)),), "no 300 s wait after a failed attempt"


def test_no_backend_url_means_no_children_and_no_request():
    def never(url):
        raise AssertionError("must not call the backend")

    assert ChildrenSource("", fetch=never).get() == ()


def test_a_child_without_a_name_is_skipped_and_a_garbled_answer_is_survived():
    rows = [{"id": "x", "name": ""}, {"id": "t", "name": "Lina"}]
    assert ChildrenSource("http://b", fetch=lambda url: rows).get() == (Child("t", ("Lina",)),)

    assert ChildrenSource("http://b", fetch=lambda url: [{"nope": 1}]).get() == ()


def test_name_of_falls_back_to_the_id_for_an_unknown_child():
    source = ChildrenSource("http://b", fetch=lambda url: LINA_ROWS)

    assert source.name_of("t") == "Lina"
    assert source.name_of("ghost") == "ghost"
