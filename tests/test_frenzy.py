"""Offline tests for Random Frenzy and the idle-holder hardening (0.7.0), with a fake hub. Never touches a real hub.

Run from the repository root:  python3 tests/test_frenzy.py
"""
import asyncio, importlib.util, struct, sys, time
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

PORT = 18097
c = e.c


def ok(msg): print("ok -", msg)


class CountingHub(fake_hub.Hub):
    """The shared fake hub, plus a count of keepalive frames and a log of every theme frame with its time."""
    def __init__(self):
        super().__init__()
        self.keepalives = 0
        self.themes = []

    def on_frame(self, f, w):
        if f[:1] == b"\xaf":
            self.keepalives += 1
        if f[:4] == b"\xaa\x00\x00\x02":
            self.themes.append((time.monotonic(), f[4], f[5]))
        super().on_frame(f, w)


def check_pool():
    pool = e.frenzy_pool()
    assert len(pool) == len(set(pool)) and len(pool) > 100, len(pool)
    for t, ef in pool:
        assert e.theme_effect(t, ef) == (t, ef), (t, ef)             # every combo survives the app's own validity rules
        assert not 5 <= t <= 10                                      # no plain whites
        if t in c.PRESET_THEMES: assert ef == 4
        if t in c.HOLIDAY_THEMES: assert ef <= 3
    themes = {t for t, _ in pool}
    assert {0, 1, 2, 3, 4} <= themes and {26, 33, 43} <= themes
    assert any(t == 3 and ef == 0 for t, ef in pool) and any(t == 3 and ef == 4 for t, ef in pool)
    ok(f"frenzy pool: {len(pool)} valid built-in combos (presets Lightshow-only, holidays effects 0-3, no plain whites)")


def check_christmas_pool():
    pool = e.christmas_frenzy_pool()
    assert len(pool) == len(set(pool)) and 40 <= len(pool) <= 80, len(pool)
    themes = {t for t, _ in pool}
    assert themes == set(e.CHRISTMAS_FRENZY_THEMES), themes
    # Christmas LightShow is a preset: Lightshow only
    assert (0, 4) in pool and all(ef == 4 for t, ef in pool if t == 0)
    for t, ef in pool:
        assert e.theme_effect(t, ef) == (t, ef), (t, ef)
    # no non-Christmas palettes
    banned = {1, 2, 3, 4, 5, 7, 13, 15, 16, 18, 19, 20, 21, 22, 23, 24, 25,
              26, 27, 28, 29, 30, 31, 32, 35, 37, 38, 39, 40, 41, 42, 43}
    assert not (themes & banned), themes & banned
    assert {6, 11, 12, 14, 17, 33, 34, 36} <= themes
    # every combo reachable, never the same theme twice in a row
    fz = e.Frenzy(0.25, seed=9, pool=pool)
    prev = None
    got = set()
    for _ in range(20000):
        cur = fz.pick()
        assert cur != prev and (prev is None or cur[0] != prev[0]), (prev, cur)
        got.add(cur); prev = cur
    assert got == set(pool), len(set(pool) - got)
    show = e.christmas_frenzy_show(0.25, seed=1)
    assert show.name == e.CHRISTMAS_FRENZY_NAME and show.frenzy is not None
    assert show.frenzy.pool == pool
    assert e.pool_for("christmas") == pool and e.pool_for("random") == e.frenzy_pool()
    ok(f"christmas frenzy pool: {len(pool)} valid red/green/gold/warm-white combos, Christmas LightShow Lightshow-only, no off-palette themes")


def check_picker():
    fz = e.Frenzy(2.0, seed=7)
    prev = None
    for _ in range(20000):
        cur = fz.pick()
        assert cur != prev and (prev is None or cur[0] != prev[0]), (prev, cur)
        prev = cur
    assert fz.hops == 20000 and len(fz.history) == 20
    seen = {x for x in e.frenzy_pool()}
    fz2 = e.Frenzy(2.0, seed=1)
    got = {fz2.pick() for _ in range(20000)}
    assert got == seen, len(seen - got)                              # every combo is reachable
    ok("picker: never the same combo or theme twice in a row (20000 draws), every combo reachable")
    assert e.clamp_frenzy_interval(0.1) == 0.25 and e.clamp_frenzy_interval(99) == 30.0
    assert e.clamp_frenzy_interval("x") == e.FRENZY_DEFAULT_INTERVAL and e.clamp_frenzy_interval(1.234) == 1.23
    box = [3.0]
    fz3 = e.Frenzy(lambda: box[0]); assert fz3.interval() == 3.0
    box[0] = 0.01; assert fz3.interval() == e.FRENZY_MIN_INTERVAL
    ok("hop interval is clamped to 0.25-30 s and read live")


async def check_run():
    hub = CountingHub()
    srv = await asyncio.start_server(hub.handle, "127.0.0.1", PORT)
    sessions = []
    orig_init = p._Session.__init__
    def spy(self, *a, **k):
        orig_init(self, *a, **k); sessions.append(self)
    p._Session.__init__ = spy
    client = p.OOLClient("127.0.0.1", hub.key, PORT)
    events = []
    q = e.HubQueue(client, on_state=lambda st: None, emit=lambda k, d: events.append((k, d)))
    await q.command([p.body_theme(6, 1)])
    before = hub.look()
    box = [1.0]
    show = e.frenzy_show(lambda: box[0], seed=3)
    assert show.estimated_seconds() is None and show.frenzy is not None and show.restore
    hub.themes.clear(); hub.keepalives = 0
    t0 = time.monotonic()
    run = q.start_show(show)
    await asyncio.sleep(3.0)
    assert q.busy and q.show is run and not run.task.done()
    n_slow = len(hub.themes)
    assert 2 <= n_slow <= 4, n_slow                                  # 1 s hops for ~3 s
    box[0] = e.FRENZY_MIN_INTERVAL                                   # faster while it is running
    await asyncio.sleep(2.0)
    n_fast = len(hub.themes) - n_slow
    exp = 2.0 / e.FRENZY_MIN_INTERVAL
    assert exp - 1.5 <= n_fast <= exp + 1.5, (n_fast, exp)
    t = time.monotonic()
    res = await q.stop_show(restore=True)
    assert time.monotonic() - t < 1.5 and res["result"] == "stopped" and res["hops"] == len(hub.themes) - 1, res
    assert q.show is None and not q.busy and hub.look() == before, (hub.look(), before)
    combos = [(a, b) for _, a, b in hub.themes[:-1]]                 # the last theme frame is the restore
    assert all(x != y and x[0] != y[0] for x, y in zip(combos, combos[1:])), combos
    assert all(e.theme_effect(a, b) == (a, b) for a, b in combos)
    gaps = [b[0] - a[0] for a, b in zip(hub.themes, hub.themes[1:])]
    assert min(gaps) >= 0.24, min(gaps)
    slow_gaps = gaps[:n_slow - 1]
    assert all(0.9 <= g <= 1.15 for g in slow_gaps), slow_gaps       # on the beat at 1 s
    ok(f"run: {n_slow} hops at 1 s, then {n_fast} at {e.FRENZY_MIN_INTERVAL} s after a live change; stop took <1.5 s and restored the earlier look")
    assert len(sessions) == 2, len(sessions)                         # the setup command and the one frenzy session
    assert all(s.max_idle < p.MAX_IDLE + 0.15 for s in sessions), [round(s.max_idle, 2) for s in sessions]
    ok(f"no session went quiet for more than {p.MAX_IDLE} s (worst {max(s.max_idle for s in sessions):.2f} s)")
    # keepalive when hops are slower than 0.7 s
    box[0] = 1.5
    hub.keepalives = 0
    run = q.start_show(e.frenzy_show(lambda: box[0], seed=4))
    await asyncio.sleep(3.2)
    ka = hub.keepalives
    await q.stop_show(restore=True)
    assert ka >= 3, ka
    assert max(s.max_idle for s in sessions) < p.MAX_IDLE + 0.15
    ok(f"1.5 s hops stay on one session with keepalives in between ({ka} keepalives in 3.2 s)")
    # Christmas Frenzy uses the same session rules on its smaller pool
    hub.themes.clear(); hub.keepalives = 0
    run = q.start_show(e.christmas_frenzy_show(0.5, seed=8))
    await asyncio.sleep(2.2)
    n = len(hub.themes)
    res = await q.stop_show(restore=True)
    assert res["result"] == "stopped" and res["hops"] == n and n >= 3, (res, n)
    combos = [(a, b) for _, a, b in hub.themes]
    assert all(t in e.CHRISTMAS_FRENZY_THEMES for t, _ in combos)
    assert all(x != y and x[0] != y[0] for x, y in zip(combos, combos[1:])), combos
    ok(f"christmas frenzy run: {n} hops stayed on the Christmas pool, no back-to-back repeats, restored on stop")

    # a manual command takes over from a frenzy without restoring
    run = q.start_show(e.frenzy_show(0.5, seed=5))
    await asyncio.sleep(1.0)
    await q.command([p.body_theme(12, 0)])
    assert q.show is None and hub.theme == 12, (q.show, hub.theme)
    ok("another command (picking another show) stops the frenzy first and takes over")
    # max_duration ends it by itself
    short = e.frenzy_show(0.5, seed=6); short.max_duration = 1.2
    run = q.start_show(short)
    await asyncio.wait_for(run.task, 4)
    assert run.result["result"] == "max_duration", run.result
    ok("a frenzy nobody stops ends itself at max_duration")
    p._Session.__init__ = orig_init
    srv.close()
    return hub


async def check_hardening():
    # silent hub: accepts and never answers
    conns = []
    async def silent(r, w):
        conns.append(time.monotonic())
        try:
            while await r.read(4096): pass
        except ConnectionError: pass
    srv = await asyncio.start_server(silent, "127.0.0.1", PORT + 1)
    cl = p.OOLClient("127.0.0.1", "testkey12", PORT + 1)
    t = time.monotonic()
    try:
        await cl.async_get_state(1); sys.exit("expected failure")
    except p.OOLConnectionError as err:
        assert err.kind == "silent" and err.hub_not_serving, err.kind
    assert time.monotonic() - t < 3.5
    ok("a hub that accepts but never answers is given up on within ~2 s (kind=silent), not held")
    srv.close()
    # refused: nothing listening
    try:
        await p.OOLClient("127.0.0.1", "k", PORT + 9).async_get_state(1); sys.exit("expected failure")
    except p.OOLConnectionError as err:
        assert err.stage == "connect" and err.kind == "refused" and err.hub_not_serving
    # accepted and hung up before any reply
    hub = fake_hub.Hub(); hub.refuse = True
    srv = await asyncio.start_server(hub.handle, "127.0.0.1", PORT + 2)
    try:
        await p.OOLClient("127.0.0.1", hub.key, PORT + 2).async_get_state(1); sys.exit("expected failure")
    except p.OOLConnectionError as err:
        assert err.kind == "refused", err.kind
    srv.close()
    ok("refused connects and connect-then-hang-up both report kind=refused (the proxy case)")
    # back-off: 5 s, 10 s, 15 s, stays 15 s; a clean session resets it; the connect after a failure waits
    p.FAILURE_GAP, p.SESSION_GAP = 5.0, 1.0
    S = p._Session
    S._not_before.clear(); S._fail_streak.clear()
    loop = asyncio.get_running_loop()
    host = "10.9.9.9"
    gaps = []
    for _ in range(5):
        now = loop.time()
        S.note_failure(host, now)
        gaps.append(round(S._not_before[host] - now))
        S._not_before[host] = 0.0
    assert gaps == [5, 10, 15, 15, 15], gaps
    hub = CountingHub()
    srv = await asyncio.start_server(hub.handle, "127.0.0.1", PORT + 3)
    S._not_before.clear(); S._fail_streak.clear(); S._fail_streak["127.0.0.1"] = 2
    cl = p.OOLClient("127.0.0.1", hub.key, PORT + 3)
    await cl.async_get_state(1)
    assert S._fail_streak["127.0.0.1"] == 0
    assert 0.5 <= S._not_before["127.0.0.1"] - loop.time() <= 1.01          # a clean session leaves only the 1 s gap
    # a failed connect really schedules the 5 s wait before the next attempt
    S._not_before.clear(); S._fail_streak.clear()
    try:
        await p.OOLClient("127.0.0.1", "k", PORT + 9).async_get_state(1)
    except p.OOLConnectionError:
        pass
    left = S._not_before["127.0.0.1"] - loop.time()
    assert 4.5 <= left <= 5.01, left
    srv.close()
    p.FAILURE_GAP = p.SESSION_GAP = 0.0
    S._not_before.clear(); S._fail_streak.clear()
    ok("back-off after a refused or unanswered connect: 5 s, growing to 15 s while it keeps failing; a clean session resets it")


def check_health():
    log = []
    h = e.HubHealth(threshold=3, on_stuck=lambda: log.append("stuck"), on_ok=lambda: log.append("ok"))
    h.record_failure("refused"); h.record_failure("unreachable"); h.record_failure("refused"); h.record_failure("refused")
    assert log == [] and h.consecutive == 2                  # a timeout in between is a different problem and resets the count
    h.record_failure("silent")
    assert log == ["stuck"] and h.stuck
    h.record_failure("refused")
    assert log == ["stuck"]                                  # only once per episode
    h.record_success()
    assert log == ["stuck", "ok"] and not h.stuck and h.consecutive == 0
    h.record_success(); assert log == ["stuck", "ok"]
    for _ in range(5): h.record_failure("dropped")
    assert not h.stuck
    ok("repair logic: opens after 3 refused/unanswered polls in a row, once, closes when the hub answers; timeouts do not count")


async def main():
    check_pool(); check_christmas_pool(); check_picker(); check_health()
    await check_run()
    await check_hardening()
    print("\nall frenzy and hardening tests passed")


asyncio.run(main())
