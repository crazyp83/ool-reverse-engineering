#!/usr/bin/env python3
"""Send a short DDP or E1.31 test pattern to the Orchestra of Lights bridge in Home Assistant.

    python3 tools/ool_bridge_send.py --host 192.0.2.10 --protocol ddp --seconds 4
    python3 tools/ool_bridge_send.py --host 192.0.2.10 --protocol e131 --universe 1 --start 1

Sends red, green, blue (one second each, 20 packets a second) to channels start..start+2.
The integration forwards at most 4 changes a second to the hub. Stop sending and, with
"Restore the earlier look" on, the hub goes back to what it showed before after 5 seconds.
"""
import argparse, socket, struct, time

ACN = b"ASC-E1.17\x00\x00\x00"


def ddp(offset, data, seq):
    return bytes([0x41, seq & 0x0F, 0x01, 0x01]) + struct.pack(">IH", offset, len(data)) + data


def e131(universe, slots, seq):
    n = len(slots) + 1
    pkt = bytearray(126 + len(slots))
    struct.pack_into(">HH12s", pkt, 0, 0x0010, 0, ACN)
    struct.pack_into(">HI16s", pkt, 16, 0x7000 | (109 + n), 4, b"ool-bridge-send!")
    struct.pack_into(">HI", pkt, 38, 0x7000 | (87 + n), 2)
    pkt[44:44 + 64] = b"ool_bridge_send".ljust(64, b"\x00")
    pkt[108] = 100; pkt[111] = seq & 0xFF
    struct.pack_into(">H", pkt, 113, universe)
    struct.pack_into(">HBBHHH", pkt, 115, 0x7000 | (10 + n), 2, 0xA1, 0, 1, n)
    pkt[126:] = slots
    return bytes(pkt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True)
    ap.add_argument("--protocol", choices=["ddp", "e131"], default="ddp")
    ap.add_argument("--port", type=int)
    ap.add_argument("--universe", type=int, default=1)
    ap.add_argument("--start", type=int, default=1, help="start channel (1-based)")
    ap.add_argument("--seconds", type=float, default=3.0)
    a = ap.parse_args()
    port = a.port or (5568 if a.protocol == "e131" else 4048)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    colours = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
    t0, seq = time.monotonic(), 0
    while time.monotonic() - t0 < a.seconds:
        rgb = colours[int(time.monotonic() - t0) % 3]
        if a.protocol == "ddp":
            pkt = ddp(a.start - 1, bytes(rgb), seq)
        else:
            slots = bytearray(max(3, a.start + 2)); slots[a.start - 1:a.start + 2] = bytes(rgb)
            pkt = e131(a.universe, bytes(slots), seq)
        sock.sendto(pkt, (a.host, port))
        seq += 1
        time.sleep(0.05)
    print(f"sent {seq} {a.protocol.upper()} packets to {a.host}:{port}")


if __name__ == "__main__":
    main()
