from types import SimpleNamespace
import check
from oveli.testing import context


def test_reads_title(monkeypatch):
    fake = SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"sealed": True, "initialized": True, "progress": 0, "t": 3})
    monkeypatch.setattr(check.requests, "get", lambda *a, **k: fake)
    result = check.handle({"url": "https://example.com"}, context())
    assert result["sealed"] is True
    assert result["initialized"] is True
    assert result["progress"] == 0
    assert result["threshold"] == 3