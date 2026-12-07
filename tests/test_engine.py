"""Offline tests for the 0.4.0 engine (queue, snapshot/restore, flash, shows, watchdog) with a fake hub.

Never touches a real hub. Run from the repository root:
    python3 tests/test_engine.py
"""
import asyncio, datetime as dt, importlib.util, json, struct, sys, tempfile, time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components/ool"
spec = importlib.util.spec_from_file_location("p", PKG / "protocol.py")
p = importlib.util.module_from_spec(spec); sys.modules["p"] = p; spec.loader.exec_module(p)
p.SESSION_GAP = p.FAILURE_GAP = 0.0
spec = importlib.util.spec_from_file_location("ool_engine", PKG / "engine.py")
e = importlib.util.module_from_spec(spec); sys.modules["ool_engine"] = e; spec.loader.exec_module(e)
PORT = 18091


class Hub:
    """Stateful fake hub: theme/colour/power/music state that the status frame reports back."""

    def __init__(self):
        self.key = "testkey12"
        self.on, self.theme, self.effect = 1, 6, 1
        self.rgb, self.bright = (0, 0, 0), 100
        self.play_status, self.play_index, self.volume, self.mode = 0, 0, 19, 0
        self.log = []            # (t, body) for every non-handshake frame
        self.conns = 0
        self.refuse = False

    def status(self):
        b = bytearray(41); b[0] = 0xA6; b[1] = 1
        b[3], b[4], b[5], b[6] = self.mode, self.play_status, self.play_index, self.volume
        b[7:13] = bytes([0, 1, 2, 3, 4, 5]); b[13], b[14] = self.theme, self.effect
        b[15:18] = bytes(self.rgb); b[32] = self.bright; b[33] = self.on; b[35:41] = bytes([255] * 6)
        return p.frame(bytes(b))

    async def handle(self, r, w):
        if self.refuse:
            w.close(); return
        self.conns += 1
        buf = b""
        try:
            while True:
                d = await r.read(4096)
                if not d: break
                buf += d
                while len(buf) >= 2:
                    n = struct.unpack_from("<H", buf)[0]
                    if len(buf) < 2 + n: break
                    f, buf = buf[2:2 + n], buf[2 + n:]
                    self.on_frame(f, w)
                await w.drain()
        except (ConnectionError, asyncio.IncompleteReadError):
            pass

    def on_frame(self, f, w):
        W = lambda body: w.write(p.frame(body))
        if f[:4] == bytes([0xAA, 0, 0, 0xE1]): W(b"\xaa\x01"); return
        if f[:2] == b"\xa0\x00": W(f); return
        if f[:2] == b"\xa0\x01": W(b"\xa0\x01\x01"); return
        if f[:2] == b"\xa6\x02": W(b"\xa6\x02\x05\x08\x03\x04"); return
        if f[:2] == b"\xa6\x01": w.write(self.status()); return
        if f[:2] == b"\xa6\x0a": W(b"\xa6\x0a\xff"); return     # RSSI query (sent with each status read)
        if f[:1] == b"\xaf": return
        self.log.append((time.monotonic(), f))
        if f[:4] == b"\xaa\x00\x00\x02": self.theme, self.effect, self.on = f[4], f[5], 1
        elif f[:4] == b"\xaa\x00\x00\x03": self.rgb, self.bright, self.on = tuple(f[4:7]), f[10], 1
        elif f[:3] == b"\xa6\x09\x01": self.on = 1
        elif f[:3] == b"\xa6\x09\x00": self.on, self.play_status = 0, 0
        elif f[:5] == b"\xaa\x00\x00\x01\x01": self.play_status, self.play_index = 1, f[5]
        elif f[:5] == b"\xaa\x00\x00\x01\x02": self.play_status = 2
        elif f[:5] == b"\xaa\x00\x00\x01\x03": self.play_status = 3
        elif f[:5] == b"\xaa\x00\x00\x01\x04": self.volume = f[5]

    def look(self):
        # rgb/brightness are only part of the look in colour mode; a theme frame leaves them stale
        # and the hub has no stop frame, so "paused" counts as "not playing" (idle)
        playing = self.play_status in (1, 3)
        return dict(on=self.on, theme=self.theme, effect=self.effect,
                    playing=playing, idx=self.play_index if playing else None, vol=self.volume)


def ok(msg): print("ok -", msg)


async def main():
    hub = Hub()
    srv = await asyncio.start_server(hub.handle, "127.0.0.1", PORT)
    client = p.OOLClient("127.0.0.1", hub.key, PORT)
    states, events = [], []
    q = e.HubQueue(client, on_state=states.append, emit=lambda k, d: events.append((k, d)))

    # ---- queue: commands serialise, mode tracked, state published
    await asyncio.gather(q.command([p.body_theme(12, 2)]), q.command([p.body_color((0, 0, 255), 50)]), q.poll())
    assert q.mode in (e.MODE_THEME, e.MODE_COLOR) and q.mode_known and len(states) == 2
    assert q.stats["commands"] == 2 and not q.busy
    st = await q.poll(); assert st.theme == hub.theme
    ok("queue serialises concurrent commands/polls and tracks colour-vs-theme mode")

    # ---- snapshot / restore unit checks
    await q.command([p.body_theme(6, 1)])
    base = await q.poll()
    snap = e.take_snapshot(base, e.MODE_THEME)
    assert e.restore_bodies(snap, base, e.MODE_THEME) == []
    hub.theme, hub.play_status, hub.volume = 12, 1, 5
    cur = await q.poll()
    rb = e.restore_bodies(snap, cur, e.MODE_THEME)
    assert rb == [p.body_music_volume(19), p.body_music_pause(), p.body_theme(6, 1)], [b.hex() for b in rb]
    off = e.Snapshot(False, e.MODE_COLOR, 0, 0, (10, 20, 30), 40, 0, 0, 19)
    rb = e.restore_bodies(off, cur, e.MODE_THEME, music=False)
    assert rb == [p.body_color_raw((10, 20, 30), 40), p.body_power(False)]
    await q.command([p.body_music_volume(19), p.body_music_pause(), p.body_theme(6, 1)])
    ok("restore frames: volume, then music, then look, then power off last; nothing when already equal")

    # ---- flash: restores look, rate limit, coalescing, spacing
    clock = [1000.0]
    fm = e.FlashManager(q, clock=lambda: clock[0])
    before = hub.look()
    hub.log.clear()
    r = await fm.request(e.FlashSpec(rgb=(255, 0, 0), count=2, on_seconds=0.3, off_seconds=0.3).validate())
    assert r["result"] == "flashed", r
    assert hub.look() == before, (hub.look(), before)
    times = [t for t, _ in hub.log]
    assert all(b - a >= 0.24 for a, b in zip(times, times[1:])), times
    frames = [f for _, f in hub.log]
    assert frames[0] == p.body_color((255, 0, 0), 100) and frames[1] == p.body_color((0, 0, 0), 1)
    assert frames[-1] == p.body_theme(6, 1)
    ok(f"flash ok: {len(frames)} frames, >=0.25 s apart, previous theme restored")
    r2 = await fm.request(e.FlashSpec(rgb=(255, 0, 0), count=1).validate())
    assert r2["result"] == "coalesced", r2
    clock[0] += 6
    r3 = await fm.request(e.FlashSpec(rgb=(255, 0, 0), count=1, on_seconds=0.25, key="a").validate())
    assert r3["result"] == "flashed"
    results = []
    for i in range(8):
        clock[0] += 6
        results.append((await fm.request(e.FlashSpec(theme=12, count=1, on_seconds=0.25, key=f"k{i}").validate()))["result"])
    assert "rate_limited" in results and results.count("flashed") <= e.FLASH_MAX_PER_MINUTE, results
    ok(f"coalescing and rate limit ok: {results}")
    # flash while lights are off -> back off afterwards
    clock[0] += 120
    await q.command([p.body_power(False)])
    r = await fm.request(e.FlashSpec(rgb=(0, 255, 0), count=1, on_seconds=0.25, key="off").validate())
    assert r["result"] == "flashed" and hub.on == 0 and (hub.theme, hub.effect) == (6, 1), hub.look()
    ok("flash from lights-off restores the look and switches power back off")
    try:
        e.FlashSpec(count=0).validate(); sys.exit("bad spec accepted")
    except e.ShowError:
        pass

    # ---- shows: parsing
    demo = e.load_show_files([(PKG / "shows", "built-in")])
    assert not demo[1], demo[1]
    assert {"Demo", "New Year's countdown"} <= set(demo[0]), demo[0].keys()
    d = demo[0]["Demo"]
    assert d.estimated_seconds() < 60 and d.songs() == [0]
    for bad in ({"name": "x", "steps": []}, {"name": "x", "steps": [{"theme": 1, "color": "red"}]},
                {"name": "x", "steps": [{"color": "nope"}]}, {"name": "x", "steps": [{"wait": 1, "effect": 1}]},
                {"name": "x", "steps": [{"play_song": 13}]}, {"name": "x", "steps": [{"at_time": "25:00", "power": True}]},
                {"name": "x", "steps": [{"power": "yes"}]}, {"name": "x", "bogus": 1, "steps": [{"wait": 1}]}):
        try:
            e.parse_show(bad); sys.exit(f"accepted {bad}")
        except e.ShowError:
            pass
    assert e.theme_effect("Colour Frenzy") == (4, 4) and e.theme_effect("Halloween", "Lightshow") == (31, 3)
    ok("show files load (Demo < 60 s, countdown); bad shows rejected with clear errors")

    # ---- shows: timing, frame cap, restore
    await q.command([p.body_volume_reset()] if hasattr(p, "body_volume_reset") else [p.body_music_volume(19)])
    await q.command([p.body_theme(6, 1)])
    before = hub.look()
    burst = e.parse_show({"name": "burst", "steps": [{"color": c} for c in ["red", "green", "blue"] * 4]
                          + [{"at": 3.5, "theme": "Red"}, {"volume": 5}, {"play_song": 2}, {"wait": 0.5}, {"pause": True}]})
    hub.log.clear()
    run = q.start_show(burst, playable=lambda sid: (True, None))
    await run.task
    assert run.result["result"] == "finished", run.result
    times = [t for t, _ in hub.log]
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert min(gaps) >= 0.24, min(gaps)
    t0 = times[0]
    in_any_second = max(sum(1 for t in times if s <= t < s + 1) for s in times)
    assert in_any_second <= 4, in_any_second
    red_t = [t for t, f in hub.log if f == p.body_theme(12, 0)][0]
    assert 3.3 <= red_t - t0 <= 4.0, red_t - t0
    assert hub.look() == before, (hub.look(), before)
    assert q.show is None and any(k == "show_ended" for k, _ in events)
    ok(f"show timing ok: {len(times)} frames, max {in_any_second}/s, 'at: 3.5' landed at {red_t - t0:.2f} s; state restored (volume 19, idle)")

    # stop mid-show restores
    long = e.parse_show({"name": "long", "steps": [{"theme": "Blue"}, {"wait": 30}]})
    run = q.start_show(long)
    await asyncio.sleep(0.8)
    assert hub.theme == 20 and q.busy
    t = time.monotonic(); res = await q.stop_show(restore=True)
    assert time.monotonic() - t < 2 and res["result"] == "stopped" and hub.look() == before, (res, hub.look())
    ok("stop_show ends a 30 s wait at once and restores the earlier state")

    # manual command during a show stops it without restore
    run = q.start_show(long)
    await asyncio.sleep(0.6)
    await q.command([p.body_theme(17, 0)])
    assert q.show is None and run.result["result"] == "manual_command" and hub.theme == 17
    ok("a manual command during a show stops the show and wins (no restore)")
    await q.command([p.body_theme(6, 1)])

    # gating
    gated = e.parse_show({"name": "g", "steps": [{"theme": "Red"}, {"play_song": 9}]})
    play = lambda sid: (sid < 6, None if sid < 6 else "this setup only plays songs 1-6")
    assert e.check_playable(gated, play)[0] is False
    hub.log.clear()
    run = q.start_show(gated, playable=play); await run.task
    assert run.result["result"] == "failed" and not hub.log, (run.result, hub.log)
    # song becomes unplayable at runtime -> fails, restores
    flag = {"ok": True}
    g2 = e.parse_show({"name": "g2", "steps": [{"theme": "Red"}, {"wait": 0.3}, {"play_song": 1}]})
    def play2(sid):
        r = (flag["ok"], None if flag["ok"] else "blocked"); flag["ok"] = False; return r
    run = q.start_show(g2, playable=play2); await run.task
    assert run.result["result"] == "failed" and run.result.get("restored") and hub.look() == before, (run.result, hub.look())
    assert not any(f[:5] == b"\xaa\x00\x00\x01\x01" for _, f in hub.log)
    ok("song gating: unplayable song refuses the show before any frame; runtime refusal fails and restores")

    # at_time + max_duration
    now = dt.datetime(2026, 12, 31, 23, 55, 0)
    assert e.resolve_at_time((0, 0, 0), now, now - dt.timedelta(minutes=5)) == dt.datetime(2027, 1, 1)
    assert e.resolve_at_time((23, 54, 0), now, now - dt.timedelta(minutes=5)) == dt.datetime(2026, 12, 31, 23, 54)
    fake_now = [dt.datetime(2026, 12, 31, 23, 59, 58, 500000)]
    t_ref = time.monotonic()
    nl = lambda: fake_now[0] + dt.timedelta(seconds=time.monotonic() - t_ref)
    cd = e.parse_show({"name": "cd", "max_duration": 30, "steps": [
        {"at_time": "23:59:59", "color": "white"}, {"at_time": "00:00:00", "theme": "Colour Frenzy"}]})
    hub.log.clear(); t_ref = time.monotonic()
    run = q.start_show(cd, now_local=nl, restore=False); await run.task
    lt = [t - t_ref for t, f in hub.log if f[:3] == b"\xaa\x00\x00"]
    assert run.result["result"] == "finished" and 0.4 < lt[0] < 0.8 and 1.4 < lt[1] < 1.8, (run.result, lt)
    nye = demo[0]["New Year's countdown"]
    run = q.start_show(nye, now_local=lambda: dt.datetime(2026, 12, 6, 12, 0)); await run.task
    assert run.result["result"] == "failed" and "max_duration" in run.result["error"], run.result
    ok("at_time crosses midnight correctly; countdown started at the wrong time fails fast (max_duration)")
    await q.command([p.body_theme(6, 1)])

    # flash during a show is skipped
    run = q.start_show(long); await asyncio.sleep(0.5)
    clock[0] += 300
    r = await fm.request(e.FlashSpec(rgb=(255, 0, 0), count=1).validate())
    assert r["result"] == "skipped_show_running", r
    await q.stop_show()
    ok("flash during a show is skipped, not interleaved")

    # exclusive (danger-zone ops) stops the show WITH restore
    run = q.start_show(long); await asyncio.sleep(0.5)
    await q.exclusive(client.async_read_devices if False else (lambda: client.async_get_state()))
    assert q.show is None and run.result.get("restored") and hub.look() == before
    ok("exclusive operations stop a show with restore first")

    # ---- set map
    assert e.parse_set_map("Front: switch.front\n# x\nRoof = switch.roof_plug\n") == {"Front": "switch.front", "Roof": "switch.roof_plug"}
    for bad in ("nosep", "A: not an entity", "A: switch.a\nA: switch.b"):
        try: e.parse_set_map(bad); sys.exit(f"accepted {bad!r}")
        except e.ShowError: pass
    assert e.parse_set_map("") == {} and e.parse_set_map(None) == {}
    ok("set map parsing (':' or '=', comments, errors, empty = no plugs)")

    # ---- watchdog with a fake switch
    calls, wev = [], []
    async def sw(on): calls.append((on, round(wclock[0])))
    wclock = [0.0]
    async def fsleep(s): wclock[0] += s
    wd = e.Watchdog(switch=sw, enabled=True, threshold=3, cooldown=1800, off_seconds=10, emit=lambda k, d: wev.append(k),
                    clock=lambda: wclock[0], sleep=fsleep)
    assert await wd.record_failure("session") is None and wd.consecutive == 0      # app holding the hub: not counted
    assert await wd.record_failure("connect") is None
    wd.record_success()
    for _ in range(2): assert await wd.record_failure("connect") is None
    assert await wd.record_failure("connect") == "power_cycled"
    assert calls == [(False, 0), (True, 10)] and wd.cycles == 1, calls
    for _ in range(3): r = await wd.record_failure("connect")
    assert r == "cooldown" and wd.cycles == 1
    wclock[0] += 1900          # still failing once the cooldown is over -> cycles on the next failed poll
    r = await wd.record_failure("connect")
    assert r == "power_cycled" and wd.cycles == 2
    off = e.Watchdog(switch=sw, enabled=False, emit=lambda k, d: wev.append(k))
    for _ in range(5): r = await off.record_failure("connect")
    assert r == "disabled" and len(calls) == 4
    none = e.Watchdog(switch=None, enabled=True, emit=lambda k, d: wev.append(k))
    for _ in range(3): r = await none.record_failure("connect")
    assert r == "no_power_switch"
    assert "watchdog_power_cycle" in wev and "watchdog_skipped" in wev
    assert wd.as_dict()["power_cycles"] == 2
    async def broken(on): raise RuntimeError("plug offline")
    bw = e.Watchdog(switch=broken, enabled=True, emit=lambda k, d: wev.append(k))
    for _ in range(3): r = await bw.record_failure("connect")
    assert r == "switch_failed"
    ok("watchdog: only connect failures count, cycles after 3, off 10 s then on, cooldown, disabled/no-switch skip")

    # ---- connect-stage error reporting
    hub.refuse = True
    try:
        await p.OOLClient("127.0.0.1", hub.key, PORT + 7).async_get_state(1)
        sys.exit("expected failure")
    except p.OOLConnectionError as err:
        assert err.stage == "connect", err.stage
    hub.refuse = False
    ok("refused connection reports stage='connect' (feeds the watchdog)")

    # ---- brightness while a theme runs keeps the theme
    st = SimpleNamespace(on=True, theme=0, effect=4, rgb=(255, 170, 0), brightness=60)
    b = e.plan_light_on(st, e.MODE_THEME, brightness=100)
    assert b == [p.body_power(True), p.body_color((255, 170, 0), 100), p.body_theme(0, 4)], b
    b = e.plan_light_on(st, e.MODE_THEME, rgb=(255, 170, 0), brightness=100)   # HomeKit often sends both
    assert b == [p.body_power(True), p.body_color((255, 170, 0), 100), p.body_theme(0, 4)], b
    b = e.plan_light_on(st, e.MODE_THEME, rgb=(0, 0, 255), brightness=80)      # a new colour leaves the theme
    assert b == [p.body_power(True), p.body_color((0, 0, 255), 80)], b
    b = e.plan_light_on(st, e.MODE_COLOR, brightness=100)
    assert b == [p.body_power(True), p.body_color((255, 170, 0), 100)], b
    b = e.plan_light_on(st, e.MODE_THEME, effect="Christmas LightShow")
    assert b == [p.body_power(True), p.body_theme(0, 4)], b
    b = e.plan_light_on(st, e.MODE_COLOR, brightness=100, effect="Christmas LightShow")
    assert b == [p.body_power(True), p.body_color((255, 170, 0), 100), p.body_theme(0, 4)], b
    ok("plan_light_on: brightness under a theme re-sends the theme; a new colour does not")

    srv.close()
    print("\nall engine tests passed")


asyncio.run(main())
