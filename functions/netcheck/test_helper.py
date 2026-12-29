"""Tests of the helper functions: time windows, limits and formatting."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from helper import MODES, RULES, clean, finding, med, windows

BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 12, 29, 14, 5, tzinfo=BERLIN)


def is_odd(slot, metric, now, normal):
    """Whether the rule of the metric reports this value."""
    return next(rule[4] for rule in RULES[slot] if rule[0] == metric)(now, normal)


def test_med_ignores_missing_values():
    """Days without a value do not count."""
    assert med({1: 10, 2: None, 3: 30, 4: 99}, [1, 2, 3, 5]) == (20, 2)
    assert med({}, [1, 2]) == (None, 0)


def test_clean():
    """Names of devices cannot carry markup or long texts to the AI."""
    assert clean("TV <b>{x}</b> 1.2:3-4") == "TV bxb 1.2:3-4"
    assert clean("x" * 50) == "x" * 40
    assert clean(None) == clean("") == "unknown"


def test_finding_rounds():
    """Findings hold whole numbers."""
    assert finding("High Upload", "tv", 90.4, 4.6, "MB/Day") == {
        "kind": "High Upload",
        "key": "tv",
        "now": 90,
        "normal": 5,
        "unit": "MB/Day",
    }


@pytest.mark.parametrize("mode", MODES)
def test_windows_do_not_overlap(mode):
    """Period and comparison have the configured length and no common slot."""
    period, base, params = windows(mode, NOW)
    assert (len(period), len(base)) == MODES[mode]
    assert not set(period) & set(base)
    assert params["start"].replace(tzinfo=None) == min(base)
    assert max(period) < params["end"].replace(tzinfo=None)


def test_days_end_at_midnight():
    """Today is not complete and left out."""
    period, _, params = windows("week", NOW)
    assert (period[0], period[-1]) == (datetime(2026, 12, 28), datetime(2026, 12, 22))
    assert params["slot"] == "day"
    assert params["end"] == datetime(2026, 12, 29, tzinfo=BERLIN)


def test_hour_is_compared_with_the_same_hour():
    """The running hour is left out, also right after midnight."""
    period, base, params = windows("hour", datetime(2026, 12, 29, 0, 5, tzinfo=BERLIN))
    assert period == [datetime(2026, 12, 28, 23)]
    assert (base[0], base[-1]) == (datetime(2026, 12, 27, 23), datetime(2026, 11, 30, 23))
    assert {slot.hour for slot in base} == {23}
    assert params["slot"] == "hour"
    assert params["end"] == datetime(2026, 12, 29, tzinfo=BERLIN)


def test_hour_skipped_in_spring():
    """At 3:05 the last hour started at 1:00, 2:00 did not exist."""
    now = datetime(2026, 3, 29, 3, 5, tzinfo=BERLIN)
    assert windows("hour", now)[0] == [datetime(2026, 3, 29, 1)]


@pytest.mark.parametrize(
    "slot, metric, now, normal, expected",
    [
        ("day", "upload", 250e6, 10e6, True),
        ("day", "upload", 190e6, 10e6, False),  # less than 200 MB more
        ("day", "upload", 700e6, 300e6, False),  # less than three times
        ("hour", "upload", 60e6, 1e6, True),
        ("day", "upload", 60e6, 1e6, False),
        ("day", "download", 2.5e9, 0.1e9, True),
        ("hour", "download", 600e6, 10e6, True),
        ("hour", "download", 400e6, 10e6, False),
        ("day", "signal", -61, -50, True),
        ("hour", "signal", -61, -50, False),
        ("hour", "signal", -66, -50, True),
        ("day", "conn", 71, 20, True),
        ("hour", "conn", 69, 20, False),
    ],
)
def test_limits(slot, metric, now, normal, expected):
    """The limits differ between a day and an hour."""
    assert is_odd(slot, metric, now, normal) is expected
