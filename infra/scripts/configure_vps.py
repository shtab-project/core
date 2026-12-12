"""Generate a separate, repeatable VPS configuration without copying local secrets."""

import argparse
import ipaddress
import os
import secrets
from pathlib import Path

SECRET_KEYS = ("PG_PASS", "SHTAB_DB_PASS", "REDIS_PASS", "SHTAB_SECRET_KEY")


def configure(root: Path, host: str, port: int = 80) -> Path:
    address = ipaddress.ip_address(host)
    if address.version != 4 or address.is_unspecified or address.is_multicast:
        raise ValueError("Provide the VPS IPv4 address")
    if not 1 <= port <= 65535:
        raise ValueError("The port must be in the range 1–65535")
    destination = root / "infra" / "vps"
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(destination, 0o700)
    target = destination / ".env"
    existing = {}
    if target.exists():
        for line in target.read_text("utf-8").splitlines():
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                existing[key] = value
        for key in SECRET_KEYS:
            if not existing.get(key):
                raise ValueError(
                    f"Existing {target} is missing {key}; restore the configuration"
                )
        if existing.get("SHTAB_HOST") != host or existing.get("SHTAB_WEB_PORT") != str(
            port
        ):
            raise ValueError(
                "Address or port differs from the saved one. Use the previous values"
            )
    values = {
        "SHTAB_HOST": host,
        "SHTAB_WEB_PORT": str(port),
        "SHTAB_PUBLIC_URL": f"http://{host}" + (f":{port}" if port != 80 else ""),
        **{key: secrets.token_urlsafe(48) for key in SECRET_KEYS},
        **existing,
    }
    if not target.exists():
        with target.open("x", encoding="utf-8", newline="\n") as output:
            output.write("".join(f"{key}={value}\n" for key, value in values.items()))
    os.chmod(target, 0o600)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=80)
    args = parser.parse_args()
    try:
        path = configure(Path(__file__).resolve().parents[2], args.host, args.port)
    except ValueError as error:
        parser.error(str(error))
    print(f"Configuration ready: {path}")


if __name__ == "__main__":
    main()
