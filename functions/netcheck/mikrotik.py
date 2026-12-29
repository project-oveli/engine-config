"""Mikrotik network check functions"""

from helper import clean

MIKROTIK_LEASE_DAYS_SQL = """
SELECT DISTINCT date_trunc(%(slot)s, "time" AT TIME ZONE %(tz)s) AS day,
       upper(metric_labels->>'mac_address') AS mac
FROM metrics_hourly
WHERE source = 'prometheus' AND metric_key = 'mktxp_dhcp_lease_info'
  AND "time" >= %(start)s AND "time" < %(end)s
  AND metric_labels->>'mac_address' IS NOT NULL
  AND coalesce(metric_labels->>'active_address', '') <> ''
"""

MIKROTIK_PORTS_SQL = """
WITH h AS (
  SELECT "time", metric_key,
         concat_ws(' ', metric_labels->>'routerboard_name',
                   metric_labels->>'name') AS port,
         max(value_max) AS mx, min(value_min) AS mn
  FROM metrics_hourly
  WHERE source = 'prometheus'
    AND metric_key IN ('mktxp_link_downs_total',
                       'mktxp_switch_rx_fcs_error_total',
                       'mktxp_switch_rx_align_error_total',
                       'mktxp_interface_rx_error_total')
    AND "time" >= %(start)s AND "time" < %(end)s
  GROUP BY 1, 2, 3
), l AS (
  SELECT *, lag(mx) OVER (PARTITION BY metric_key, port ORDER BY "time") AS prev
  FROM h
)
SELECT date_trunc(%(slot)s, "time" AT TIME ZONE %(tz)s) AS day, metric_key, port,
       sum(CASE WHEN prev IS NULL THEN mx - mn
                WHEN mx >= prev THEN mx - prev
                ELSE mx END)::float8
FROM l
GROUP BY 1, 2, 3
"""

MIKROTIK_CLIENTS_SQL = """
WITH h AS (
  SELECT "time",
         split_part(metric_key, '_', 2) AS family,
         regexp_replace(metric_key, '^mktxp_(wlan|capsman)_clients_', '') AS metric,
         metric_labels->>'mac_address' AS mac,
         max(metric_labels->>'dhcp_name') AS name,
         max(value_max) AS mx, min(value_min) AS mn,
         sum(value_sum) AS total, sum(sample_count) AS n
  FROM metrics_hourly
  WHERE source = 'prometheus'
    AND metric_key IN ('mktxp_wlan_clients_rx_bytes_total',
                       'mktxp_wlan_clients_tx_bytes_total',
                       'mktxp_wlan_clients_signal_strength',
                       'mktxp_capsman_clients_rx_bytes_total',
                       'mktxp_capsman_clients_tx_bytes_total',
                       'mktxp_capsman_clients_signal_strength')
    AND "time" >= %(start)s AND "time" < %(end)s
  GROUP BY 1, 2, 3, 4
), l AS (
  SELECT *, lag(mx) OVER w AS prev, lag("time") OVER w AS prev_time
  FROM h
  WINDOW w AS (PARTITION BY family, metric, mac ORDER BY "time")
), d AS (
  SELECT *, CASE WHEN prev IS NULL OR "time" - prev_time > interval '3 hours'
                 THEN mx - mn
                 WHEN mx >= prev THEN mx - prev
                 ELSE mx END AS delta
  FROM l
), f AS (
  SELECT date_trunc(%(slot)s, "time" AT TIME ZONE %(tz)s) AS day, mac, family,
         max(name) AS name,
         sum(delta) FILTER (WHERE metric = 'rx_bytes_total') AS up,
         sum(delta) FILTER (WHERE metric = 'tx_bytes_total') AS down,
         sum(total) FILTER (WHERE metric = 'signal_strength')
           / nullif(sum(n) FILTER (WHERE metric = 'signal_strength'), 0) AS sig,
         coalesce(sum(n) FILTER (WHERE metric = 'signal_strength'), 0) AS n
  FROM d WHERE mac IS NOT NULL
  GROUP BY 1, 2, 3
)
SELECT day, mac, max(name), max(up)::float8, max(down)::float8,
       max(sig)::float8, max(n)::float8
FROM f
GROUP BY 1, 2
"""

MIKROTIK_CONN_SQL = """
SELECT date_trunc(%(slot)s, "time" AT TIME ZONE %(tz)s) AS day,
       metric_labels->>'src_address' AS ip,
       max(metric_labels->>'dhcp_name'),
       (sum(value_sum) / nullif(sum(sample_count), 0))::float8
FROM metrics_hourly
WHERE source = 'prometheus' AND metric_key = 'mktxp_connection_stats'
  AND "time" >= %(start)s AND "time" < %(end)s
  AND metric_labels->>'src_address' ~ '^(192[.]168|10)[.]'
GROUP BY 1, 2
"""


class MikrotikQueries:
    """Queries for Mikrotik network data."""

    LEASE_NAMES_SQL = MIKROTIK_LEASE_DAYS_SQL
    CLIENTS_SQL = MIKROTIK_CLIENTS_SQL
    CONN_SQL = MIKROTIK_CONN_SQL

    def __init__(self, cur, params):
        """Initializes the MikrotikQueries with a cursor and parameters."""
        self.cur = cur
        self.params = params
        self.leases = self.load_leases(params)

    def load_leases(self, params):
        """Loads the Mikrotik leases from the database."""
        self.cur.execute(self.LEASE_NAMES_SQL, params)
        return dict(self.cur.fetchall())

    def load_clients(self, names, data):
        """Loads the Mikrotik clients from the database."""
        if self.leases is None:
            raise RuntimeError("Leases not loaded")

        self.cur.execute(self.CLIENTS_SQL, self.params)
        for day, mac, name, up, down, sig, n in self.cur.fetchall():
            label = name or self.leases.get(mac.upper())
            names[mac] = f"{clean(label)} ({mac[-8:]})"
            data["upload"][mac][day] = up
            data["download"][mac][day] = down
            data["signal"][mac][day] = sig
            data["samples"][mac][day] = n

    def load_connections(self, names, data):
        """Loads the Mikrotik connections from the database."""
        if self.leases is None:
            raise RuntimeError("Leases not loaded")

        self.cur.execute(self.CONN_SQL, self.params)
        for day, ip, name, avg in self.cur.fetchall():
            names[ip] = f"{clean(name)} ({ip})"
            data["conn"][ip][day] = avg
