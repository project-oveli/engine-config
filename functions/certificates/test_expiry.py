"""Tests for the certificate check."""

import ssl

import pytest
from oveli.testing import context
from . import expiry


def run(monkeypatch, answers, stages=None):
    """Runs the function; `answers` maps a host to its days left or an error."""

    def days_left(host, _port, _ca):
        answer = answers[host]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(expiry, "days_left", days_left)
    monkeypatch.setattr(expiry.time, "sleep", lambda _: None)
    return expiry.handle({"hosts": list(answers)}, context(state={"stages": stages or {}}))


@pytest.mark.parametrize(
    "entry, expected",
    [
        ("example.com", ("example.com", 443)),
        ("example.com:8883", ("example.com", 8883)),
        ("https://example.com/path", ("example.com", 443)),
        ("https://example.com:8200", ("example.com", 8200)),
    ],
)
def test_parse_host(entry, expected):
    """Tests the parse_host function."""
    assert expiry.parse_host(entry) == expected


@pytest.mark.parametrize(
    "days, stage", [(60, "ok"), (14.5, "ok"), (14, "14"), (7, "7"), (2.5, "3"), (0.5, "1")]
)
def test_stages(monkeypatch, days, stage):
    """Tests the stage determination based on days left."""
    result = run(monkeypatch, {"a": days})
    assert result["stages"] == {"a": stage}
    assert result["send"] is (stage != "ok")


def test_reports_each_stage_once(monkeypatch):
    """Tests that each stage is reported only once."""
    assert run(monkeypatch, {"a": 12}, {"a": "14"})["send"] is False
    assert run(monkeypatch, {"a": 6}, {"a": "14"})["send"] is True


def test_renewal_is_silent_and_resets_the_stage(monkeypatch):
    """Tests that a renewed certificate is reported as ok and does not trigger a send."""
    result = run(monkeypatch, {"a": 89}, {"a": "7"})
    assert result["send"] is False
    assert result["stages"] == {"a": "ok"}


def test_errors(monkeypatch):
    """Tests handling of invalid and unreachable certificates."""
    invalid = ssl.SSLCertVerificationError("failed")
    invalid.verify_message = "certificate has expired"
    result = run(monkeypatch, {"a": invalid, "b": ConnectionRefusedError("refused"), "c": 50})
    assert result["stages"] == {"a": "invalid", "b": "unreachable", "c": "ok"}
    assert result["body"] == "a: certificate has expired\nb: refused"
