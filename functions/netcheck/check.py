"""Network check functions"""

import psycopg2

from helper import MODES
from analyzer import Analyzer
from oveli import Context

# API_URL = "https://inference.hetzner.com/v1/chat/completions"
# API_KEY = os.environ.get("HETZNER_TOKEN")
# MODEL = os.environ.get("HETZNER_MODEL")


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

            if not findings:
                print("No anomalies detected")
                return {}
    finally:
        if conn:
            conn.close()

    return findings
