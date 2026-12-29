"""Network check functions"""

import time

import psycopg2

from helper import MODES
from analyzer import Analyzer
from oveli import Context

# API_URL = "https://inference.hetzner.com/v1/chat/completions"
# API_KEY = os.environ.get("HETZNER_TOKEN")
# MODEL = os.environ.get("HETZNER_MODEL")


# Runs do not start at exactly the same second: a reminder must not slip by an hour.
TOLERANCE_MS = 10 * 60 * 1000


def not_reported(findings: list, reported: dict, hours: float) -> list:
    """Leaves out findings that were reported for the same device in the last hours.

    `reported` holds the time in ms by "kind|key", see `remember` in the automation.
    """
    since = time.time() * 1000 - hours * 3600 * 1000 + TOLERANCE_MS
    fresh = []
    for found in findings:
        if reported.get(f"{found['kind']}|{found['key']}", 0) > since:
            print(f"Already reported: {found['kind']}, {found['key']}")
        else:
            fresh.append(found)
    return fresh


def handle(variables: dict, ctx: Context):
    """Reports the hosts whose stage changed since the last run."""

    db_url = ctx.env("OVELI_APP_DATABASE_URL")
    conn = None

    try:
        mode = variables.get("mode")
    except Exception as e:
        raise RuntimeError(f"Failed to read mode: {e}") from e

    if mode not in MODES:
        raise ValueError(f"Invalid mode: {mode}")

    try:
        conn = psycopg2.connect(db_url)
        conn.set_session(readonly=True)
    except Exception as e:
        raise RuntimeError(f"Failed to connect to database: {e}") from e

    try:
        with conn.cursor() as cur:
            findings = Analyzer(cur, mode).run()
    finally:
        if conn:
            conn.close()

    ignore_hours = variables.get("ignore_hours", 0)
    if ignore_hours:
        findings = not_reported(findings, ctx.state.get("reported") or {}, ignore_hours)

    if not findings:
        print("No anomalies detected")
        return {}

    return findings
