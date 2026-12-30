"""Offline tests for the Christmas Lights / Christmas Music switches (0.8.0). No Home Assistant needed.

Home Assistant modules are replaced by small stubs so switch.py can be imported and its two new
switches exercised against an in-memory fake hub.

Run from the repository root:  python3 tests/test_christmas_switches.py
"""
import asyncio
import importlib.util
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG_DIR = ROOT / "custom_components" / "ool"


def ok(msg):
    print("ok -", msg)


# ---------------------------------------------------------------- Home Assistant stubs
def _mod(name, **attrs):
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    sys.modules[name] = m
    return m


class _SwitchEntity:
    pass


class _CoordinatorEntity:
    def __class_getitem__(cls, item):
        return cls

    def __init__(self, coordinator):
        self.coordinator = coordinator


class _RestoreEntity:
    pass


_mod("homeassistant")
_mod("homeassistant.components")
_mod("homeassistant.components.switch", SwitchEntity=_SwitchEntity)
_mod("homeassistant.config_entries", ConfigEntry=object)
_mod("homeassistant.const", EntityCategory=types.SimpleNamespace(CONFIG="config"), CONF_HOST="host")
_mod("homeassistant.core", Event=object, EventStateChangedData=object, HomeAssistant=object,
     callback=lambda f: f)
_mod("homeassistant.helpers")
_mod("homeassistant.helpers.event", async_track_state_change_event=lambda *a, **k: None)
_mod("homeassistant.helpers.restore_state", RestoreEntity=_RestoreEntity)
_mod("homeassistant.helpers.entity_platform", AddConfigEntryEntitiesCallback=object)
_mod("homeassistant.helpers.device_registry", DeviceInfo=dict)
_mod("homeassistant.helpers.update_coordinator", CoordinatorEntity=_CoordinatorEntity)

pkg = types.ModuleType("ool")
pkg.__path__ = [str(PKG_DIR)]
pkg.OOLCoordinator = object
sys.modules["ool"] = pkg


def load(name):
    spec = importlib.util.spec_from_file_location(f"ool.{name}", PKG_DIR / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[f"ool.{name}"] = m
    spec.loader.exec_module(m)
    return m


p = load("protocol")
const = load("const")
eng = load("engine")
ex = load("extras")
entity = load("entity")
sw = load("switch")

sw.RESUME_WATCH_STEP = 0.02
sw.RESUME_WATCH_SECONDS = 0.1


# ---------------------------------------------------------------- in-memory fake hub + coordinator
class State:
    def __init__(self, **kw):
        self.on = kw.get("on", False)
        self.theme = kw.get("theme", 0)
        self.effect = kw.get("effect", 4)
        self.play_status = kw.get("play_status", 0)
        self.play_index = kw.get("play_index", 2)
        self.play_mode = kw.get("play_mode", 1)
        self.songs = kw.get("songs", [1, 0, 2, 3, 5, 4, 255, 255, 255, 255, 255, 255])
        self.rgb = (255, 255, 255)
        self.brightness = 100


class FakeHass:
    def __init__(self):
        self.tasks = []

    def async_create_background_task(self, coro, name):
        t = asyncio.get_running_loop().create_task(coro)
        self.tasks.append(t)
        return t


class FakeCoordinator:
    def __init__(self, state, *, resume_on_power=True, op2=False, original6=True, unlocked=False):
        self.data = state
        self.resume_on_power = resume_on_power   # hub restarts a remembered song when powered on
        self.sent: list[list[bytes]] = []
        self.refreshes = 0
        self.songs_unlocked = unlocked
        self.op2_audio_devices = [{"slot": 1}] if op2 else []
        self.original6_audio_devices = [{"slot": 2}] if original6 else []
        self.hub_info = {"playlist_slots": 12}
        self.queue = types.SimpleNamespace(mode=eng.MODE_THEME, mode_known=True, busy=False, show=None)
        self.client = types.SimpleNamespace(version="5.8.3", radio_version=4)
        self.config_entry = types.SimpleNamespace(unique_id="testhub", data={"host": "testhub"})
        self.last_music_start = 0.0
        self.hold_sends: asyncio.Event | None = None
        self.send_entered = asyncio.Event()

    def playlist_frame(self, ids):
        return p.body_playlist(ids, "5.8.3", 4)

    async def async_send(self, bodies):
        self.sent.append(list(bodies))
        # Match the real coordinator: record a music start before waiting for the hub.
        if any(ex.is_music_start(b) for b in bodies):
            self.last_music_start = time.monotonic()
        if self.hold_sends is not None:
            self.send_entered.set()
            await self.hold_sends.wait()
        for b in bodies:
            self._apply(b)

    def _apply(self, b):
        st = self.data
        if b[:3] == bytes([p.OP_QUERY, 0x09, 0x01]):
            st.on = True
            if self.resume_on_power and st.play_status == 0:
                st.play_status = 1          # the hub brings the remembered song back
        elif b[:3] == bytes([p.OP_QUERY, 0x09, 0x00]):
            st.on, st.play_status = False, 0
        elif b[0] == p.OP_SET and b[3] == 0x01:
            sub = b[4]
            if sub == 0x00:
                st.play_mode = b[5]
            elif sub == 0x01:
                st.play_status, st.play_index = 1, b[5]
            elif sub == 0x02:
                st.play_status = 2
            elif sub == 0x03:
                st.play_status = 3
        elif b[0] == p.OP_SET and b[3] == 0x02:
            st.theme, st.effect = b[4], b[5]
            self.queue.mode = eng.MODE_THEME
        elif b[0] == p.OP_SET and b[3] in (0x05, 0x06):
            n = 6 if b[3] == 0x05 else 12
            new = list(b[5:5 + n])
            st.songs = new if n == 12 else new + st.songs[6:]

    async def async_request_refresh(self):
        self.refreshes += 1

    def flat(self):
        return [b for batch in self.sent for b in batch]


def music_frames(bodies):
    return [b for b in bodies if b[0] == p.OP_SET and b[3] == 0x01]


PAUSE = p.body_music_pause()


async def settle(c):
    await asyncio.sleep(sw.RESUME_WATCH_SECONDS + 4 * sw.RESUME_WATCH_STEP)


async def main():
    # entities are registered
    added = []

    class Entry:
        runtime_data = None
    c0 = FakeCoordinator(State())
    c0.sets = {}
    Entry.runtime_data = c0
    await sw.async_setup_entry(None, Entry, lambda ents: added.extend(ents))
    names = [type(e).__name__ for e in added]
    assert "OOLChristmasLightsSwitch" in names and "OOLChristmasMusicSwitch" in names
    ok("both Christmas switches are registered")

    # 1. lights off, music paused earlier (hub reports idle): lights on, hub restarts song -> paused again
    c = FakeCoordinator(State(on=False, play_status=0))
    s = sw.OOLChristmasLightsSwitch(c)
    s.hass = FakeHass()
    await s.async_turn_on()
    assert c.data.on is True
    assert PAUSE in c.flat(), "restarted song should be paused right after power-on"
    assert c.data.play_status == 2
    await settle(c)
    assert c.data.play_status == 2
    ok("Christmas Lights on: hub-restarted song is paused again; lights stay on")

    # 2. hub restarts the song late (after the power-on status read): the watch pauses it
    c = FakeCoordinator(State(on=False, play_status=0), resume_on_power=False)
    s = sw.OOLChristmasLightsSwitch(c)
    s.hass = FakeHass()
    await s.async_turn_on()
    assert PAUSE not in c.flat()
    await asyncio.sleep(sw.RESUME_WATCH_STEP * 1.5)
    c.data.play_status = 1                     # hub restarts the song a moment later
    await settle(c)
    assert c.data.play_status == 2 and c.refreshes >= 1
    ok("Christmas Lights on: a late restart is caught by the gentle watch and paused")

    # 3. music was playing before the lights come on: it keeps playing
    c = FakeCoordinator(State(on=False, play_status=1))
    s = sw.OOLChristmasLightsSwitch(c)
    s.hass = FakeHass()
    await s.async_turn_on()
    await settle(c)
    assert PAUSE not in c.flat() and c.data.play_status == 1
    ok("Christmas Lights on while music was playing leaves it playing")

    # 4. lights already on and playing: turning the switch on again does not pause
    c = FakeCoordinator(State(on=True, play_status=1))
    s = sw.OOLChristmasLightsSwitch(c)
    s.hass = FakeHass()
    await s.async_turn_on()
    await settle(c)
    assert PAUSE not in c.flat() and c.data.play_status == 1
    ok("Christmas Lights on while already on does not touch playing music")

    # 5. Christmas Music started during the watch window is not paused
    c = FakeCoordinator(State(on=False, play_status=0), resume_on_power=False)
    s = sw.OOLChristmasLightsSwitch(c)
    s.hass = FakeHass()
    await s.async_turn_on()
    m = sw.OOLChristmasMusicSwitch(c)
    await m.async_turn_on()
    await settle(c)
    assert c.data.play_status in (1, 3) and PAUSE not in c.flat()
    ok("Christmas Music started right after Lights on is not paused by the watch")

    # 5b. a song started from the speaker / ool.play_song during the watch is not paused
    c = FakeCoordinator(State(on=False, play_status=0), resume_on_power=False)
    s = sw.OOLChristmasLightsSwitch(c)
    s.hass = FakeHass()
    await s.async_turn_on()
    await c.async_send([p.body_music_play(2)])
    await settle(c)
    assert c.data.play_status in (1, 3) and PAUSE not in c.flat()
    ok("play_song / speaker start right after Lights on is not paused by the watch")

    # 5c. a music start queued while the lights-on send is still waiting for the hub
    c = FakeCoordinator(State(on=False, play_status=0), resume_on_power=False)
    c.hold_sends = asyncio.Event()
    s = sw.OOLChristmasLightsSwitch(c)
    s.hass = FakeHass()
    lights_task = asyncio.create_task(s.async_turn_on())
    await c.send_entered.wait()
    music_task = asyncio.create_task(c.async_send([p.body_music_play(2)]))
    while len(c.sent) < 2:
        await asyncio.sleep(0)  # music start is recorded before it waits for the hub
    assert c.last_music_start > 0.0
    c.hold_sends.set()
    await lights_task
    await music_task
    await settle(c)
    assert c.data.on is True and c.data.play_status in (1, 3) and PAUSE not in c.flat()
    ok("music start queued during the lights-on send is not paused")

    # 5d. music starts first and is still waiting for the hub when Christmas Lights turns on
    c = FakeCoordinator(State(on=False, play_status=0), resume_on_power=False)
    c.hold_sends = asyncio.Event()
    s = sw.OOLChristmasLightsSwitch(c)
    s.hass = FakeHass()
    music_task = asyncio.create_task(c.async_send([p.body_music_play(2)]))
    await c.send_entered.wait()
    assert c.last_music_start > 0.0 and c.data.play_status == 0 and c.data.on is False
    lights_task = asyncio.create_task(s.async_turn_on())
    while len(c.sent) < 2:
        await asyncio.sleep(0)
    c.hold_sends.set()
    await music_task
    await lights_task
    await settle(c)
    assert c.data.on is True and c.data.play_status in (1, 3) and PAUSE not in c.flat()
    ok("music start queued before Christmas Lights is not paused")

    # 5e. no integration music start: a song the hub restarts by itself is still paused,
    # including soon after boot when monotonic() is small and last_music_start is still 0.0
    real_monotonic = sw.monotonic
    sw.monotonic = lambda: 5.0
    try:
        c = FakeCoordinator(State(on=False, play_status=0))
        assert c.last_music_start == 0.0
        s = sw.OOLChristmasLightsSwitch(c)
        s.hass = FakeHass()
        await s.async_turn_on()
        await settle(c)
        assert PAUSE in c.flat() and c.data.play_status == 2
    finally:
        sw.monotonic = real_monotonic
    ok("hub-restarted song is paused when no recent music start was sent")

    # 5f. a music start older than the grace window does not keep a hub restart playing
    c = FakeCoordinator(State(on=False, play_status=0))
    c.last_music_start = time.monotonic() - (sw.MUSIC_START_GRACE + 1.0)
    s = sw.OOLChristmasLightsSwitch(c)
    s.hass = FakeHass()
    await s.async_turn_on()
    await settle(c)
    assert PAUSE in c.flat() and c.data.play_status == 2
    ok("an old music start does not stop Christmas Lights pausing a hub restart")

    # 6. lights off sends the normal off frame
    c = FakeCoordinator(State(on=True))
    s = sw.OOLChristmasLightsSwitch(c)
    await s.async_turn_off()
    assert c.flat() == [p.body_power(False)] and c.data.on is False and s.is_on is False
    ok("Christmas Lights off sends the normal off frame")

    # 7. Christmas Music on: full playable playlist (original 6), Random, light show, play
    c = FakeCoordinator(State(on=False, play_status=0, play_mode=0, songs=[1, 255, 255, 255, 255, 255] + [255] * 6,
                              play_index=2), resume_on_power=False)
    m = sw.OOLChristmasMusicSwitch(c)
    await m.async_turn_on()
    assert m.playable_song_ids() == [0, 1, 2, 3, 4, 5]
    assert sorted(x for x in c.data.songs if x != 255) == [0, 1, 2, 3, 4, 5]
    assert c.data.play_mode == 1 and c.data.on and (c.data.theme, c.data.effect) == (0, 4)
    assert c.data.play_status == 1 and m.is_on is True
    assert len(c.sent) == 1, "everything goes out in one hub session"
    ok("Christmas Music on loads songs 1-6, sets Random, starts the Christmas LightShow and plays")

    # 8. playlist already holds all six (any order): not rewritten
    c = FakeCoordinator(State(on=True, play_status=0), resume_on_power=False)
    m = sw.OOLChristmasMusicSwitch(c)
    await m.async_turn_on()
    assert not [b for b in c.flat() if b[0] == p.OP_SET and b[3] in (0x05, 0x06)]
    ok("Christmas Music on leaves a playlist that already has all playable songs alone")

    # 9. paused music is resumed; off pauses
    c = FakeCoordinator(State(on=True, play_status=2, play_index=4), resume_on_power=False)
    m = sw.OOLChristmasMusicSwitch(c)
    await m.async_turn_on()
    assert p.body_music_resume() in c.flat() and c.data.play_status == 3 and m.is_on
    await m.async_turn_off()
    assert c.data.play_status == 2 and m.is_on is False
    ok("Christmas Music on resumes paused music; off pauses")

    # 10. Operation 2 speakers only: songs 7-12 join; with any original-6 speaker they stay out
    c = FakeCoordinator(State(), op2=True, original6=False, unlocked=True)
    assert sw.OOLChristmasMusicSwitch(c).playable_song_ids() == list(range(12))
    c = FakeCoordinator(State(), op2=True, original6=True, unlocked=True)
    assert sw.OOLChristmasMusicSwitch(c).playable_song_ids() == list(range(6))
    ok("songs 7-12 are included only when every paired speaker can play them")

    print("\nall Christmas switch tests passed")


asyncio.run(main())
