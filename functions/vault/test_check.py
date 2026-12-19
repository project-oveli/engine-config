"""Tests for the Vault seal status check."""

from types import SimpleNamespace
from oveli.testing import context
from . import check


def test_reads_title(monkeypatch):
    """Tests that the Vault seal status check reads the correct values."""

    fake = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {"sealed": True, "initialized": True, "progress": 0, "t": 3}
    )
    monkeypatch.setattr(check.requests, "get", lambda *a, **k: fake)
    result = check.handle({"url": "https://example.com"}, context())
    assert result["sealed"] is True
    assert result["initialized"] is True
    assert result["progress"] == 0
    assert result["threshold"] == 3
