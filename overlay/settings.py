"""Shared connection settings for desktop and windowless DCS clients."""
import json
from pathlib import Path
import secrets


def load_settings(path: Path) -> dict:
    settings = json.loads(path.read_text(encoding="utf-8"))
    transport = settings.get("transport", "tls")
    if transport == "dcs-session":
        return settings
    if transport != "tls":
        raise ValueError(f"Invalid transport in {path}")
    if not settings.get("host"):
        raise ValueError(f"Missing 'host' in {path}")
    if not settings.get("token"):
        private_path = path.with_name(path.stem + ".pilot.local.json")
        if private_path.exists():
            credentials = json.loads(private_path.read_text(encoding="utf-8"))
        else:
            credentials = {"token": secrets.token_hex(16), "pair_code": secrets.token_hex(16)}
            with private_path.open("x", encoding="utf-8") as output:
                json.dump(credentials, output, indent=2)
        settings.update({key: credentials[key] for key in ("token", "pair_code")})
    if settings.get("ca_file"):
        ca_path = Path(settings["ca_file"]).expanduser()
        if not ca_path.is_absolute():
            ca_path = (path.parent / ca_path).resolve()
        settings["ca_file"] = str(ca_path)
    return settings
