"""Offline tests for 0.5.0 extras: holiday themes, mixed-light plans, music sync, countdowns,
quiet hours and the DDP / E1.31 bridge, against a fake hub. Never touches a real hub.

Run from the repository root:
    python3 tests/test_extras.py
"""
import asyncio, datetime as dt, importlib.util, socket, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "custom_components/ool"
def load(name, file):
    spec = importlib.util.spec_from_file_location(name, PKG / file)
    m = importlib.util.module_from_spec(spec); sys.modules[name] = m; spec.loader.exec_module(m); return m
p = load("p", "protocol.py"); p.SESSION_GAP = p.FAILURE_GAP = 0.0
e = load("ool_engine", "engine.py")
x = load("ool_extras", "extras.py")
sys.path.insert(0, str(Path(__file__).parent))
from fake_hub import Hub
PORT, UDP = 18092, 14048
def ok(msg): print("ok -", msg)


def static_tests():
    # theme library
    assert x.theme_key("Fourth of July") == "july_4th" and x.theme_key("St. Patrick's Day") == "st_patricks"
    assert x.theme_key("xmas") == "christmas" and set(x.THEMES) == {
        "christmas", "new_year", "valentines", "st_patricks", "easter", "july_4th", "halloween", "thanksgiving", "game_day"}
    try: x.theme_key("arbor day"); sys.exit("bad theme accepted")
    except e.ShowError: pass
    assert x.ool_body(x.THEMES["halloween"]) == p.body_theme(31, 1)
    assert x.ool_body(x.THEMES["christmas"]) == p.body_theme(0, 4)
    gd = x.theme_def("game_day", x.parse_team_colors("red, #ffffff"))
    assert gd.colors == ((255, 0, 0), (255, 255, 255)) and x.ool_body(gd) == p.body_color((255, 0, 0), 100)
    assert x.parse_team_colors("") == x.DEFAULT_TEAM_COLORS
    for bad in ("red, green, blue, white, black", "notacolour"):
        try: x.parse_team_colors(bad); sys.exit(f"accepted {bad}")
        except e.ShowError: pass
    ok("theme library: 9 themes, aliases, OOL frames, team colours")

    # holidays by date
    D = dt.date
    assert x.easter(2026) == D(2026, 4, 5) and x.easter(2027) == D(2027, 3, 28) and x.easter(2024) == D(2024, 3, 31)
    assert x.thanksgiving(2026) == D(2026, 11, 26) and x.thanksgiving(2027) == D(2027, 11, 25)
    cases = {D(2026, 12, 6): "christmas", D(2026, 11, 20): "thanksgiving", D(2026, 11, 27): "christmas",
             D(2026, 12, 30): "christmas", D(2026, 12, 31): "new_year", D(2027, 1, 1): "new_year",
             D(2027, 2, 10): "valentines", D(2027, 3, 17): "st_patricks", D(2027, 3, 25): "easter",
             D(2027, 7, 4): "july_4th", D(2027, 10, 15): "halloween", D(2027, 8, 1): None, D(2027, 1, 2): None}
    for d, want in cases.items():
        assert x.holiday_for(d) == want, (d, x.holiday_for(d), want)
    ok(f"holiday calendar: {len(cases)} dates incl. Easter and Thanksgiving rules")

    # mixed-light plan
    plan = x.plan_apply(x.THEMES["july_4th"], ["light.h1", "light.h2", "light.h3", "light.h4"], ["light.w1", "light.w2"],
                        {"light.w1": ["Solid", "Fireworks"], "light.w2": ["Solid"]})
    cols = [c[2]["rgb_color"] for c in plan[:4]]
    assert cols == [[255, 0, 0], [255, 255, 255], [0, 0, 255], [255, 0, 0]]
    assert plan[4][2].get("effect") == "Fireworks" and "effect" not in plan[5][2]
    assert x.plan_apply(x.THEMES["christmas"], [], []) == []
    ok("apply plan: round-robin colours, WLED effect only when the light has it, empty with no lights")

    # tempo
    assert x.pulse_interval(120, 1.0) == 1.0 and x.pulse_interval(150, 1.0) == 1.2
    assert abs(x.pulse_interval(72, 0.5) - 0.8333) < 1e-3 and abs(x.pulse_interval(72, 1.0) - 1.6667) < 1e-3
    assert len(x.SONG_BPM_ESTIMATED) == 12
    ok("tempo: pulse every whole number of beats, >= 1 s for Hue, >= 0.5 s for WLED")

    # quiet hours
    t = dt.time
    assert x.in_window(t(23, 0), t(22, 0), t(7, 0)) and x.in_window(t(6, 59), t(22, 0), t(7, 0))
    assert not x.in_window(t(7, 0), t(22, 0), t(7, 0)) and not x.in_window(t(12, 0), t(22, 0), t(7, 0))
    assert x.in_window(t(13, 0), t(12, 0), t(14, 0)) and not x.in_window(t(13, 0), None, t(14, 0))
    assert x.is_music_start(p.body_music_play(0)) and x.is_music_start(p.body_music_resume())
    assert not x.is_music_start(p.body_music_pause()) and not x.is_music_start(p.body_music_volume(5))
    assert x.parse_hhmm("22:00:00") == t(22, 0) and x.parse_hhmm("") is None
    ok("quiet hours: windows across midnight; play/resume blocked, pause/volume allowed")

    # bridge packets and mapping
    pk = x.e131_packet(3, bytes([10, 20, 30, 200]))
    assert x.parse_e131(pk) == (3, bytes([10, 20, 30, 200]), False)
    assert x.parse_e131(x.e131_packet(3, b"\x01", terminated=True))[2] is True
    assert x.parse_e131(pk[:100]) is None and x.parse_e131(b"x" * 200) is None
    assert x.parse_ddp(x.ddp_packet(6, b"\x01\x02\x03")) == (6, b"\x01\x02\x03")
    assert x.parse_ddp(bytes([0x40 | 0x10, 1, 1, 1]) + (0).to_bytes(4, "big") + (2).to_bytes(2, "big") + b"TTTT" + b"\x05\x06") == (0, b"\x05\x06")
    assert x.parse_ddp(bytes([0x42, 0, 0, 1, 0, 0, 0, 0, 0, 0])) is None      # query
    assert x.parse_ddp(bytes([0x41, 0, 0, 250, 0, 0, 0, 0, 0, 0])) is None    # status id
    cfg = x.BridgeConfig(start_channel=2, power_channel=10, theme_channel=11)
    ch = bytearray(12); ch[1:4] = bytes([255, 128, 0]); ch[9] = 255
    assert x.map_channels(bytes(ch), cfg) == [p.body_color((255, 128, 0), 100)]
    ch[1:4] = bytes([128, 64, 0])
    assert x.map_channels(bytes(ch), cfg) == [p.body_color((255, 128, 0), 50)]
    ch[1:4] = bytes([0, 0, 0])
    assert x.map_channels(bytes(ch), cfg) == [p.body_color((0, 0, 0), 1)]
    ch[10] = 32
    assert x.map_channels(bytes(ch), cfg) == [p.body_theme(31, 0)]
    ch[9] = 10
    assert x.map_channels(bytes(ch), cfg) == [p.body_power(False)]
    ok("bridge: E1.31 and DDP parse (timecode, query/status ignored); RGB->colour+brightness, theme and on/off channels")


async def live_tests():
    hub = Hub()
    srv = await asyncio.start_server(hub.handle, "127.0.0.1", PORT)
    client = p.OOLClient("127.0.0.1", hub.key, PORT)
    states = []
    q = e.HubQueue(client, on_state=states.append)
    await q.command([p.body_color((255, 170, 0), 60), p.body_theme(6, 1)])
    before = hub.look()
    stored = (hub.rgb, hub.bright)

    # holiday_theme show step
    q.holiday_look = lambda: (31, 1)
    run = q.start_show(e.parse_show({"name": "h", "steps": [{"holiday_theme": True}, {"wait": 0.3}]}), restore=False)
    await run.task
    assert (hub.theme, hub.effect) == (31, 1), run.result
    await q.command([p.body_theme(6, 1)])
    ok("holiday_theme show step uses the injected holiday look")

    # countdown on the fake hub (target 3 s ahead)
    now = dt.datetime.now().astimezone()
    target = (now + dt.timedelta(seconds=3.5)).replace(microsecond=0)
    sd = x.build_countdown(target, now, start=x.look_step("christmas"), final=x.look_step("Colour Frenzy"),
                           song=1, hold=5, name="t")
    show = e.parse_show(sd, source="countdown")
    hub.log.clear(); t0 = time.monotonic()
    run = q.start_show(show, playable=lambda s: (True, None)); await run.task
    assert run.result["result"] == "finished", run.result
    zero = [t for t, f in hub.log if f == p.body_theme(4, 4)][0]
    expect = (target - now).total_seconds()
    assert abs((zero - t0) - expect) < 0.8, (zero - t0, expect)
    assert any(f[:5] == b"\xaa\x00\x00\x01\x01" for _, f in hub.log) and hub.look() == before, hub.look()
    for bad_target in (now - dt.timedelta(seconds=5), now + dt.timedelta(hours=3)):
        try: x.build_countdown(bad_target, now, start={}, final={}); sys.exit("bad countdown accepted")
        except e.ShowError: pass
    ok(f"countdown: final look at {zero - t0:.2f} s (target {expect:.2f} s), song played, state restored; past/too-far refused")

    # music sync
    calls = []
    async def call(domain, service, data): calls.append((time.monotonic(), data["entity_id"], data["brightness"]))
    snaps, restores = [], []
    async def snap(ents): snaps.append(ents)
    async def rest(): restores.append(1)
    ms = x.MusicSync(call, ["light.hue1", "light.hue2"], ["light.wled1"], snapshot=snap, restore=rest)
    await ms.update(True, 0)
    assert not calls and not ms.running            # switch off -> nothing
    await ms.set_enabled(True)
    await ms.update(True, 2)                       # Bell Carol ~150 bpm (estimated)
    await asyncio.sleep(3.1)
    await ms.update(False, 2)
    hue = [t for t, ents, _ in calls if ents == ["light.hue1", "light.hue2"]]
    wled = [t for t, ents, _ in calls if ents == ["light.wled1"]]
    assert len(hue) >= 2 and all(b - a >= 0.99 for a, b in zip(hue, hue[1:])), hue
    assert len(wled) > len(hue) and all(b - a >= 0.49 for a, b in zip(wled, wled[1:]))
    assert snaps == [["light.hue1", "light.hue2", "light.wled1"]] and restores == [1] and not ms.running
    calls.clear()
    none = x.MusicSync(call, [], [], snapshot=snap, restore=rest)
    await none.set_enabled(True); await none.update(True, 0); await asyncio.sleep(0.3)
    assert not calls and not none.running and len(snaps) == 1
    ok(f"music sync: Hue {len(hue)} updates (>= 1 s apart), WLED {len(wled)} (>= 0.5 s), snapshot + restore; no lights = no calls")

    # bridge over real UDP (DDP)
    await q.command([p.body_color((255, 170, 0), 60), p.body_theme(6, 1)])
    before = hub.look()
    stored = (hub.rgb, hub.bright)
    cfg = x.BridgeConfig(protocol="ddp", port=UDP, start_channel=1, idle_timeout=1.0)
    br = x.Bridge(q, cfg)
    tr = await x.start_listener(br, "127.0.0.1")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    hub.log.clear()
    for i in range(40):                            # 40 frames in 1 s (40 fps sender)
        sock.sendto(x.ddp_packet(0, bytes([i * 6, 0, 255 - i * 6])), ("127.0.0.1", UDP))
        await asyncio.sleep(0.025)
    final_rgb = (39 * 6, 0, 255 - 39 * 6)
    await asyncio.sleep(0.6)
    colour_frames = [(t, f) for t, f in hub.log if f[:4] == b"\xaa\x00\x00\x03"]
    times = [t for t, _ in colour_frames]
    assert 2 <= len(colour_frames) <= 7 and all(b - a >= 0.24 for a, b in zip(times, times[1:])), len(colour_frames)
    peak = max(final_rgb)
    assert colour_frames[-1][1] == p.body_color(tuple(round(v * 255 / peak) for v in final_rgb), round(peak * 100 / 255))
    assert br.active and q.busy
    await asyncio.sleep(1.8)                       # sender quiet -> session ends, earlier look restored
    assert not br.active and not q.busy and hub.look() == before, hub.look()
    assert (hub.rgb, hub.bright) == stored, (hub.rgb, hub.bright)      # stored colour put back under the theme
    ok(f"DDP bridge: 40 packets -> {len(colour_frames)} colour frames (<= 4/s, latest value wins); released and restored "
       "after 1 s quiet (theme plus the stored colour/brightness)")

    # a normal command takes the hub back from a streaming sender
    for i in range(10):
        sock.sendto(x.ddp_packet(0, bytes([255, 0, 0])), ("127.0.0.1", UDP)); await asyncio.sleep(0.03)
    t = time.monotonic()
    await q.command([p.body_theme(17, 0)])
    assert time.monotonic() - t < 2.5 and hub.theme == 17
    await asyncio.sleep(1.5)
    await q.command([p.body_theme(6, 1)])
    ok("a normal command interrupts a bridge session within a couple of seconds")

    # E1.31 universe filter
    br.cfg.protocol = "e131"; br.cfg.universe = 5
    ign = br.stats["ignored"]
    br.feed_e131(x.e131_packet(4, bytes([1, 2, 3])))
    assert br.stats["ignored"] == ign + 1 and not br.active
    tr.close(); await br.close(); sock.close()
    ok("E1.31: other universes ignored")
    srv.close()


static_tests()
asyncio.run(live_tests())
print("\nall extras tests passed")
