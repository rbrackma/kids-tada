"""Settings parsing, and where the children come from."""

import httpx
import pytest

from app.children import Child, ChildrenSource
from app.settings import DEFAULT_IGNORE, Settings, SettingsError

LINA_ROWS = [{"id": "t", "name": "Lina"}]


class TestSettings:
    def test_defaults(self):
        settings = Settings.from_env({})

        assert str(settings.root).replace("\\", "/") == "/storage"
        assert settings.poll_interval == 60
        assert settings.max_files == 20000
        assert settings.keep_days == 90
        assert settings.ignore == DEFAULT_IGNORE
        assert settings.backend_url == ""

    def test_the_backend_url_loses_a_trailing_slash(self):
        assert Settings.from_env({"STORAGE_BACKEND_URL": "http://b:8000/"}).backend_url == (
            "http://b:8000"
        )

    def test_an_ignore_list_replaces_the_defaults_and_an_empty_one_keeps_them(self):
        got = Settings.from_env({"STORAGE_IGNORE": " *.bak , .* ,"}).ignore
        assert got == ("*.bak", ".*")
        assert Settings.from_env({"STORAGE_IGNORE": "   "}).ignore == DEFAULT_IGNORE

    @pytest.mark.parametrize(
        ("name", "value"),
        [
            ("STORAGE_SCAN_SECONDS", "soon"),
            ("STORAGE_SCAN_SECONDS", "-1"),
            ("STORAGE_MAX_FILES", "0"),
            ("STORAGE_KEEP_DAYS", "0"),
        ],
    )
    def test_a_bad_number_is_an_error_not_a_silent_default(self, name, value):
        with pytest.raises(SettingsError):
            Settings.from_env({name: value})

    def test_zero_seconds_turns_the_poller_off(self):
        assert Settings.from_env({"STORAGE_SCAN_SECONDS": "0"}).poll_interval == 0


class TestFolderName:
    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Lina Martin", "Lina Martin"),
            ("Lina/Martin", "LinaMartin"),
            ("../evil", "evil"),
            ('a<b>c:"d"|e?f*', "abcdef"),
            ("  Lina. ", "Lina"),
            ("...", "child-id"),  # nothing left: falls back to the id
            ("///", "child-id"),
        ],
    )
    def test_it_matches_the_rule_classify_uses_to_name_a_childs_folder(self, name, expected):
        assert Child("child-id", name).folder_name == expected

    def test_with_nothing_usable_at_all_it_is_a_fixed_word(self):
        assert Child("..", "..").folder_name == "inconnu"


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class TestChildrenSource:
    def test_the_backends_children_become_watched_children(self):
        rows = [{"id": "t", "name": "Lina"}, {"id": "j", "name": "Jade"}]

        source = ChildrenSource("http://b", fetch=lambda url: rows)

        assert source.get() == (Child("t", "Lina"), Child("j", "Jade"))

    def test_without_a_backend_there_are_no_children(self):
        assert ChildrenSource("").get() == ()

    def test_the_answer_is_cached_until_it_expires(self):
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

    def test_when_the_backend_goes_down_the_last_answer_is_kept(self):
        clock, up = Clock(), [True]

        def fetch(url):
            if not up[0]:
                raise httpx.ConnectError("down")
            return LINA_ROWS

        source = ChildrenSource("http://b", cache_seconds=10, fetch=fetch, clock=clock)
        assert source.get()
        up[0] = False
        clock.now += 100

        assert source.get() == (Child("t", "Lina"),)

    def test_a_failure_is_retried_on_the_next_call_not_after_a_full_expiry(self):
        clock, up, calls = Clock(), [False], []

        def fetch(url):
            calls.append(1)
            if not up[0]:
                raise httpx.ConnectError("down")
            return LINA_ROWS

        source = ChildrenSource("http://b", cache_seconds=300, fetch=fetch, clock=clock)
        assert source.get() == ()
        up[0] = True

        assert source.get() == (Child("t", "Lina"),)
        assert len(calls) == 2

    def test_a_malformed_answer_is_survived(self):
        source = ChildrenSource("http://b", fetch=lambda url: [{"id": "t"}, {"nope": 1}])

        assert source.get() == ()
