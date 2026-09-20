import pytest

from app.config import ConfigError, Settings


def test_defaults_match_what_was_proven_on_the_scanner():
    s = Settings.from_env({})
    assert s.source == "ADF Duplex"
    assert s.mode == "Color"
    assert s.resolution == 300
    assert s.device is None
    assert s.skip_blank_pages is True
    assert s.ocr is True
    assert s.ocr_languages == "fra+eng"
    assert s.output_uid is None and s.output_gid is None


def test_choices_are_case_insensitive_but_normalised_to_sanes_spelling():
    s = Settings.from_env({"SCAN_SOURCE": "adf front", "SCAN_MODE": "gray"})
    assert (s.source, s.mode) == ("ADF Front", "Gray")


@pytest.mark.parametrize(
    "raw,expected", [("true", True), ("YES", True), ("0", False), ("off", False)]
)
def test_flags(raw, expected):
    assert Settings.from_env({"SCAN_OCR": raw}).ocr is expected


def test_blank_values_fall_back_to_defaults():
    # compose passes `${SCAN_X:-}` through as an empty string when unset in .env
    s = Settings.from_env({"SCAN_RESOLUTION": "", "SCAN_OCR": "", "SCAN_DEVICE": " "})
    assert s.resolution == 300 and s.ocr is True and s.device is None


@pytest.mark.parametrize(
    "env",
    [
        {"SCAN_SOURCE": "flatbed"},
        {"SCAN_MODE": "sepia"},
        {"SCAN_RESOLUTION": "fast"},
        {"SCAN_RESOLUTION": "10"},
        {"SCAN_OCR": "maybe"},
        {"SCAN_POLL_INTERVAL_SECONDS": "0"},
        {"SCAN_OUTPUT_UID": "root"},
    ],
)
def test_invalid_values_fail_loudly_instead_of_reaching_the_scanner(env):
    with pytest.raises(ConfigError):
        Settings.from_env(env)


def test_output_owner_is_optional_but_parsed_when_given():
    s = Settings.from_env({"SCAN_OUTPUT_UID": "1026", "SCAN_OUTPUT_GID": "100"})
    assert (s.output_uid, s.output_gid) == (1026, 100)
