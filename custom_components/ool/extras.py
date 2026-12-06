"""0.5.0 extras: holiday theme library, mixed-light plans, music sync, countdowns, quiet hours,
and the xLights/FPP (DDP / E1.31) bridge.

Pure asyncio, no Home Assistant imports (the offline tests load it directly). Home Assistant
service calls are injected as callables, so the same code runs against fakes in tests.
"""
from __future__ import annotations

import asyncio
import datetime as _dt
import logging
import math
import struct
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

try:  # inside Home Assistant
    from . import engine as eng
    from . import protocol as p
except ImportError:  # offline tests
    import sys as _sys
    eng = _sys.modules["ool_engine"]
    p = _sys.modules["p"]

_LOGGER = logging.getLogger(__name__)
ServiceCall = Callable[[str, str, dict], Awaitable[Any]]   # (domain, service, data)

# ---------------------------------------------------------------------------------- theme library
WHITE, RED, GREEN, BLUE = (255, 255, 255), (255, 0, 0), (0, 255, 0), (0, 0, 255)
DEFAULT_TEAM_COLORS = [(0, 51, 160), (255, 100, 0)]   # blue and orange; set your own in the options


@dataclass(frozen=True)
class ThemeDef:
    key: str
    name: str
    ool: tuple            # ("theme", theme_id, effect_id) or ("color", (r, g, b), brightness)
    colors: tuple         # colours for Hue / WLED lights, used round-robin
    wled_effect: str | None = None   # applied only if the WLED light lists it in effect_list


THEMES: dict[str, ThemeDef] = {t.key: t for t in (
    ThemeDef("christmas", "Christmas", ("theme", 0, 4), (RED, GREEN, WHITE), "Merry Christmas"),
    ThemeDef("new_year", "New Year", ("theme", 11, 2), ((255, 170, 0), WHITE, (192, 192, 192)), "Fireworks"),
    ThemeDef("valentines", "Valentine's Day", ("theme", 26, 1), (RED, (255, 60, 150), WHITE), "Colortwinkles"),
    ThemeDef("st_patricks", "St. Patrick's Day", ("theme", 27, 1), (GREEN, (0, 140, 40), (255, 200, 0)), "Twinkle"),
    ThemeDef("easter", "Easter", ("theme", 29, 1),
             ((255, 150, 200), (180, 150, 255), (150, 255, 200), (255, 240, 150)), "Colortwinkles"),
    ThemeDef("july_4th", "July 4th", ("theme", 30, 2), (RED, WHITE, BLUE), "Fireworks"),
    ThemeDef("halloween", "Halloween", ("theme", 31, 1), ((255, 100, 0), (150, 0, 255), (120, 255, 0)), "Halloween"),
    ThemeDef("thanksgiving", "Thanksgiving", ("theme", 32, 1), ((255, 100, 0), (255, 170, 0), (160, 70, 10)), "Candle"),
    ThemeDef("game_day", "Game Day", ("color", DEFAULT_TEAM_COLORS[0], 100), tuple(DEFAULT_TEAM_COLORS), "Running"),
)}
THEME_ALIASES = {
    "xmas": "christmas", "new_years": "new_year", "new_years_eve": "new_year", "nye": "new_year",
    "valentine": "valentines", "valentines_day": "valentines", "st_patrick": "st_patricks",
    "st_patricks_day": "st_patricks", "saint_patricks": "st_patricks", "fourth_of_july": "july_4th",
    "july_4": "july_4th", "independence_day": "july_4th", "4th_of_july": "july_4th", "gameday": "game_day",
    "game": "game_day",
}


def theme_key(value: str) -> str:
    k = str(value).strip().lower().replace("'", "").replace(".", "").replace("-", "_").replace(" ", "_")
    k = THEME_ALIASES.get(k, k)
    if k not in THEMES:
        raise eng.ShowError(f"unknown theme {value!r}; use one of: {', '.join(THEMES)} (or today)")
    return k


def parse_team_colors(text: str | None) -> list[tuple[int, int, int]]:
    """'blue, #ff6600' or 'blue; orange'. Empty -> the default blue and orange."""
    if not text or not str(text).strip():
        return list(DEFAULT_TEAM_COLORS)
    parts = [x for x in str(text).replace(";", ",").split(",") if x.strip()]
    if not 1 <= len(parts) <= 4:
        raise eng.ShowError("team colours: give 1-4 colours separated by commas")
    return [eng.parse_rgb(x.strip()) for x in parts]


def theme_def(key: str, team_colors: list | None = None) -> ThemeDef:
    t = THEMES[key]
    if key == "game_day":
        tc = tuple(team_colors or DEFAULT_TEAM_COLORS)
        t = ThemeDef(t.key, t.name, ("color", tc[0], 100), tc, t.wled_effect)
    return t


def ool_body(t: ThemeDef) -> bytes:
    if t.ool[0] == "theme":
        return p.body_theme(*eng.theme_effect(t.ool[1], t.ool[2]))
    return p.body_color(t.ool[1], t.ool[2])


# ---------------------------------------------------------------------------------- holidays by date
def easter(year: int) -> _dt.date:
    """Gregorian Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return _dt.date(year, month, day)


def thanksgiving(year: int) -> _dt.date:
    """US Thanksgiving: fourth Thursday of November."""
    first = _dt.date(year, 11, 1)
    return first + _dt.timedelta(days=(3 - first.weekday()) % 7 + 21)


def holiday_for(day: _dt.date) -> str | None:
    """Holiday theme for a date (US calendar), or None outside every window."""
    y = day.year
    if (day.month == 12 and day.day == 31) or (day.month == 1 and day.day == 1):
        return "new_year"
    tg = thanksgiving(y)
    if tg - _dt.timedelta(days=7) <= day <= tg:
        return "thanksgiving"
    if tg < day <= _dt.date(y, 12, 30):
        return "christmas"
    if _dt.date(y, 2, 7) <= day <= _dt.date(y, 2, 14):
        return "valentines"
    if _dt.date(y, 3, 10) <= day <= _dt.date(y, 3, 17):
        return "st_patricks"
    es = easter(y)
    if es - _dt.timedelta(days=7) <= day <= es:
        return "easter"
    if _dt.date(y, 7, 1) <= day <= _dt.date(y, 7, 4):
        return "july_4th"
    if day.month == 10:
        return "halloween"
    return None


# ---------------------------------------------------------------------------------- mixed lights
def plan_apply(t: ThemeDef, hue: list[str], wled: list[str], wled_effects: dict[str, list] | None = None,
               brightness: int = 200) -> list[tuple[str, str, dict]]:
    """Home Assistant calls that put the Hue and WLED lights on the theme's colours (round-robin)."""
    calls: list[tuple[str, str, dict]] = []
    for i, ent in enumerate(hue):
        calls.append(("light", "turn_on", {"entity_id": ent, "rgb_color": list(t.colors[i % len(t.colors)]),
                                           "brightness": brightness, "transition": 2}))
    for i, ent in enumerate(wled):
        data = {"entity_id": ent, "rgb_color": list(t.colors[i % len(t.colors)]), "brightness": brightness}
        effects = (wled_effects or {}).get(ent) or []
        if t.wled_effect and t.wled_effect in effects:
            data["effect"] = t.wled_effect
        calls.append(("light", "turn_on", data))
    return calls


# ---------------------------------------------------------------------------------- music sync
# ESTIMATED tempos (beats per minute) for the 12 built-in songs, by ear from common arrangements of
# these carols, not measured from the hub's audio. Song ids are 0-based (app number - 1).
SONG_BPM_ESTIMATED: dict[int, int] = {
    0: 120,   # Jingle Bells (Instrumental)
    1: 100,   # Classic Christmas Medley (Joy to the World)
    2: 150,   # Bell Carol (Carol of the Bells)
    3: 72,    # Dance of the Sugar Plum Fairy
    4: 112,   # Deck the Halls
    5: 80,    # Religious Medley (Away in a Manger)
    6: 120,   # Jingle Bells (Vocal)
    7: 148,   # Feliz Navidad
    8: 100,   # Jolly Old St. Nicholas
    9: 130,   # Magic Sleigh Ride
    10: 135,  # Santa's Gonna Swing Tonight
    11: 70,   # Have Yourself a Merry Little Christmas
}
HUE_MIN_INTERVAL = 1.0      # at most ~1 update per second per Hue light (bridge rate limit)
HUE_LIGHTS_PER_SECOND = 8   # and spread a big Hue set so the bridge sees <= ~8 light commands/s
WLED_MIN_INTERVAL = 0.5


def pulse_interval(bpm: float, min_interval: float) -> float:
    """Smallest whole number of beats that is at least min_interval seconds."""
    beat = 60.0 / max(30.0, min(240.0, float(bpm)))
    return round(beat * max(1, math.ceil(min_interval / beat - 1e-9)), 4)


class MusicSync:
    """Pulses Hue / WLED brightness at the song's (estimated) tempo while an OOL song plays.

    Tempo-matched, not beat-locked: the hub never reports beats. Does nothing when no lights are set."""

    HIGH, LOW = 255, 70

    def __init__(self, call: ServiceCall, hue: list[str], wled: list[str], *,
                 snapshot: Callable[[list[str]], Awaitable[None]] | None = None,
                 restore: Callable[[], Awaitable[None]] | None = None,
                 sleep=asyncio.sleep, clock=time.monotonic) -> None:
        self.call, self.hue, self.wled = call, list(hue), list(wled)
        self.snapshot, self.restore = snapshot, restore
        self.sleep, self.clock = sleep, clock
        self.enabled = False
        self.song: int | None = None
        self._task: asyncio.Task | None = None
        self.calls = 0
        self.last_error: str | None = None

    @property
    def has_lights(self) -> bool:
        return bool(self.hue or self.wled)

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def intervals(self, song: int) -> tuple[float, float]:
        bpm = SONG_BPM_ESTIMATED.get(song, 110)
        hue_min = max(HUE_MIN_INTERVAL, len(self.hue) / HUE_LIGHTS_PER_SECOND)
        return pulse_interval(bpm, hue_min), pulse_interval(bpm, WLED_MIN_INTERVAL)

    async def update(self, playing: bool, song: int | None) -> None:
        """Call on every hub state change."""
        want = self.enabled and self.has_lights and playing and song is not None
        if want and self.running and song == self.song:
            return
        if self.running:
            await self._stop(restore=not want)
        if want:
            if self.snapshot and self.song is None:
                await self.snapshot(self.hue + self.wled)
            self.song = song
            self._task = asyncio.ensure_future(self._run(song))
        else:
            self.song = None

    async def set_enabled(self, on: bool) -> None:
        self.enabled = on
        if not on and (self.running or self.song is not None):
            await self._stop(restore=True)
            self.song = None

    async def _stop(self, restore: bool) -> None:
        t, self._task = self._task, None
        if t is not None:
            t.cancel()
            try:
                await t
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        if restore and self.restore:
            try:
                await self.restore()
            except Exception as err:  # noqa: BLE001
                self.last_error = str(err)
            self.song = None

    async def _run(self, song: int) -> None:
        hue_iv, wled_iv = self.intervals(song)
        now = self.clock()
        nxt = {"hue": now, "wled": now}
        high = {"hue": True, "wled": True}
        while True:
            now = self.clock()
            for grp, ents, iv in (("hue", self.hue, hue_iv), ("wled", self.wled, wled_iv)):
                if not ents or now < nxt[grp]:
                    continue
                bri = self.HIGH if high[grp] else self.LOW
                high[grp] = not high[grp]
                data = {"entity_id": ents, "brightness": bri,
                        "transition": round(min(iv * 0.6, 1.0) if grp == "hue" else min(iv * 0.4, 0.3), 2)}
                try:
                    await self.call("light", "turn_on", data)
                    self.calls += 1
                except Exception as err:  # noqa: BLE001 - a missing light must not kill the loop
                    self.last_error = str(err)
                nxt[grp] += iv
                if nxt[grp] < now:            # fell behind: skip ahead instead of bursting
                    nxt[grp] = now + iv
            waits = [nxt[g] - self.clock() for g, e in (("hue", self.hue), ("wled", self.wled)) if e]
            await self.sleep(max(0.02, min(waits)))


# ---------------------------------------------------------------------------------- countdowns
COUNTDOWN_COLORS = ["red", "orange", "yellow", "green", "cyan", "blue", "purple", "magenta", "pink", "white"]
COUNTDOWN_MAX_LEAD = 2 * 3600 - 600


def build_countdown(target: _dt.datetime, now: _dt.datetime, *, start: dict, final: dict,
                    song: int | None = None, hold: float = 60, name: str = "Countdown") -> dict:
    """A show dict that holds `start` until the last 10 seconds, counts down one colour a second,
    then shows `final` (and plays `song`, 1-12) at `target` for `hold` seconds, then restores.

    `start` / `final` are show-step look dicts, e.g. {"theme": "Gold", "effect": "Sparkle"}."""
    if target.tzinfo is None:
        target = target.replace(tzinfo=now.tzinfo)
    target = target.astimezone(now.tzinfo).replace(microsecond=0)
    lead = (target - now).total_seconds()
    if lead < 1:
        raise eng.ShowError("the countdown target is in the past")
    if lead > COUNTDOWN_MAX_LEAD:
        raise eng.ShowError("the countdown target is more than 1 h 50 min away; start it closer to the time "
                            "(for example with an automation 10 minutes before)")
    hold = float(max(5, min(1800, hold)))
    steps: list[dict] = [{"power": True}, dict(start)]
    for i, col in zip(range(10, 0, -1), COUNTDOWN_COLORS):
        t = target - _dt.timedelta(seconds=i)
        if (t - now).total_seconds() > 1:
            steps.append({"at_time": t.strftime("%H:%M:%S"), "color": col,
                          "brightness": 20 + 8 * (10 - i), "label": str(i)})
    steps.append({"at_time": target.strftime("%H:%M:%S"), **final, "label": "zero"})
    if song is not None:
        steps.append({"play_song": song})
    steps.append({"wait": hold})
    if song is not None:
        steps.append({"pause": True})
    return {"name": name, "description": f"Countdown to {target.isoformat()}",
            "max_duration": int(lead + hold + 60), "restore": True, "steps": steps}


def look_step(theme=None, effect=None, color=None, brightness=None) -> dict:
    """Show-step look from service fields; a holiday-library key (e.g. 'christmas') is accepted as theme."""
    if color is not None:
        st = {"color": color}
        if brightness is not None:
            st["brightness"] = brightness
        return st
    if theme is None:
        return {"theme": "Christmas LightShow"}
    try:
        t = THEMES[theme_key(theme)]
        if t.ool[0] == "theme":
            return {"theme": t.ool[1], "effect": effect if effect is not None else t.ool[2]}
        return {"color": list(t.ool[1]), "brightness": t.ool[2]}
    except eng.ShowError:
        st = {"theme": theme}
        if effect is not None:
            st["effect"] = effect
        return st


# ---------------------------------------------------------------------------------- quiet hours
def parse_hhmm(v) -> _dt.time | None:
    if v in (None, ""):
        return None
    if isinstance(v, _dt.time):
        return v.replace(second=0, microsecond=0)
    parts = str(v).strip().split(":")
    try:
        return _dt.time(int(parts[0]), int(parts[1]))
    except (ValueError, IndexError) as err:
        raise eng.ShowError(f"bad time {v!r} (use HH:MM)") from err


def in_window(t: _dt.time, start: _dt.time | None, end: _dt.time | None) -> bool:
    """True when t is inside [start, end); windows may wrap midnight. Missing start/end = never."""
    if start is None or end is None or start == end:
        return False
    t = t.replace(second=0, microsecond=0, tzinfo=None)
    if start < end:
        return start <= t < end
    return t >= start or t < end


MUSIC_START_SUBS = (0x01, 0x03)   # aa 00 00 01 <sub>: play, resume (pause stays allowed)


def is_music_start(body: bytes) -> bool:
    return len(body) >= 5 and body[0] == p.OP_SET and body[3] == 0x01 and body[4] in MUSIC_START_SUBS


# ---------------------------------------------------------------------------------- xLights / FPP bridge
DDP_PORT, E131_PORT = 4048, 5568
_ACN_ID = b"ASC-E1.17\x00\x00\x00"


def parse_ddp(data: bytes) -> tuple[int, bytes] | None:
    """DDP packet -> (byte offset, channel data). None for anything that is not display data."""
    if len(data) < 10 or data[0] & 0xC0 != 0x40:
        return None
    hdr = 14 if data[0] & 0x10 else 10
    if data[3] >= 246 or data[0] & 0x02 or data[0] & 0x04:   # status/config/control ids, query/reply flags
        return None
    offset = struct.unpack_from(">I", data, 4)[0]
    length = struct.unpack_from(">H", data, 8)[0]
    payload = data[hdr:hdr + length]
    if len(payload) < length:
        return None
    return offset, bytes(payload)


def parse_e131(data: bytes) -> tuple[int, bytes, bool] | None:
    """E1.31 data packet -> (universe, DMX slots without the start code, stream_terminated)."""
    if len(data) < 126 or data[4:16] != _ACN_ID:
        return None
    if struct.unpack_from(">I", data, 18)[0] != 0x00000004 or struct.unpack_from(">I", data, 40)[0] != 0x00000002:
        return None
    options = data[112]
    if options & 0x80:          # preview data: not for live output
        return None
    universe = struct.unpack_from(">H", data, 113)[0]
    if data[117] != 0x02 or data[125] != 0x00:   # DMP set-property, DMX start code 0
        return None
    count = struct.unpack_from(">H", data, 123)[0]
    slots = data[126:125 + count]
    return universe, bytes(slots), bool(options & 0x40)


def e131_packet(universe: int, slots: bytes, seq: int = 0, terminated: bool = False, source: str = "OOL test") -> bytes:
    """Build an E1.31 data packet (tests and the sender tool)."""
    n = len(slots) + 1
    pkt = bytearray(126 + len(slots))
    struct.pack_into(">HH12s", pkt, 0, 0x0010, 0x0000, _ACN_ID)
    struct.pack_into(">HI16s", pkt, 16, 0x7000 | (109 + n), 0x00000004, b"\x00" * 16)
    struct.pack_into(">HI", pkt, 38, 0x7000 | (87 + n), 0x00000002)
    pkt[44:44 + 64] = source.encode()[:63].ljust(64, b"\x00")
    pkt[108] = 100; pkt[111] = seq & 0xFF; pkt[112] = 0x40 if terminated else 0
    struct.pack_into(">H", pkt, 113, universe)
    struct.pack_into(">HBBHHH", pkt, 115, 0x7000 | (10 + n), 0x02, 0xA1, 0x0000, 0x0001, n)
    pkt[125] = 0
    pkt[126:] = slots
    return bytes(pkt)


def ddp_packet(offset: int, data: bytes, seq: int = 1, push: bool = True) -> bytes:
    return bytes([0x40 | (0x01 if push else 0), seq & 0x0F, 0x01, 0x01]) + struct.pack(">IH", offset, len(data)) + data


@dataclass
class BridgeConfig:
    protocol: str = "ddp"          # ddp | e131
    port: int = DDP_PORT
    universe: int = 1
    start_channel: int = 1         # 1-based; R, G, B
    power_channel: int = 0         # 0 = none; value >= 128 = on
    theme_channel: int = 0         # 0 = none; 1-44 = theme (app order), 0 = use RGB
    restore: bool = True           # put back the earlier look when the sender stops
    idle_timeout: float = 5.0

    def needed(self) -> int:
        return max(self.start_channel + 2, self.power_channel, self.theme_channel)


def map_channels(ch: bytes, cfg: BridgeConfig) -> list[bytes]:
    """Channel bytes (index 0 = channel 1) -> hub frame bodies for the latest value."""
    def get(n: int) -> int | None:
        return ch[n - 1] if n and 0 < n <= len(ch) else None
    pw = get(cfg.power_channel)
    if pw is not None and pw < 128:
        return [p.body_power(False)]
    th = get(cfg.theme_channel)
    if th is not None and 1 <= th <= 44:
        return [p.body_theme(*eng.theme_effect(th - 1))]
    s = cfg.start_channel
    if len(ch) < s + 2:
        return []
    rgb = (ch[s - 1], ch[s], ch[s + 1])
    peak = max(rgb)
    if peak == 0:
        return [p.body_color((0, 0, 0), 1)]          # dark, like a flash's off phase
    full = tuple(round(v * 255 / peak) for v in rgb)
    return [p.body_color(full, max(1, round(peak * 100 / 255)))]


class Bridge:
    """Coalesces incoming DDP / E1.31 frames and sends the latest value through the hub queue.

    One held session while the sender streams (at most 4 frames/s, only changes are sent); the session
    is released when the sender goes quiet for idle_timeout seconds or anyone else needs the hub."""

    def __init__(self, queue, cfg: BridgeConfig, *, on_state=None) -> None:
        self.queue, self.cfg = queue, cfg
        self.on_state = on_state
        self.buf = bytearray(max(512, cfg.needed()))
        self._new = asyncio.Event()
        self.last_packet = 0.0
        self._task: asyncio.Task | None = None
        self._stop = False
        self.stats = {"packets": 0, "ignored": 0, "frames_sent": 0, "sessions": 0, "last_sender": None}

    def feed_ddp(self, data: bytes, addr=None) -> None:
        r = parse_ddp(data)
        if r is None:
            self.stats["ignored"] += 1
            return
        off, payload = r
        if off < len(self.buf):
            chunk = payload[: len(self.buf) - off]
            self.buf[off:off + len(chunk)] = chunk
        self._got(addr)

    def feed_e131(self, data: bytes, addr=None) -> None:
        r = parse_e131(data)
        if r is None or r[0] != self.cfg.universe:
            self.stats["ignored"] += 1
            return
        universe, slots, terminated = r
        self.buf[: len(slots)] = slots[: len(self.buf)]
        if terminated:
            self.last_packet = 0.0
            self._new.set()
            return
        self._got(addr)

    def _got(self, addr) -> None:
        self.stats["packets"] += 1
        self.stats["last_sender"] = addr[0] if addr else None
        self.last_packet = time.monotonic()
        self._new.set()
        if not self._stop and (self._task is None or self._task.done()):
            self._task = asyncio.ensure_future(self._session())

    @property
    def active(self) -> bool:
        return self._task is not None and not self._task.done()

    async def close(self) -> None:
        self._stop = True
        self._new.set()
        if self._task is not None:
            try:
                await self._task
            except Exception:  # noqa: BLE001
                pass

    async def _session(self) -> None:
        if self.queue.show is not None:
            await self.queue.stop_show(restore=False, reason="bridge")
        try:
            await self.queue.hold("bridge", self._run)
        except Exception as err:  # noqa: BLE001 - next packet retries (the client spaces sessions)
            _LOGGER.warning("OOL bridge session ended: %s", err)

    async def _run(self, h) -> None:
        self.stats["sessions"] += 1
        before = await h.status()
        snap = eng.take_snapshot(before, self.queue.mode)
        last: list[bytes] = []
        while not self._stop:
            if self._new.is_set():
                self._new.clear()
                bodies = map_channels(bytes(self.buf[: self.cfg.needed()]), self.cfg)
                if bodies and bodies != last:
                    for b in bodies:
                        await h.send(b)           # Held.send spaces state frames >= 0.25 s apart
                        self.stats["frames_sent"] += 1
                    last = bodies
            if time.monotonic() - self.last_packet > self.cfg.idle_timeout or self.queue.waiting:
                break
            await h.idle(0.25, self._new)
        if self.cfg.restore:
            cur = await h.status()
            for b in eng.restore_bodies(snap, cur, self.queue.mode, music=False):
                await h.send(b)
            self.queue.mode = snap.mode
        await h.idle(0.3)
        self.queue.on_state(await h.status())


class _BridgeProtocol(asyncio.DatagramProtocol):
    def __init__(self, bridge: Bridge) -> None:
        self.bridge = bridge

    def datagram_received(self, data: bytes, addr) -> None:
        if self.bridge.cfg.protocol == "e131":
            self.bridge.feed_e131(data, addr)
        else:
            self.bridge.feed_ddp(data, addr)


async def start_listener(bridge: Bridge, host: str = "0.0.0.0"):
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(lambda: _BridgeProtocol(bridge),
                                                       local_addr=(host, bridge.cfg.port))
    return transport
