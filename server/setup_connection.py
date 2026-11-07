"""Prepare an IP-and-port connection without a domain or purchased certificate."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import secrets

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from overlay.pilot_match import normalize_endpoint


def prepare(directory: Path, host: str, port: int, ucid: str = "", *, dcs_endpoint: str = "") -> None:
    if not 1 <= port <= 65535:
        raise ValueError("Port must be between 1 and 65535")
    endpoint = normalize_endpoint(dcs_endpoint or f"{host}:10308")
    if dcs_endpoint and not endpoint:
        raise ValueError("DCS endpoint must contain an IPv4 address and game port")
    ucid = ucid.lower()
    if ucid and (len(ucid) != 32 or any(c not in "0123456789abcdef" for c in ucid)):
        raise ValueError("DCS UCID must be 32 hexadecimal characters")
    directory.mkdir(parents=True, exist_ok=True)
    cert_path, key_path = directory / "server.crt", directory / "server.key"
    if cert_path.exists() != key_path.exists():
        raise ValueError("Incomplete server certificate/key pair; restore the missing file")
    if cert_path.exists():
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
        if cert.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo) != key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo):
            raise ValueError("Server certificate and private key do not match")
    else:
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Growler EW server")])
        now = datetime.now(timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(minutes=5))
                .not_valid_after(now + timedelta(days=3650)).sign(key, hashes.SHA256()))
        with key_path.open("xb") as output:
            output.write(key.private_bytes(serialization.Encoding.PEM,
                         serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        with cert_path.open("xb") as output:
            output.write(cert.public_bytes(serialization.Encoding.PEM))
    fingerprint = cert.fingerprint(hashes.SHA256()).hex()
    if not ucid:
        connection_path = directory / "connection.local.json"
        profile = dict(host=host, port=port, cert_sha256=fingerprint, ca_file="")
        if endpoint:
            profile["dcs_endpoint"] = endpoint
        connection_path.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
        print(f"Shared server profile: {connection_path.resolve()}")
        print(f'Run: python -m server.bridge --port {port} --cert "{cert_path.resolve()}" --key "{key_path.resolve()}"')
        return
    pilot_path = directory / f"pilot-{ucid}.local.json"
    if pilot_path.exists():
        raise ValueError("Pilot config already exists; keep its existing credential")
    token = secrets.token_hex(16)
    pilot_path.write_text(json.dumps(dict(host=host, port=port, token=token,
                                        cert_sha256=fingerprint, ca_file=""), indent=2) + "\n", encoding="utf-8")
    # A fragment can be merged into an existing users table without overwriting it.
    mapping = directory / f"pilot-{ucid}.mapping.local.lua"
    mapping.write_text(f'["{token}"] = "{ucid}",\n', encoding="ascii")
    print(f"Pilot configuration: {pilot_path.resolve()}")
    print(f"Merge the entry in {mapping.resolve()} into the hook users table.")
    print(f"Server certificate SHA-256: {fingerprint}")
    print(f'Run: python -m server.bridge --port {port} --cert "{cert_path.resolve()}" --key "{key_path.resolve()}"')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="IP/DNS address pilots connect to")
    parser.add_argument("--port", type=int, default=44321)
    parser.add_argument("--dcs-endpoint", default="", help="DCS server IPv4 address and game port")
    parser.add_argument("--ucid", default="", help="optional legacy manual pilot mapping")
    parser.add_argument("--directory", type=Path, default=Path("config/private"))
    args = parser.parse_args()
    prepare(args.directory, args.host, args.port, args.ucid, dcs_endpoint=args.dcs_endpoint)


if __name__ == "__main__":
    main()
