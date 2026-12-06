#!/usr/bin/env python3
"""Read the hub's paired-device list (safe, read-only: a5 00 01).

Requires:
    export OOL_BIND_KEY   # hub password
    export OOL_HOST       # hub IP, or pass --host

This does not start an RF scan and does not bind or unbind anything.

Device key suffixes are printed as XX unless you pass --show-keys
(those suffixes are unique to your hub and should not be published).
"""
from __future__ import annotations

import argparse, os, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ool_client as c


def _redact_key(key_hex: str, show: bool) -> str:
    key_hex = key_hex.lower()
    if show or len(key_hex) < 4:
        return key_hex
    return key_hex[:4] + "XX" * ((len(key_hex) - 4) // 2)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", default=os.environ.get("OOL_HOST"))
    ap.add_argument("--show-keys", action="store_true",
                    help="Print full 6-byte device keys (keep private)")
    args = ap.parse_args()
    if not args.host:
        sys.exit("pass --host or set OOL_HOST")
    key = os.environ.get("OOL_BIND_KEY")
    if not key:
        sys.exit("set OOL_BIND_KEY to the hub password")

    # Prefer the integration parser when present; otherwise print raw frames.
    proto = None
    proto_path = Path(__file__).resolve().parents[1] / "custom_components/ool/protocol.py"
    if proto_path.exists():
        import importlib.util
        spec = importlib.util.spec_from_file_location("ool_proto", proto_path)
        proto = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(proto)

    hub = c.OOLHub(args.host, key, timeout=5)
    hub.connect()
    hub.recv_frames(0.5)
    hub.sock.sendall(bytes.fromhex("0300a50001"))
    frames = []
    t = time.time()
    while time.time() - t < 6:
        frames += hub.recv_frames(1.0)
    hub.close()

    listed = False
    for f in frames:
        body = f[2:] if len(f) >= 2 else f
        if not body or body[0] != 0xA5:
            continue
        if proto is not None:
            parsed = proto.parse_device_list(body)
            if parsed is None:
                continue
            listed = True
            print(f"group: 0x{parsed.group:04X}  (example format; this is your hub's group id)")
            print(f"devices: {len(parsed.devices)}  bound: {len(parsed.bound)}")
            for d in parsed.devices:
                key_s = _redact_key(d["key"], args.show_keys)
                slot = d["slot"] if d["bound"] else "unbound"
                print(f"  {d['type'] or 'unknown':40}  product={d['product_id']:<4} slot={slot}  key={key_s}")
        else:
            print(body.hex(" "))
            listed = True
    if not listed:
        print("no device-list reply received")
        for f in frames:
            print(f.hex(" "))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
