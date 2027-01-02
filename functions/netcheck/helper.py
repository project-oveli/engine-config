"""Helper functions for network checks."""

import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from statistics import median

# Slots (days, or hours with "hour") of the period and of the comparison.
MODES = {"hour": (1, 28), "day": (1, 28), "week": (7, 28), "month": (30, 90)}


def _rules(per, upload, download, signal):
    """Builds the rules; the limits are the least deviation from normal that counts."""
    return (
        (
            "upload",
            "High Upload",
            f"MB/{per}",
            1e6,
            lambda x, m: x > max(3 * m, m + upload),
        ),
        (
            "download",
            "High Download",
            f"MB/{per}",
            1e6,
            lambda x, m: x > max(3 * m, m + download),
        ),
        ("signal", "Low Signal", "dBm", 1, lambda x, m: x < m - signal),
        (
            "conn",
            "Many Connections",
            "Average Connections",
            1,
            lambda x, m: x > max(3 * m, m + 50),
        ),
    )


# By the length of a slot. The signal varies more within a single hour.
RULES = {
    # upload = 500 MB, download = 5 GB, signal = 10 dBm
    "day": _rules(
        "Day",
        upload=500e6,
        download=5e9,
        signal=10
    ),
    # upload = 50 MB, download = 1 GB, signal = 15 dBm
    "hour": _rules(
        "Hour",
        upload=50e6,
        download=1e9,
        signal=15
    ),
}
# Measurements in the period that make an unknown device count as new.
NEW_DEVICE_SAMPLES = {"day": 20, "hour": 5}
PORT_RULES = {
    "mktxp_link_downs_total": ("Unstable Link", 5),
    "mktxp_switch_rx_fcs_error_total": ("FCS Errors", 10),
    "mktxp_switch_rx_align_error_total": ("Align Errors", 10),
    "mktxp_interface_rx_error_total": ("RX Errors", 10),
}
TZ = ZoneInfo("Europe/Berlin")


def med(series, days):
    """Calculates the median of the series for the given days."""
    values = [series[d] for d in days if series.get(d) is not None]
    return (median(values) if values else None), len(values)


def clean(text):
    """Cleans the input text by removing unwanted characters and truncating to 40 characters."""
    return re.sub(r"[^\w .:-]", "", text or "unknown")[:40]


def windows(mode, now=None):
    """
    Returns the slots of the period and of the comparison, and the SQL parameters.

    A slot is the local time a day or an hour starts at, without a time zone.
    """
    length, base_len = MODES[mode]
    now = now or datetime.now(TZ)
    midnight = datetime(now.year, now.month, now.day)

    if mode == "hour":
        # The last full hour, compared with the same hour of the days before.
        end = now.replace(minute=0, second=0, microsecond=0)
        last = (end.astimezone(timezone.utc) - timedelta(hours=1)).astimezone(TZ)
        last = last.replace(tzinfo=None)
        slots = [last - timedelta(days=i) for i in range(length + base_len)]
        slot = "hour"
    else:
        end = midnight.replace(tzinfo=TZ)
        slots = [midnight - timedelta(days=i) for i in range(1, length + base_len + 1)]
        slot = "day"

    params = {
        "tz": TZ.key,
        "slot": slot,
        "start": slots[-1].replace(tzinfo=TZ),
        "end": end,
    }
    return slots[:length], slots[length:], params


def finding(kind, key, now, normal, unit):
    """Creates a finding dictionary with the given parameters."""
    return {
        "kind": kind,
        "key": key,
        "now": round(now),
        "normal": round(normal),
        "unit": unit,
    }
