"""Analyzer for network check findings."""

from collections import defaultdict

from helper import (
    NEW_DEVICE_SAMPLES,
    PORT_RULES,
    RULES,
    clean,
    finding,
    med,
    median,
    windows,
)
from mikrotik import MIKROTIK_LEASE_DAYS_SQL, MIKROTIK_PORTS_SQL, MikrotikQueries


class Analyzer:  # pylint: disable=too-few-public-methods
    """Analyzer for network check findings."""

    def __init__(self, cur, mode):
        self.cur = cur
        self.mode = mode
        self.slot = "hour" if mode == "hour" else "day"

    def run(self):
        """Runs the analysis and returns all findings."""
        period, base, params = windows(self.mode)

        # The slots are sorted from new to old.
        start, end = (f"{t:%Y-%m-%d %H:%M}" for t in (period[-1], params["end"]))
        print("Running analysis in period:", start, "to", end)

        names, all_days = {}, set()
        data = {
            k: defaultdict(dict)
            for k in ("upload", "download", "signal", "samples", "conn")
        }

        mk = MikrotikQueries(cur=self.cur, params=params)
        mk.load_clients(names, data)
        mk.load_connections(names, data)

        all_days = {d for series in data["samples"].values() for d in series}
        period = [d for d in period if d in all_days]
        base = [d for d in base if d in all_days]

        if len(base) < 7:
            raise ValueError("Not enough comparison data (at least 7 days required)")
        if not period:
            raise ValueError("No data in the period: is mktxp/Prometheus running?")

        # Everything before the period, with "hour" also the other hours: a device
        # is not new because it is usually offline at this time.
        history = all_days - set(period)

        findings = [
            *self._check_new(data["samples"], names, period, history),
            *self._check_rules(data, names, period, base),
            *self._check_wired(params, mk.leases, data["samples"], period, history),
            *self._check_ports(params, period, base),
        ]
        # Within an hour this would report everyone who leaves the house.
        if self.mode != "hour":
            findings += self._check_presence(data["samples"], names, period, base)
        return findings

    def _check_new(self, samples, names, period, history):
        """Yields WLAN devices that were never seen before."""
        for mac, series in samples.items():
            if any(d in series for d in history):
                continue
            if sum(series.get(d, 0) for d in period) >= NEW_DEVICE_SAMPLES[self.slot]:
                yield {
                    "kind": "New Device",
                    "key": names[mac],
                    "random_mac": mac[1].upper() in "26AE",
                }

    def _check_presence(self, samples, names, period, base):
        """Yields known devices that are online much less."""
        for mac, series in samples.items():
            if not any(d in series for d in base):
                continue
            now = median(series.get(d, 0) for d in period)
            normal = median(series.get(d, 0) for d in base)
            if normal >= 1000 and now < normal / 2:
                yield finding(
                    "Much Less Online", names[mac], now, normal, "Measurements/Day"
                )

    def _check_rules(self, data, names, period, base):
        """Yields all deviations defined in RULES."""
        for metric, kind, unit, scale, is_odd in RULES[self.slot]:
            for key, series in data[metric].items():
                now = med(series, period)[0]
                normal, count = med(series, base)
                if now is not None and count >= 7 and is_odd(now, normal):
                    yield finding(kind, names[key], now / scale, normal / scale, unit)

    def _check_wired(self, params, leases, samples, period, history):
        """Yields new DHCP devices that were never seen on WLAN."""
        self.cur.execute(MIKROTIK_LEASE_DAYS_SQL, params)
        seen = defaultdict(set)
        for day, mac in self.cur.fetchall():
            seen[mac].add(day)

        # without history every device would appear as new
        if not any(days & history for days in seen.values()):
            return

        wlan = {mac.upper() for mac in samples}
        for mac, days in seen.items():
            if mac not in wlan and days & set(period) and not days & history:
                yield {
                    "kind": "New Wired Device",
                    "key": f"{clean(leases.get(mac))} ({mac[-8:]})",
                    "random_mac": mac[1] in "26AE",
                }

    def _check_ports(self, params, period, base):
        """Yields ports with more link downs or errors than usual."""
        self.cur.execute(MIKROTIK_PORTS_SQL, params)
        series = defaultdict(dict)
        for day, metric, port, count in self.cur.fetchall():
            series[metric, port][day] = count

        for (metric, port), days in series.items():
            kind, minimum = PORT_RULES[metric]
            now = sum(days.get(d, 0) for d in period)
            normal = sum(days.get(d, 0) for d in base) * len(period) / len(base)
            if now >= minimum and now > 3 * normal:
                yield finding(kind, clean(port), now, normal, "Count/Period")
