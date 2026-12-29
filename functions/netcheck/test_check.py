"""Tests of the network check function, without a database."""

from unittest.mock import MagicMock

import pytest
from oveli.testing import context

import check

URL = "postgresql://user@db/monitoring"
FINDING = {"kind": "New Device", "key": "Guest", "random_mac": True}


@pytest.fixture(name="connect")
def fixture_connect(monkeypatch):
    """Replaces the connection to the database."""
    connect = MagicMock()
    monkeypatch.setattr(check.psycopg2, "connect", connect)
    return connect


def analyze(monkeypatch, run):
    """Replaces the analysis, which has its own tests."""
    monkeypatch.setattr(check, "Analyzer", lambda _cur, _mode: MagicMock(run=run))


def call(mode):
    """Runs the function."""
    return check.handle({"mode": mode}, context(env={"OVELI_APP_DATABASE_URL": URL}))


@pytest.mark.parametrize("mode", ["hour", "day", "week", "month"])
def test_returns_the_findings(monkeypatch, connect, mode):
    """Every mode works, only reads and closes the connection."""
    analyze(monkeypatch, lambda: [FINDING])
    assert call(mode) == [FINDING]
    connect.assert_called_once_with(URL)
    connect.return_value.set_session.assert_called_once_with(readonly=True)
    connect.return_value.close.assert_called_once_with()


def test_nothing_found(monkeypatch, connect):
    """Without findings the result is empty."""
    analyze(monkeypatch, lambda: [])
    assert call("day") == {}
    connect.return_value.close.assert_called_once_with()


def test_closes_the_connection_after_an_error(monkeypatch, connect):
    """A failed analysis fails the step, but leaves no connection open."""
    analyze(monkeypatch, MagicMock(side_effect=ValueError("no data")))
    with pytest.raises(ValueError, match="no data"):
        call("day")
    connect.return_value.close.assert_called_once_with()


def test_invalid_mode(connect):
    """An invalid mode raises a ValueError before connecting."""
    with pytest.raises(ValueError, match="Invalid mode: invalid"):
        call("invalid")
    connect.assert_not_called()


def test_unreachable_database(connect):
    """The error says that the database is the problem."""
    connect.side_effect = OSError("refused")
    with pytest.raises(RuntimeError, match="Failed to connect to database: refused"):
        call("day")
