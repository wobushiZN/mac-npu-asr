"""Local-only settings shared by AppKit and the API process."""

import ipaddress
import json
import os
from pathlib import Path

PATH = Path(".state/settings.json")
TAIL = ipaddress.ip_network("100.64.0.0/10")


def settings():
    raw = json.loads(PATH.read_text()) if PATH.exists() else {}
    idle = int(os.getenv("IDLE_SECONDS", raw.get("idle", 300)))
    mode = raw.get("mode", "ane")
    if mode not in ("ane", "mlx") or not 0 <= idle <= 86400:
        raise ValueError("Invalid local settings")
    return {
        "mode": mode,
        "idle": idle,
        "lan": raw.get("lan") is True,
        "tail": raw.get("tail") is True,
    }
