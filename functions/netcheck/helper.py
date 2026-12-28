"""Helper functions for network checks."""

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from statistics import median

MODES = {"day": (1, 28), "week": (7, 28), "month": (30, 90)}
RULES = (
    ("upload", "High Upload", "MB/Day", 1e6, lambda x, m: x > max(3 * m, m + 200e6)),
    ("download", "High Download", "MB/Day", 1e6, lambda x, m: x > max(3 * m, m + 2e9)),
    ("signal", "Low Signal", "dBm", 1, lambda x, m: x < m - 10),
    (
        "conn",
        "Many Connections",
        "Average Connections",
        1,
        lambda x, m: x > max(3 * m, m + 50),
    ),
)
PORT_RULES = {
    "mktxp_link_downs_total": ("Unstable Link", 5),
    "mktxp_switch_rx_fcs_error_total": ("FCS Errors", 10),
    "mktxp_switch_rx_align_error_total": ("Align Errors", 10),
    "mktxp_interface_rx_error_total": ("RX Errors", 10),
}


def med(series, days):
    """Calculates the median of the series for the given days."""
    values = [series[d] for d in days if series.get(d) is not None]
    return (median(values) if values else None), len(values)


def clean(text):
    """Cleans the input text by removing unwanted characters and truncating to 40 characters."""
    return re.sub(r"[^\w .:-]", "", text or "unknown")[:40]


def windows(mode):
    """Returns the period days, the base days and the SQL parameters."""
    length, base_len = MODES[mode]
    tz = ZoneInfo("Europe/Berlin")
    today = datetime.now(tz).date()
    first = today - timedelta(days=length + base_len)
    days = [today - timedelta(days=i) for i in range(1, length + base_len + 1)]
    params = {
        "tz": "Europe/Berlin",
        "start": datetime(first.year, first.month, first.day, tzinfo=tz),
        "end": datetime(today.year, today.month, today.day, tzinfo=tz),
    }

    return days[:length], days[length:], params


def finding(kind, key, now, normal, unit):
    """Creates a finding dictionary with the given parameters."""
    return {
        "kind": kind,
        "key": key,
        "now": round(now),
        "normal": round(normal),
        "unit": unit,
    }
