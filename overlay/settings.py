"""Load the native DCS-session connection profile."""
import json
from pathlib import Path


def load_settings(path: Path) -> dict:
    settings = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(settings, dict) or settings.get("transport") != "dcs-session":
        raise ValueError(f"Select the DCS session profile (config/connection.session.json): {path}")
    return settings
