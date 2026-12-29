"""Tests of the Mikrotik queries, without a database."""

from collections import defaultdict
from datetime import datetime

import pytest
from psycopg2.extensions import adapt

import mikrotik
from helper import windows
from mikrotik import MikrotikQueries

DAY = datetime(2026, 12, 28)
MAC = "AA:BB:CC:00:00:01"


class Cursor:
    """Answers each query with its rows and remembers the parameters."""

    def __init__(self, rows):
        self.answers = rows
        self.params = []
        self.rows = []

    def execute(self, sql, params):
        """Selects the rows of the query."""
        self.params.append(params)
        self.rows = self.answers.get(sql, [])

    def fetchall(self):
        """Returns the rows of the last query."""
        return self.rows


def test_clients():
    """Each value of a client ends up in its own series."""
    cur = Cursor({mikrotik.MIKROTIK_CLIENTS_SQL: [(DAY, MAC, "TV", 1.0, 2.0, -50.0, 60.0)]})
    names, data = {}, defaultdict(lambda: defaultdict(dict))
    MikrotikQueries(cur, {"slot": "day"}).load_clients(names, data)
    assert names == {MAC: "TV (00:00:01)"}
    assert data == {
        "upload": {MAC: {DAY: 1.0}},
        "download": {MAC: {DAY: 2.0}},
        "signal": {MAC: {DAY: -50.0}},
        "samples": {MAC: {DAY: 60.0}},
    }
    assert cur.params == [{"slot": "day"}] * 2


def test_clients_without_a_name():
    """A client that DHCP does not know is still listed."""
    cur = Cursor({mikrotik.MIKROTIK_CLIENTS_SQL: [(DAY, MAC, None, None, None, -50.0, 1.0)]})
    names, data = {}, defaultdict(lambda: defaultdict(dict))
    MikrotikQueries(cur, {}).load_clients(names, data)
    assert names == {MAC: "unknown (00:00:01)"}


def test_connections():
    """Connections are counted by address."""
    cur = Cursor({mikrotik.MIKROTIK_CONN_SQL: [(DAY, "192.168.1.5", "NAS", 12.5)]})
    names, data = {}, {"conn": defaultdict(dict)}
    MikrotikQueries(cur, {}).load_connections(names, data)
    assert names == {"192.168.1.5": "NAS (192.168.1.5)"}
    assert data["conn"] == {"192.168.1.5": {DAY: 12.5}}


@pytest.mark.parametrize(
    "sql",
    [
        mikrotik.MIKROTIK_LEASE_DAYS_SQL,
        mikrotik.MIKROTIK_PORTS_SQL,
        mikrotik.MIKROTIK_CLIENTS_SQL,
        mikrotik.MIKROTIK_CONN_SQL,
    ],
)
def test_queries_get_all_parameters(sql):
    """`windows` returns every parameter, and all queries group by its slots."""
    params = windows("hour")[2]
    for value in params.values():
        adapt(value)  # fails for types PostgreSQL does not know
    text = sql % {name: f"<{name}>" for name in params}
    assert "date_trunc(<slot>," in text
    assert '"time" >= <start> AND "time" < <end>' in text
