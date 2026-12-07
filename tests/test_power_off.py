"""Offline tests for repeated power-off (0.7.2). Never touches a real hub.

Run from the repository root:  python3 tests/test_power_off.py
"""
import asyncio, importlib.util, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components/ool"
spec = importlib.util.spec_from_file_location("p", PKG / "protocol.py")
p = importlib.util.module_from_spec(spec); sys.modules["p"] = p; spec.loader.exec_module(p)
p.SESSION_GAP = p.FAILURE_GAP = 0.0
sys.path.insert(0, str(Path(__file__).resolve().parent))
spec = importlib.util.spec_from_file_location("ool_engine", PKG / "engine.py")
e = importlib.util.module_from_spec(spec); sys.modules["ool_engine"] = e; spec.loader.exec_module(e)
import fake_hub  # noqa: E402  (needs sys.modules["p"])

PORT = 18107
OFF = p.body_power(False)
ON = p.body_power(True)


def ok(msg):
    print("ok -", msg)


class OffHub(fake_hub.Hub):
    """Fake hub that also timestamps every received frame, including keepalives."""

    def __init__(self):
        super().__init__()
        self.all = []  # (t, body) including handshake, keepalives and status queries

    def on_frame(self, f, w):
        self.all.append((time.monotonic(), f))
        super().on_frame(f, w)


def offs(log):
    return [(t, f) for t, f in log if f[:3] == bytes([0xA6, 0x09, 0x00])]


def ons(log):
    return [(t, f) for t, f in log if f[:3] == bytes([0xA6, 0x09, 0x01])]


def kas(log):
    return [(t, f) for t, f in log if f[:1] == bytes([0xAF])]


def check_units():
    assert e.is_power_off(OFF) and not e.is_power_off(ON)
    assert not e.is_power_off(p.body_theme(0, 4)) and not e.is_power_off(p.body_keepalive())
    assert not e.is_power_off(b"") and not e.is_power_off(bytes([0xA6, 0x09]))
    assert e.clamp_power_off_repeats(3) == 3
    assert e.clamp_power_off_repeats(1) == 1 and e.clamp_power_off_repeats(5) == 5
    assert e.clamp_power_off_repeats(0) == 1 and e.clamp_power_off_repeats(99) == 5
    assert e.clamp_power_off_repeats("2") == 2
    assert e.clamp_power_off_repeats(None) == e.POWER_OFF_REPEATS_DEFAULT
    assert e.clamp_power_off_repeats("nope") == e.POWER_OFF_REPEATS_DEFAULT
    assert e.POWER_OFF_REPEATS_DEFAULT == 3 and e.POWER_OFF_GAP == 1.0
    # turning the lights on is still a single frame in the planner
    st = type("S", (), {"on": False, "theme": 0, "effect": 4, "rgb": (255, 0, 0), "brightness": 100})()
    bodies = e.plan_light_on(st, e.MODE_THEME, effect="Christmas LightShow")
    assert bodies[0] == ON and sum(1 for b in bodies if b == ON) == 1
    assert not any(e.is_power_off(b) for b in bodies)
    ok("is_power_off / clamp / plan_light_on (on is still a single frame)")


async def main():
    check_units()
    hub = OffHub()
    srv = await asyncio.start_server(hub.handle, "127.0.0.1", PORT)
    client = p.OOLClient("127.0.0.1", hub.key, PORT)
    states = []
    q = e.HubQueue(client, on_state=states.append)
    assert q.power_off_repeats == 3

    # ---- default off: 3 frames, ~1 s apart, keepalives in the gaps, one session
    hub.all.clear(); hub.log.clear(); hub.conns = 0
    t0 = time.monotonic()
    st = await q.command([OFF])
    elapsed = time.monotonic() - t0
    off_list = offs(hub.all)
    assert len(off_list) == 3, [f.hex(" ") for _, f in hub.all]
    assert all(f == OFF for _, f in off_list)
    gaps = [b - a for (a, _), (b, _) in zip(off_list, off_list[1:])]
    assert all(0.85 <= g <= 1.35 for g in gaps), gaps
    assert 1.8 <= elapsed <= 3.5, elapsed
    assert hub.conns == 1 and hub.on == 0 and st.on is False
    # keepalives between the offs, and no quiet stretch longer than 0.7 s plus a little slop
    first, last = off_list[0][0], off_list[-1][0]
    window = [(t, f) for t, f in hub.all if first - 0.01 <= t <= last + 0.01]
    assert len(kas(window)) >= 2, [(t - first, f[:3].hex()) for t, f in window]
    times = [t for t, _ in window]
    quiet = [b - a for a, b in zip(times, times[1:])]
    assert quiet and max(quiet) <= 0.85, quiet
    ok(f"command off default: 3 frames, gaps {['%.2f' % g for g in gaps]} s, "
       f"{len(kas(window))} keepalives, max quiet {max(quiet):.2f} s, one session")

    # ---- repeats=1: a single off, no 1 s wait
    q.power_off_repeats = 1
    hub.all.clear(); hub.log.clear(); hub.conns = 0
    t0 = time.monotonic()
    await q.command([OFF])
    assert len(offs(hub.all)) == 1 and time.monotonic() - t0 < 1.0
    assert hub.conns == 1 and hub.on == 0
    ok("repeats=1 sends a single off and returns quickly")

    # ---- send-time clamp to 5, and consecutive listed offs collapse to one sequence
    q.power_off_repeats = 99
    hub.all.clear(); hub.conns = 0
    t0 = time.monotonic()
    await q.command([OFF, OFF])
    assert len(offs(hub.all)) == 5 and hub.conns == 1
    assert time.monotonic() - t0 >= 3.5
    ok("repeats clamp to 5; consecutive off frames in one command collapse to one sequence")

    # ---- on is still a short command, one frame, not a held repeat
    q.power_off_repeats = 3
    hub.all.clear(); hub.log.clear(); hub.conns = 0
    t0 = time.monotonic()
    st = await q.command([ON])
    assert len(ons(hub.all)) == 1 and len(offs(hub.all)) == 0
    assert hub.on == 1 and st.on is True
    assert time.monotonic() - t0 < 1.0
    ok("power on is still a single short command")

    # ---- restore of an off snapshot expands the trailing off
    snap = e.Snapshot(False, e.MODE_THEME, 6, 1, (0, 0, 0), 100, 0, 0, 19)
    await q.command([p.body_theme(12, 2)])
    assert hub.on == 1 and hub.theme == 12
    cur = await q.poll()
    bodies = e.restore_bodies(snap, cur, e.MODE_THEME, music=False)
    assert e.is_power_off(bodies[-1]) and sum(e.is_power_off(b) for b in bodies) == 1
    hub.all.clear(); hub.log.clear(); hub.conns = 0
    await q.command(bodies)
    assert len(offs(hub.all)) == 3 and hub.on == 0 and hub.theme == 6
    assert hub.conns == 1
    ok("restore-to-off sends the look, then three off frames in one session")

    # ---- flash mid-cycle off_mode=power stays a single off (timing)
    await q.command([ON, p.body_theme(6, 1)])
    hub.all.clear(); hub.log.clear()
    fm = e.FlashManager(q)
    r = await fm.request(e.FlashSpec(rgb=(255, 0, 0), count=2, on_seconds=0.25, off_seconds=0.25,
                                     off_mode="power", restore=True, key="mid").validate())
    assert r["result"] == "flashed", r
    mid = offs(hub.log)  # log is state frames only; restore-to-on has no off
    # one mid-flash off (not 3); restore was to lights-on
    assert len(mid) == 1, [f.hex(" ") for _, f in hub.log]
    assert hub.on == 1
    ok("flash off_mode=power mid-cycle off stays a single frame")

    # ---- show step power: false is a single off when restore is off
    await q.command([ON, p.body_theme(6, 1)])
    hub.all.clear(); hub.log.clear()
    show = e.parse_show({"name": "offstep", "restore": False,
                         "steps": [{"power": False}, {"wait": 0.2}]})
    run = q.start_show(show)
    await run.task
    assert run.result["result"] == "finished", run.result
    assert len(offs(hub.log)) == 1 and hub.on == 0
    ok("show step power: false stays a single off when the show does not restore")

    srv.close()
    await srv.wait_closed()
    print("\nall power-off tests passed")


asyncio.run(main())
