"""Offline tests for hub-generation gating (playlist frame, classify, fake hubs).

Run from the repository root:  python3 tests/test_hub_versions.py
"""
from __future__ import annotations

import asyncio
import importlib.util
import io
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("p", ROOT / "custom_components/ool/protocol.py")
p = importlib.util.module_from_spec(spec)
sys.modules["p"] = p
spec.loader.exec_module(p)
p.SESSION_GAP = p.FAILURE_GAP = 0.0

fails = 0


def check(name, got, want=True):
    global fails
    ok = got == want
    fails += 0 if ok else 1
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  got {got!r} want {want!r}"))


# --- unit: supports_playlist12 / classify_hub ---
check("5.6.3 radio 3 is 6-slot", p.supports_playlist12("5.6.3", 3), False)
check("5.7.2 radio 3 is 6-slot (string compare is not >=)", p.supports_playlist12("5.7.2", 3), False)
check("5.7.3 radio 3 is 12-slot", p.supports_playlist12("5.7.3", 3), True)
check("5.8.3 radio 4 is 12-slot", p.supports_playlist12("5.8.3", 4), True)
check("5.8.3 radio 2 is 6-slot", p.supports_playlist12("5.8.3", 2), False)
check("missing radio is 6-slot", p.supports_playlist12("5.8.3", None), False)
check("missing version is 6-slot", p.supports_playlist12(None, 4), False)
check("5.10.0 radio 4 is 6-slot (lexical quirk matches the app)", p.supports_playlist12("5.10.0", 4), False)
check("3.6.6 radio 0 is 6-slot", p.supports_playlist12("3.6.6", 0), False)

c563 = p.classify_hub("5.6.3", 3)
check("5.6.3 generation", c563["generation"], "2023 (5.5–5.6)")
check("5.6.3 clients", c563["max_tcp_clients"], 3)
check("5.6.3 slots", c563["playlist_slots"], 6)
check("5.6.3 not untested", c563["untested"], False)
check("5.6.3 update frame", c563["firmware_update_frame"], "a6 0b")

c572 = p.classify_hub("5.7.2", 3)
check("5.7.2 generation is V2", c572["generation"], "V2 (5.7.2+)")
check("5.7.2 clients is 1", c572["max_tcp_clients"], 1)
check("5.7.2 slots is 6", c572["playlist_slots"], 6)
check("5.7.2 update frame", c572["firmware_update_frame"], "a6 bb")
check("5.7.2 not untested", c572["untested"], False)

c583 = p.classify_hub("5.8.3", 4)
check("5.8.3 generation is V2", c583["generation"], "V2 (5.7.2+)")
check("5.8.3 slots is 12", c583["playlist_slots"], 12)
check("5.8.3 clients is 1", c583["max_tcp_clients"], 1)
check("5.8.3 not untested", c583["untested"], False)
check("5.8.3 update frame", c583["firmware_update_frame"], "a6 bb")

clow = p.classify_hub("5.8.3", 2)
check("radio < 3 on 5.8.3 is untested", clow["untested"], True)
check("radio < 3 is 6-slot", clow["playlist_slots"], 6)
check("radio < 3 still labelled V2", clow["generation"], "V2 (5.7.2+)")

ct = p.classify_hub("3.6.6", 0)
check("Tower generation", ct["generation"], "Tower (3.x, unsupported/untested)")
check("Tower untested", ct["untested"], True)
check("Tower update frame", ct["firmware_update_frame"], "a6 0b")

check("5.6.3 does not allow Op. 2 songs", c563["supports_op2_songs"], False)
check("5.7.2 V2 allows Op. 2 songs (even with a 6-slot playlist)", c572["supports_op2_songs"], True)
check("5.8.3 allows Op. 2 songs", c583["supports_op2_songs"], True)
check("Tower does not allow Op. 2 songs", ct["supports_op2_songs"], False)

pl6 = p.body_playlist([1, 0, 2, 3, 5, 4], "5.6.3", 3)
check("body_playlist 5.6.3 uses aa 05", pl6[:5], bytes([0xAA, 0, 0, 0x05, 0]))
pl12 = p.body_playlist([1, 0, 2, 3, 5, 4], "5.8.3", 4)
check("body_playlist 5.8.3 uses aa 06", pl12[:5], bytes([0xAA, 0, 0, 0x06, 0]))
pl572 = p.body_playlist([1, 0, 2, 3, 5, 4], "5.7.2", 3)
check("body_playlist 5.7.2 uses aa 05", pl572[:5], bytes([0xAA, 0, 0, 0x05, 0]))

# both update frames stay blocked
for raw in (b"\xa6\x0b", b"\xa6\xbb"):
    try:
        p.guard(raw)
        check(f"{raw.hex()} blocked", False, True)
    except p.OOLBlockedFrame:
        check(f"{raw.hex()} blocked", True, True)


async def run_fake(ver: bytes, send, expect_aa06: bool | None = None):
    """Stand up a hub that identifies as ver (maj min pat radio) and run send(client)."""
    received: list[bytes] = []
    hub_state = {"songs": [1, 0, 2, 3, 5, 4] + [255] * 6, "rejected_aa06": False}

    async def hub(r, w):
        buf = b""
        try:
            while True:
                d = await r.read(4096)
                if not d:
                    break
                fr, buf = p.split_frames(buf + d)
                for f in fr:
                    received.append(f)
                    if f[:4] == bytes([0xAA, 0, 0, 0xE1]):
                        w.write(p.frame(b"\xaa\x01"))
                    elif f[:2] == b"\xa0\x00":
                        w.write(p.frame(f))
                    elif f[:2] == b"\xa0\x01":
                        w.write(p.frame(b"\xa0\x01\x01"))
                    elif f[:2] == b"\xa6\x02":
                        w.write(p.frame(b"\xa6\x02" + ver))
                    elif f[:4] == bytes([0xAA, 0, 0, 0x06]) and len(f) >= 17:
                        if expect_aa06 is False:
                            hub_state["rejected_aa06"] = True
                        else:
                            hub_state["songs"] = list(f[5:17])
                    elif f[:4] == bytes([0xAA, 0, 0, 0x05]) and len(f) >= 11:
                        hub_state["songs"] = list(f[5:11]) + hub_state["songs"][6:]
                    elif f[:2] == b"\xa6\x01":
                        b = bytearray(41)
                        b[0] = 0xA6
                        b[1] = 1
                        b[7:13] = bytes(hub_state["songs"][:6])
                        b[13] = 0
                        b[14] = 4
                        b[15:18] = bytes([0, 86, 102])
                        b[32] = 40
                        b[33] = 0
                        b[35:41] = bytes(hub_state["songs"][6:])
                        w.write(p.frame(bytes(b)))
                    elif f[:2] == b"\xa6\x0a":
                        w.write(p.frame(b"\xa6\x0a\xff"))
                await w.drain()
        except Exception as e:
            print("hub err", e)

    srv = await asyncio.start_server(hub, "127.0.0.1", 0)
    port = srv.sockets[0].getsockname()[1]
    c = p.OOLClient("127.0.0.1", "testkey", port)
    try:
        result = await send(c)
    finally:
        srv.close()
        await srv.wait_closed()
    return result, c, received, hub_state


async def fake_tests():
    global fails

    # 5.6.3, radio 3
    st, c, rec, hs = await run_fake(b"\x05\x06\x03\x03", lambda cl: cl.async_get_state())
    check("fake 5.6.3 version", c.version, "5.6.3")
    check("fake 5.6.3 radio", c.radio_version, 3)
    check("fake 5.6.3 state radio", st.radio_version, 3)
    check("fake 5.6.3 generation", c.hub_info["generation"], "2023 (5.5–5.6)")
    check("fake 5.6.3 clients", c.hub_info["max_tcp_clients"], 3)
    frame = p.body_playlist([5, 4, 3, 2, 1, 0], c.version, c.radio_version)
    check("fake 5.6.3 builder is 6-slot", frame[3], 0x05)
    st2, c, rec, hs = await run_fake(
        b"\x05\x06\x03\x03",
        lambda cl: cl.async_command([p.body_playlist([5, 4, 3, 2, 1, 0], "5.6.3", 3)]),
        expect_aa06=False,
    )
    check("fake 5.6.3 playlist write keeps slots 7-12", st2.songs, [5, 4, 3, 2, 1, 0] + [255] * 6)
    check("fake 5.6.3 did not receive aa 06", hs["rejected_aa06"], False)
    check("fake 5.6.3 received aa 05", any(f[:4] == bytes([0xAA, 0, 0, 0x05]) for f in rec), True)

    # 5.7.2 exactly, radio 3: V2 hardware/firmware line, still 6-slot
    st, c, rec, hs = await run_fake(b"\x05\x07\x02\x03", lambda cl: cl.async_get_state())
    check("fake 5.7.2 version", c.version, "5.7.2")
    check("fake 5.7.2 generation", c.hub_info["generation"], "V2 (5.7.2+)")
    check("fake 5.7.2 slots", c.hub_info["playlist_slots"], 6)
    check("fake 5.7.2 clients", c.hub_info["max_tcp_clients"], 1)
    st2, c, rec, hs = await run_fake(
        b"\x05\x07\x02\x03",
        lambda cl: cl.async_command([p.body_playlist([0, 1, 2, 3, 4, 5], "5.7.2", 3)]),
        expect_aa06=False,
    )
    check("fake 5.7.2 playlist is 6-slot write", st2.songs[:6], [0, 1, 2, 3, 4, 5])
    check("fake 5.7.2 did not receive aa 06", any(f[:4] == bytes([0xAA, 0, 0, 0x06]) for f in rec), False)

    # 5.8.3, radio 4
    st, c, rec, hs = await run_fake(b"\x05\x08\x03\x04", lambda cl: cl.async_get_state())
    check("fake 5.8.3 version", c.version, "5.8.3")
    check("fake 5.8.3 radio", c.radio_version, 4)
    check("fake 5.8.3 generation", c.hub_info["generation"], "V2 (5.7.2+)")
    check("fake 5.8.3 slots", c.hub_info["playlist_slots"], 12)
    check("fake 5.8.3 clients", c.hub_info["max_tcp_clients"], 1)
    st2, c, rec, hs = await run_fake(
        b"\x05\x08\x03\x04",
        lambda cl: cl.async_command([p.body_playlist([5, 4, 3, 2, 1, 0, 6, 7, 8, 9, 10, 11], "5.8.3", 4)]),
    )
    check("fake 5.8.3 12-slot write", st2.songs, [5, 4, 3, 2, 1, 0, 6, 7, 8, 9, 10, 11])
    check("fake 5.8.3 received aa 06", any(f[:4] == bytes([0xAA, 0, 0, 0x06]) for f in rec), True)

    # radio byte < 3 (even with a 5.8.3 version string)
    log = io.StringIO()
    handler = logging.StreamHandler(log)
    logger = logging.getLogger(p.__name__)
    logger.addHandler(handler)
    logger.setLevel(logging.WARNING)
    try:
        st, c, rec, hs = await run_fake(b"\x05\x08\x03\x02", lambda cl: cl.async_get_state())
    finally:
        logger.removeHandler(handler)
    check("radio<3 version still 5.8.3", c.version, "5.8.3")
    check("radio<3 radio byte", c.radio_version, 2)
    check("radio<3 untested", c.hub_info["untested"], True)
    check("radio<3 6-slot", c.hub_info["playlist_slots"], 6)
    check("radio<3 logs a warning", "untested" in log.getvalue(), True)
    st2, c, rec, hs = await run_fake(
        b"\x05\x08\x03\x02",
        lambda cl: cl.async_command([p.body_playlist([1, 0, 2, 3, 5, 4], "5.8.3", 2)]),
        expect_aa06=False,
    )
    check("radio<3 write uses aa 05", any(f[:4] == bytes([0xAA, 0, 0, 0x05]) for f in rec), True)

    # Tower 3.6.6 radio 0
    log = io.StringIO()
    handler = logging.StreamHandler(log)
    logger.addHandler(handler)
    try:
        st, c, rec, hs = await run_fake(b"\x03\x06\x06\x00", lambda cl: cl.async_get_state())
    finally:
        logger.removeHandler(handler)
    check("Tower version", c.version, "3.6.6")
    check("Tower label", c.hub_info["generation"], "Tower (3.x, unsupported/untested)")
    check("Tower untested", c.hub_info["untested"], True)
    check("Tower warning logged", "untested" in log.getvalue(), True)


asyncio.run(fake_tests())
print()
if fails:
    print(f"{fails} FAILURES")
    sys.exit(1)
print("all hub-version tests ok")
