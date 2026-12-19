"""Checks the seal status of a Vault server."""

import os
import requests
from oveli import Context


SYSTEM_CA = "/usr/local/share/ca-certificates/HL-RootCA.crt" # "/etc/ssl/certs/ca-certificates.crt"

def handle(variables: dict, _ctx: Context):
    """Handles the variables for checking the seal status of a Vault server."""

    url = variables["url"].strip("/")
    verify = variables.get("ca") or (SYSTEM_CA if os.path.exists(SYSTEM_CA) else True)
    try:
        response = requests.get(f"{url}/v1/sys/seal-status", timeout=10, verify=verify)
        response.raise_for_status()
        status = response.json()

        return {
            "url": url,
            "sealed": status["sealed"],
            "initialized": status.get("initialized"),
            "progress": status.get("progress"),
            "threshold": status.get("t"),
        }
    except requests.RequestException as e:
        return {
            "url": url,
            "error": str(e)
        }
