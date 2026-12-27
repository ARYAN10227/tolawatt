"""Keep Sentry envelopes on disk while there is no internet, send them later.

    python outbox.py            # needs SENTRY_DSN in the environment or in .env
"""
import json
import os
import pathlib
import sys
import time
from datetime import datetime, timezone

import sentry_sdk
from sentry_sdk.transport import Transport

HERE = pathlib.Path(__file__).parent
BOX = HERE / "outbox"
OFFLINE_DSN = "https://0123456789abcdef0123456789abcdef@offline.invalid/1"


class Outbox(Transport):
    """Every envelope becomes one file. Nothing touches the network."""

    def capture_envelope(self, envelope):
        BOX.mkdir(exist_ok=True)
        name = f"{time.time_ns()}.envelope"
        (BOX / (name + ".part")).write_bytes(envelope.serialize())
        (BOX / (name + ".part")).rename(BOX / name)


def dsn():
    if os.environ.get("SENTRY_DSN"):
        return os.environ["SENTRY_DSN"]
    env = HERE / ".env"
    for line in env.read_text().splitlines() if env.exists() else []:
        if line.startswith("SENTRY_DSN="):
            return line.split("=", 1)[1].strip().strip('"')
    return None


def send(raw, target):
    """Point one stored envelope at the real project and post it."""
    import urllib3
    from sentry_sdk.utils import Dsn
    real, fake = Dsn(target), Dsn(OFFLINE_DSN)
    raw = raw.replace(fake.public_key.encode(), real.public_key.encode()).replace(OFFLINE_DSN.encode(), target.encode())
    # Sentry compares sent_at with its own clock and shifts the spans by the difference.
    # A trace stored for hours must therefore say it is being sent now.
    head, _, rest = raw.partition(b"\n")
    head = json.loads(head)
    head["sent_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    raw = json.dumps(head).encode() + b"\n" + rest
    auth = real.to_auth(f"sentry.python/{sentry_sdk.VERSION}")
    return urllib3.PoolManager().request("POST", auth.get_api_url(), body=raw, headers={
        "Content-Type": "application/x-sentry-envelope", "X-Sentry-Auth": auth.to_header()}).status


def main():
    target = dsn()
    if not target:
        sys.exit("Set SENTRY_DSN, or put SENTRY_DSN=... in .env")
    sent = HERE / "sent"
    sent.mkdir(exist_ok=True)
    files = sorted(BOX.glob("*.envelope"))
    for f in files:
        status = send(f.read_bytes(), target)
        if status != 200:
            sys.exit(f"Sentry said {status} for {f.name}. It stays in the outbox.")
        f.rename(sent / f.name)
    print(f"sent {len(files)} envelopes")


if __name__ == "__main__":
    main()
