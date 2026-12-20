"""Checks how long the TLS certificates of some hosts are still valid."""

import os
import socket
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from oveli import Context

# Same private CA as vault/check.py, trusted in addition to the public ones
SYSTEM_CA = "/usr/local/share/ca-certificates/HL-RootCA.crt"
MAX_BODY_CHARS = 1000  # FCM: 4 KB max


def parse_host(entry: str) -> tuple[str, int]:
    """Accepts `host`, `host:port` and URLs."""
    parts = urlsplit(entry if "://" in entry else f"//{entry}")
    if not parts.hostname:
        raise ValueError(f"invalid host: {entry!r}")
    return parts.hostname, parts.port or 443


def days_left(host: str, port: int, ca: str | None) -> float:
    """Days until the certificate expires; raises if it is not valid."""
    tls = ssl.create_default_context()
    if ca:
        tls.load_verify_locations(ca)
    with socket.create_connection((host, port), timeout=10) as connection:
        with tls.wrap_socket(connection, server_hostname=host) as secure:
            expires = ssl.cert_time_to_seconds(secure.getpeercert()["notAfter"])
    return (expires - time.time()) / 86400


def check(entry: str, warn_days: int, ca: str | None) -> dict:
    """`stage` is what is compared with the last run; "ok" is never reported."""
    host, port = parse_host(entry)
    name = host if port == 443 else f"{host}:{port}"
    for attempt in range(2):
        try:
            days = days_left(host, port, ca)
            break
        except ssl.SSLCertVerificationError as error:
            # also the result for a certificate that has already expired
            return {"name": name, "stage": "invalid", "text": f"{name}: {error.verify_message}"}
        except OSError as error:
            if attempt == 1:
                return {"name": name, "stage": "unreachable", "text": f"{name}: {error}"}
            time.sleep(3)

    # The smallest limit that is reached: 14, 7, 3 or 1 days
    reached = [limit for limit in (warn_days, 7, 3, 1) if days <= limit]
    stage = str(min(reached)) if reached else "ok"
    return {
        "name": name,
        "stage": stage,
        "days": int(days),
        "text": f"{name}: {int(days)} days left"
    }


def handle(variables: dict, ctx: Context):
    """Reports the hosts whose stage changed since the last run."""
    ca = variables.get("ca") or (SYSTEM_CA if os.path.exists(SYSTEM_CA) else None)
    warn_days = int(variables.get("warn_days", 14))
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda entry: check(entry, warn_days, ca), variables["hosts"]))

    previous = ctx.state.get("stages") or {}
    for result in results:
        print(f"{result['text']} ({result['stage']})")
    news = [r for r in results if r["stage"] not in ("ok", previous.get(r["name"]))]

    return {
        "send": bool(news),
        "title": "🔐 Certificate problem"
            if len(news) == 1 else f"🔐 {len(news)} certificate problems",
        "body": "\n".join(r["text"] for r in news)[:MAX_BODY_CHARS],
        "stages": {r["name"]: r["stage"] for r in results},
        "results": results,
    }
