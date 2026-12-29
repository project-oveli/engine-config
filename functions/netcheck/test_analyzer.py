"""Tests of the analysis, without a database."""

from datetime import timedelta

import pytest

from analyzer import Analyzer
from helper import windows


class Clients:
    """A cursor that only has WLAN clients."""

    def __init__(self, clients):
        self.clients = clients
        self.rows = []

    def execute(self, sql, _params):
        """Only the query of the clients has an answer."""
        self.rows = self.clients if "wlan_clients" in sql else []

    def fetchall(self):
        """Returns the rows of the last query."""
        return self.rows


def client(number, name, slots, upload=1e6):
    """Rows of a client that is online in these slots."""
    mac = f"AA:00:00:00:00:0{number}"
    return [(slot, mac, name, upload, 1e6, -50, 60) for slot in slots]


def test_only_unknown_devices_are_new_in_an_hour():
    """Neither the phone at an unusual hour nor the absent TV is reported."""
    period, base, _ = windows("hour")
    earlier = [slot - timedelta(hours=2) for slot in base]
    cur = Clients(
        client(1, "tv", base)
        + client(2, "phone", earlier + period)
        + client(3, "guest", period)
    )
    findings = Analyzer(cur, "hour").run()
    assert [(f["kind"], f["key"]) for f in findings] == [("New Device", "guest (00:00:03)")]


def test_high_upload():
    """A client that uploads much more than usual is reported."""
    period, base, _ = windows("hour")
    cur = Clients(client(1, "tv", base) + client(1, "tv", period, upload=90e6))
    [found] = Analyzer(cur, "hour").run()
    assert (found["kind"], found["now"], found["normal"]) == ("High Upload", 90, 1)


def test_missing_data_fails():
    """Without measurements the check fails instead of reporting nothing."""
    period, base, _ = windows("day")
    with pytest.raises(ValueError, match="Not enough comparison data"):
        Analyzer(Clients(client(1, "tv", period + base[:6])), "day").run()
    with pytest.raises(ValueError, match="No data in the period"):
        Analyzer(Clients(client(1, "tv", base)), "day").run()
