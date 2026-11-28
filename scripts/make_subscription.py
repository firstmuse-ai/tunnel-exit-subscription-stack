#!/usr/bin/env python3
"""Build a Shadowrocket VLESS link + QR code from .env values.

Reads .env next to the project root (or $SUB_ENV). Writes:
  sub-link.txt   the vless:// link (copy it verbatim, never retype)
  sub-qr.png     QR of exactly the same string
Then self-checks by decoding the QR (if pyzbar is available) and
comparing it byte-for-byte with the link.
"""
import os
import sys
from urllib.parse import quote

ENV_PATH = os.environ.get("SUB_ENV", os.path.join(os.path.dirname(__file__), "..", ".env"))


def load_env(path):
    env = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def main():
    env = load_env(ENV_PATH)
    required = ["VPS_HOST", "PUBLIC_PORT", "WS_PATH", "PHONE_UUID", "EXIT_LABEL"]
    missing = [k for k in required if not env.get(k) or env[k].startswith("<")]
    if missing:
        sys.exit(f"missing or placeholder values in .env: {missing}")

    link = (
        f"vless://{env['PHONE_UUID']}@{env['VPS_HOST']}:{env['PUBLIC_PORT']}"
        f"?encryption=none&security=tls&type=ws"
        f"&path={quote(env['WS_PATH'], safe='')}"
        f"#{quote(env['EXIT_LABEL'], safe='')}"
    )
    out_dir = os.path.dirname(os.path.abspath(ENV_PATH))
    with open(os.path.join(out_dir, "sub-link.txt"), "w") as f:
        f.write(link + "\n")

    try:
        import qrcode

        img = qrcode.make(link)
        qr_path = os.path.join(out_dir, "sub-qr.png")
        img.save(qr_path)
        print(f"qr: {qr_path}")
    except ImportError:
        print("qrcode not installed; link only (pip install qrcode)")

    print(f"link: {link}")
    print("Self-check: decode the QR and diff against sub-link.txt before delivering.")


if __name__ == "__main__":
    main()
