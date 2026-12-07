"""Show-state manager, event flashes, show engine and hub watchdog for the OOL integration.

Pure asyncio, no Home Assistant imports, so the offline fake-hub tests can load it directly.

Rules that every hub write follows (they come from what the real hub tolerates):
  * One serialised path to the hub (HubQueue). The client's lock plus the per-host session gap
    (1 s between sessions, 5 s after a failure) already prevent reconnect bursts; the queue adds
    ownership: while a show or a flash holds the hub, nobody else opens a session.
  * Inside a held session, state-changing frames are spaced at least FRAME_INTERVAL apart
    (4 per second). The official app's colour picker sent 3 frames in 0.6 s, so this is inside
    what the hub has been seen to accept. Keepalives (af) are sent while idle.
  * Temporary actions snapshot the hub state first and restore it afterwards.
"""
from __future__ import annotations

import asyncio
import contextlib
import datetime as _dt
import json
import logging
import random
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

try:  # inside Home Assistant
    from . import protocol as p
    from . import const as c
except ImportError:  # loaded as a plain module by the offline tests
    import importlib.util as _ilu
    import sys as _sys

    def _load(name: str):
        if name in _sys.modules:
            return _sys.modules[name]
        spec = _ilu.spec_from_file_location(name, Path(__file__).with_name(f"{name.split('_', 1)[1]}.py"))
        mod = _ilu.module_from_spec(spec)
        _sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    p = _sys.modules.get("p") or _load("ool_protocol")
    c = _load("ool_const")

_LOGGER = logging.getLogger(__name__)

FRAME_INTERVAL = 0.25      # max 4 state frames per second inside a held session
KEEPALIVE_IDLE = 0.7       # af keepalive cadence while a held session waits (proven on the real hub)
POWER_OFF_REPEATS_DEFAULT = 3   # a6 09 00 copies in one session (projector may miss a single RF off)
POWER_OFF_REPEATS_MIN = 1
POWER_OFF_REPEATS_MAX = 5
POWER_OFF_GAP = 1.0        # seconds between repeated off frames; keepalives fill the gap
REASSERT_SECONDS = 120.0   # re-send the current colour/theme after this long without a state frame
MAX_SHOW_SECONDS = 7200.0  # hard cap for any one show
DEFAULT_SHOW_SECONDS = 1800.0
FLASH_MAX_PER_MINUTE = 6
FLASH_MAX_AGE = 10.0       # a queued flash older than this is dropped
FLASH_MAX_TOTAL = 30.0     # seconds

MODE_THEME, MODE_COLOR = "theme", "color"

# ---- Frenzy shows (0.7.0 / 0.7.1): random built-in theme + effect combos, one persistent session
FRENZY_NAME = "Random Frenzy"
CHRISTMAS_FRENZY_NAME = "Christmas Frenzy"
FRENZY_MIN_INTERVAL = 0.25    # seconds between hops: the fastest the hub took cleanly in the 2026-12-06 hop test (80/80 at 0.25 s); FRAME_INTERVAL is the same floor
FRENZY_MAX_INTERVAL = 30.0
FRENZY_DEFAULT_INTERVAL = 1.0   # 3, 2, 1, 0.5 and 0.25 s were all accepted; 1 s is the default because each hop restarts the theme animation
FRENZY_CHRISTMAS_DEFAULT_INTERVAL = 0.25  # Christmas Frenzy is meant to feel fast; it shares the hop-interval number
FRENZY_MAX_SECONDS = 3600.0   # a frenzy that nobody stops ends itself after an hour (and restores the look)
FRENZY_POOLS = ("random", "christmas")
# Christmas-coloured themes only: red, green, gold and warm whites, plus Christmas LightShow and the
# red/green/white combinations. Christmas LightShow is a preset, so only effect 4 (Lightshow) is valid.
# Left out: Rainbow Wave, Frozen Fire, Colour Frenzy, Multichange, cool/pure whites, orange, pink/blue/turquoise
# combos, and every non-Christmas holiday (Halloween, Thanksgiving, and the rest).
CHRISTMAS_FRENZY_THEMES = (0, 6, 8, 9, 10, 11, 12, 14, 17, 33, 34, 36)


class ShowError(ValueError):
    """A show definition or a show/flash request is invalid."""


# ------------------------------------------------------------------ names
_THEME_BY_NAME = {v.lower(): k for k, v in c.THEMES.items()}
_EFFECT_BY_NAME = {v.lower(): k for k, v in c.EFFECTS.items()}
COLOR_NAMES = {
    "red": (255, 0, 0), "green": (0, 255, 0), "blue": (0, 0, 255), "white": (255, 255, 255),
    "warm_white": (255, 180, 100), "gold": (255, 170, 0), "yellow": (255, 230, 0), "orange": (255, 100, 0),
    "purple": (150, 0, 255), "pink": (255, 60, 150), "cyan": (0, 220, 255), "magenta": (255, 0, 200),
    "black": (0, 0, 0),
}


def theme_id(value) -> int:
    if isinstance(value, bool):
        raise ShowError(f"unknown theme {value!r}")
    if isinstance(value, int) or (isinstance(value, str) and value.strip().isdigit()):
        tid = int(value)
        if tid in c.THEMES:
            return tid
        raise ShowError(f"theme id {tid} is not 0-{max(c.THEMES)}")
    tid = _THEME_BY_NAME.get(str(value).strip().lower())
    if tid is None:
        raise ShowError(f"unknown theme {value!r}")
    return tid


def effect_id(value) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and value in c.EFFECTS:
        return value
    if isinstance(value, str) and value.strip().isdigit() and int(value) in c.EFFECTS:
        return int(value)
    eid = _EFFECT_BY_NAME.get(str(value).strip().lower())
    if eid is None:
        raise ShowError(f"unknown effect {value!r} (Steady, Glimmer, Sparkle, Starry Night, Lightshow)")
    return eid


def theme_effect(theme, effect=None) -> tuple[int, int]:
    """Theme + effect with the app's rules: preset shows are Lightshow only, holidays offer effects 0-3."""
    tid = theme_id(theme)
    eid = effect_id(effect) if effect is not None else (4 if tid in c.PRESET_THEMES else 0)
    if tid in c.PRESET_THEMES:
        eid = 4
    elif tid in c.HOLIDAY_THEMES:
        eid = min(eid, 3)
    return tid, eid


def plan_light_on(st, mode: str, *, rgb=None, brightness: int | None = None,
                  effect: str | int | None = None) -> list[bytes]:
    """Frames for the light entity's turn_on.

    `brightness` is 0-100. `rgb` is the full-intensity hue, or None to keep the current one.
    Theme frames have no brightness byte; the hub keeps whatever a colour frame last stored.
    A brightness-only change (or brightness plus the same hue) while a theme is running
    therefore writes the new brightness with a colour frame and then sends the theme again,
    so the animation keeps going and the chosen brightness sticks. A different rgb leaves
    theme mode (the user picked a colour). HomeKit often sends brightness together with the
    current rgb, which must not knock the display out of the theme.
    """
    bodies = [p.body_power(True)]
    color_changed = rgb is not None or brightness is not None
    hue = tuple(int(v) for v in (rgb if rgb is not None else st.rgb))
    if color_changed:
        br = st.brightness if brightness is None else max(1, min(100, int(brightness)))
        bodies.append(p.body_color(hue, br))
    if effect is not None:
        bodies.append(p.body_theme(*theme_effect(effect, st.effect if st.effect <= 4 else 4)))
    elif mode == MODE_THEME and color_changed and (rgb is None or hue == tuple(st.rgb)):
        bodies.append(p.body_theme(*theme_effect(st.theme, st.effect if st.effect <= 4 else 4)))
    return bodies


def parse_rgb(value) -> tuple[int, int, int]:
    if isinstance(value, str):
        v = value.strip().lower()
        if v in COLOR_NAMES:
            return COLOR_NAMES[v]
        m = re.fullmatch(r"#?([0-9a-f]{6})", v)
        if m:
            h = m.group(1)
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        raise ShowError(f"unknown colour {value!r} (use [r, g, b], #rrggbb or a name)")
    if isinstance(value, (list, tuple)) and len(value) == 3:
        try:
            rgb = tuple(int(x) for x in value)
        except (TypeError, ValueError) as err:
            raise ShowError(f"bad colour {value!r}") from err
        if all(0 <= x <= 255 for x in rgb):
            return rgb  # type: ignore[return-value]
    raise ShowError(f"bad colour {value!r} (use [r, g, b] with 0-255 values)")


def song_id(value) -> int:
    """Song as shown in the app (1-12) or by name -> hub id 0-11."""
    if isinstance(value, bool):
        raise ShowError("song must be 1-12 or a song name")
    if isinstance(value, int) or (isinstance(value, str) and value.strip().isdigit()):
        n = int(value)
        if 1 <= n <= 12:
            return n - 1
        raise ShowError("song must be 1-12 (the numbers shown in the app)")
    name = str(value).strip().lower()
    for sid, label in c.SONGS.items():
        if label.lower() == name:
            return sid
    raise ShowError(f"unknown song {value!r}")


# ------------------------------------------------------------------ snapshot / restore
@dataclass
class Snapshot:
    on: bool
    mode: str
    theme: int
    effect: int
    rgb_scaled: tuple[int, int, int]
    brightness: int
    play_status: int
    play_index: int
    volume: int

    def as_dict(self) -> dict:
        return {"on": self.on, "mode": self.mode, "theme": self.theme, "effect": self.effect,
                "rgb_scaled": list(self.rgb_scaled), "brightness": self.brightness,
                "play_status": self.play_status, "play_index": self.play_index, "volume": self.volume}


def take_snapshot(state, mode: str) -> Snapshot:
    return Snapshot(on=bool(state.on), mode=mode, theme=state.theme, effect=state.effect,
                    rgb_scaled=tuple(state.rgb_scaled), brightness=state.brightness,
                    play_status=state.play_status, play_index=state.play_index, volume=state.volume)


def mode_body(snap: Snapshot) -> bytes:
    if snap.mode == MODE_COLOR:
        return p.body_color_raw(snap.rgb_scaled, snap.brightness)
    return p.body_theme(snap.theme, snap.effect)


def restore_bodies(snap: Snapshot, current, current_mode: str, *, music: bool = True) -> list[bytes]:
    """Frames that bring the hub from `current` back to `snap`, in a safe order:
    music first, then the colour/theme frame (which also powers the lights on), power off last.
    Nothing is sent for parts that already match."""
    out: list[bytes] = []
    if music and current is not None:
        if current.volume != snap.volume:
            out.append(p.body_music_volume(snap.volume))
        playing_now = current.play_status in (1, 3)
        if snap.play_status in (1, 3):
            if not playing_now or current.play_index != snap.play_index:
                out.append(p.body_music_play(snap.play_index))   # restarts the song: the hub has no seek
        elif playing_now:
            out.append(p.body_music_pause())                     # no stop frame exists; pause = idle
    same_look = current is not None and current_mode == snap.mode and (
        (snap.mode == MODE_THEME and (current.theme, current.effect) == (snap.theme, snap.effect)) or
        (snap.mode == MODE_COLOR and tuple(current.rgb_scaled) == tuple(snap.rgb_scaled)
         and current.brightness == snap.brightness))
    if not same_look:
        if (snap.mode == MODE_THEME and current is not None and snap.rgb_scaled is not None
                and (tuple(current.rgb_scaled) != tuple(snap.rgb_scaled) or current.brightness != snap.brightness)):
            # A colour frame sent while a theme ran also replaced the hub's stored colour and brightness.
            # Put those back first (a brief flash of the old colour), then the theme on top.
            out.append(p.body_color_raw(snap.rgb_scaled, snap.brightness))
        out.append(mode_body(snap))
        if snap.on:
            pass               # theme/colour frames power the lights on by themselves
        else:
            out.append(p.body_power(False))
    elif current is not None and bool(current.on) != snap.on:
        out.append(p.body_power(snap.on))
    return out


def mode_of(body: bytes) -> str | None:
    if len(body) >= 4 and body[0] == p.OP_SET and body[3] == 0x02:
        return MODE_THEME
    if len(body) >= 4 and body[0] == p.OP_SET and body[3] == 0x03:
        return MODE_COLOR
    return None


def is_state_frame(body: bytes) -> bool:
    return bool(body) and body[0] != p.OP_KEEPALIVE


def is_power_off(body: bytes) -> bool:
    """True for the global off frame a6 09 00. On frames and other a6 queries are false."""
    return len(body) >= 3 and body[0] == p.OP_QUERY and body[1] == 0x09 and body[2] == 0


def clamp_power_off_repeats(n) -> int:
    try:
        n = int(n)
    except (TypeError, ValueError):
        n = POWER_OFF_REPEATS_DEFAULT
    return max(POWER_OFF_REPEATS_MIN, min(POWER_OFF_REPEATS_MAX, n))


async def send_power_off(h: "Held", repeats: int | None = None, gap: float | None = None) -> None:
    """Send a6 09 00 `repeats` times in this held session, `gap` seconds apart, with keepalives.

    The official app and the hub have no projector-specific off. The hub then sends one
    unacknowledged RF F5 00 packet per TCP off, so a missed radio shot leaves a projector on.
    Repeating the same normal control frame (not a danger-zone command) gives it more chances.
    Mid-flash and show-step offs stay as a single send(); this helper is for a real power-off.
    """
    n = clamp_power_off_repeats(h.queue.power_off_repeats if repeats is None else repeats)
    wait = (h.queue.power_off_gap if gap is None else max(0.0, float(gap)))
    off = p.body_power(False)
    for i in range(n):
        await h.send(off)
        if i < n - 1:
            await h.idle(wait)


async def deliver_bodies(h: "Held", bodies: list[bytes]) -> None:
    """Send command/restore bodies, expanding each off into the repeated power-off sequence.

    Consecutive a6 09 00 frames are collapsed into one sequence so a caller that already
    listed the off frame more than once does not send repeats * copies.
    """
    i = 0
    while i < len(bodies):
        if is_power_off(bodies[i]):
            await send_power_off(h)
            while i < len(bodies) and is_power_off(bodies[i]):
                i += 1
        else:
            await h.send(bodies[i])
            i += 1


# ------------------------------------------------------------------ held session
class Held:
    """One authenticated session that a show or flash keeps for itself."""

    def __init__(self, session, client, queue: "HubQueue", clock=None) -> None:
        self.s, self.client, self.queue = session, client, queue
        self.clock = clock or asyncio.get_running_loop().time
        self.last_state_tx = -1e9
        self.last_tx = self.clock()
        self.last_mode_frame: bytes | None = None
        self.frames = 0
        self.late = 0
        self.lights_on: bool | None = None

    async def send(self, body: bytes) -> None:
        wait = self.last_state_tx + FRAME_INTERVAL - self.clock()
        if wait > 0:
            await asyncio.sleep(wait)
        await self.s.send(body)
        now = self.clock()
        self.last_state_tx = self.last_tx = now
        self.frames += 1
        self.queue.track(body)
        if mode_of(body):
            self.last_mode_frame = body
            self.lights_on = True
        elif body[:2] == bytes([p.OP_QUERY, 0x09]):
            self.lights_on = bool(body[2])

    async def idle(self, seconds: float, stop: asyncio.Event | None = None) -> bool:
        """Wait `seconds` while keeping the session alive. Returns False if `stop` was set."""
        end = self.clock() + max(0.0, seconds)
        while True:
            if stop is not None and stop.is_set():
                return False
            now = self.clock()
            left = end - now
            if left <= 0:
                return True
            if (self.lights_on and self.last_mode_frame is not None
                    and now - self.last_state_tx >= REASSERT_SECONDS):
                await self.send(self.last_mode_frame)       # hubs have been seen to drift after minutes
                continue
            until_ka = self.last_tx + KEEPALIVE_IDLE - now
            if until_ka <= 0:
                await self.s.send(p.body_keepalive())
                self.last_tx = self.clock()
                continue
            chunk = min(left, until_ka, 0.2 if stop is not None else left)
            await self.s.drain(chunk)

    async def status(self):
        await self.s.drain(0.05)
        st = await self.client.async_session_status(self.s)
        self.last_tx = self.clock()
        return st


# ------------------------------------------------------------------ queue / show-state manager
class HubQueue:
    """The single serialised path for hub writes, plus ownership for held sessions."""

    def __init__(self, client, *, on_state: Callable[[Any], None] | None = None,
                 emit: Callable[[str, dict], None] | None = None) -> None:
        self.client = client
        self.on_state = on_state or (lambda st: None)
        self.emit = emit or (lambda kind, data: None)
        self.mode: str = MODE_THEME       # last look we sent; status cannot tell colour from theme
        self.mode_known = False
        self.owner: str | None = None
        self._gate = asyncio.Lock()       # held sessions and commands queue behind each other here
        self.show: "ShowRun | None" = None
        self.stats = {"commands": 0, "held_sessions": 0, "frames": 0, "show_runs": 0, "flashes": 0}
        self.waiting = 0                  # callers queued behind the gate (a bridge session yields to them)
        self.holiday_look: Callable[[], tuple[int, int]] | None = None   # theme/effect for holiday_theme steps
        self.power_off_repeats = POWER_OFF_REPEATS_DEFAULT
        self.power_off_gap = POWER_OFF_GAP

    @contextlib.asynccontextmanager
    async def _gated(self):
        self.waiting += 1
        try:
            await self._gate.acquire()
        finally:
            self.waiting -= 1
        try:
            yield
        finally:
            self._gate.release()

    def track(self, body: bytes) -> None:
        m = mode_of(body)
        if m:
            self.mode, self.mode_known = m, True
        self.stats["frames"] += 1

    @property
    def busy(self) -> bool:
        return self.owner is not None

    async def command(self, bodies: list[bytes], *, attempts: int = 3, permit=None, stop_show: bool = True):
        """A normal command. A running show is stopped first (without restore: the caller takes over).

        If the list includes a power-off frame, the offs are sent in one held session, repeated
        `power_off_repeats` times about `power_off_gap` seconds apart, with keepalives in the
        gaps so the hub is never left quiet. On frames are left as a single send. Connection
        failures retry the whole sequence (offs are idempotent); a dangerous permit still uses
        the short command path and is never retried by the client.
        """
        if stop_show and self.show is not None:
            await self.stop_show(restore=False, reason="manual_command")
        use_held_off = permit is None and any(is_power_off(b) for b in bodies)
        async with self._gated():
            if use_held_off:
                st = await self._command_with_power_off(bodies, attempts=attempts)
            else:
                st = await self.client.async_command(bodies, attempts=attempts, permit=permit)
                for b in bodies:
                    self.track(b)
            self.stats["commands"] += 1
        self.on_state(st)
        return st

    async def _command_with_power_off(self, bodies: list[bytes], *, attempts: int = 3):
        """One session: deliver bodies, expanding offs, then read status. Retry on connect failure."""
        last: Exception | None = None
        tries = max(1, int(attempts))
        for i in range(tries):
            try:
                async def run(s, client):
                    h = Held(s, client, self)
                    await deliver_bodies(h, bodies)
                    return await h.status()
                return await self.client.async_hold(run)
            except p.OOLError as err:
                last = err
                if i + 1 < tries and isinstance(err, p.OOLConnectionError):
                    await asyncio.sleep(1.0)
                    continue
                raise
        raise last or p.OOLConnectionError("failed")

    async def poll(self, attempts: int = 2):
        async with self._gated():
            return await self.client.async_get_state(attempts)

    async def exclusive(self, coro_fn):
        """Run coro_fn() (a client call that opens its own session, e.g. pairing) behind the gate."""
        if self.show is not None:
            await self.stop_show(restore=True, reason="exclusive_operation")
        async with self._gated():
            return await coro_fn()

    async def hold(self, owner: str, op: Callable[[Held], Awaitable[Any]]):
        async with self._gated():
            self.owner = owner
            self.stats["held_sessions"] += 1
            try:
                async def run(s, client):
                    return await op(Held(s, client, self))
                return await self.client.async_hold(run)
            finally:
                self.owner = None

    # shows ------------------------------------------------------------
    def start_show(self, show: "Show", *, playable=None, now_local=None, restore: bool | None = None) -> "ShowRun":
        if self.show is not None:
            raise ShowError(f"show {self.show.show.name!r} is already running")
        run = ShowRun(self, show, playable=playable, now_local=now_local,
                      restore=show.restore if restore is None else restore)
        self.show = run
        run.task = asyncio.ensure_future(run.main())
        self.stats["show_runs"] += 1
        return run

    async def stop_show(self, *, restore: bool = True, reason: str = "stopped") -> dict | None:
        run = self.show
        if run is None:
            return None
        run.request_stop(restore=restore, reason=reason)
        try:
            await asyncio.shield(run.task)
        except Exception:  # noqa: BLE001 - reported through run.result
            pass
        return run.result


# ------------------------------------------------------------------ flashes
@dataclass
class FlashSpec:
    rgb: tuple[int, int, int] | None = None
    theme: int | None = None
    effect: int | None = None
    brightness: int = 100
    count: int = 3
    on_seconds: float = 0.5
    off_seconds: float = 0.5
    off_mode: str = "dark"         # dark (colour black), power (lights off/on) or none
    restore: bool = True
    key: str | None = None
    coalesce_seconds: float = 5.0

    def validate(self) -> "FlashSpec":
        if (self.rgb is None) == (self.theme is None):
            if self.rgb is None:
                self.rgb = (255, 0, 0)
            else:
                raise ShowError("give either color or theme, not both")
        if not 1 <= int(self.count) <= 10:
            raise ShowError("count must be 1-10")
        if not 1 <= int(self.brightness) <= 100:
            raise ShowError("brightness must be 1-100")
        for v in (self.on_seconds, self.off_seconds):
            if not FRAME_INTERVAL <= float(v) <= 10:
                raise ShowError(f"on/off durations must be {FRAME_INTERVAL}-10 seconds")
        if self.off_mode not in ("dark", "power", "none"):
            raise ShowError("off_mode must be dark, power or none")
        total = self.count * self.on_seconds + (self.count - 1) * (self.off_seconds if self.off_mode != "none" else 0)
        if total > FLASH_MAX_TOTAL:
            raise ShowError(f"a flash may last at most {FLASH_MAX_TOTAL:.0f} seconds")
        if self.theme is not None:
            self.theme, self.effect = theme_effect(self.theme, self.effect)
        return self

    def on_body(self) -> bytes:
        if self.theme is not None:
            return p.body_theme(self.theme, self.effect)
        return p.body_color(self.rgb, self.brightness)

    def default_key(self) -> str:
        return f"theme:{self.theme}:{self.effect}" if self.theme is not None else f"rgb:{self.rgb}:{self.brightness}"


class FlashManager:
    """ool.flash: coalesces repeats, rate-limits, never stacks more than one waiting flash."""

    def __init__(self, queue: HubQueue, *, clock: Callable[[], float] = time.monotonic,
                 max_per_minute: int = FLASH_MAX_PER_MINUTE, max_age: float = FLASH_MAX_AGE) -> None:
        self.queue, self.clock = queue, clock
        self.max_per_minute, self.max_age = max_per_minute, max_age
        self._last: dict[str, float] = {}
        self._window: list[float] = []
        self._lock = asyncio.Lock()
        self._waiting = 0
        self.counts = {"flashed": 0, "coalesced": 0, "rate_limited": 0, "busy": 0,
                       "skipped_show_running": 0, "expired": 0, "failed": 0}

    def _result(self, kind: str, **extra) -> dict:
        self.counts[kind] = self.counts.get(kind, 0) + 1
        if kind != "flashed":
            self.queue.emit("flash_" + kind, extra)
        return {"result": kind, **extra}

    async def request(self, spec: FlashSpec) -> dict:
        spec.validate()
        now = self.clock()
        key = spec.key or spec.default_key()
        if self.queue.show is not None:
            return self._result("skipped_show_running", key=key, show=self.queue.show.show.name)
        last = self._last.get(key)
        if last is not None and now - last < spec.coalesce_seconds:
            return self._result("coalesced", key=key)
        self._window = [t for t in self._window if now - t < 60]
        if len(self._window) >= self.max_per_minute:
            return self._result("rate_limited", key=key)
        if self._lock.locked() and self._waiting >= 1:
            return self._result("busy", key=key)
        self._last[key] = now
        self._window.append(now)
        self._waiting += 1
        entered = False
        try:
            async with self._lock:
                self._waiting -= 1
                entered = True
                if self.clock() - now > self.max_age:
                    return self._result("expired", key=key)
                if self.queue.show is not None:
                    return self._result("skipped_show_running", key=key)
                try:
                    out = await self.queue.hold("flash", lambda h: self._run(h, spec))
                except p.OOLError as err:
                    self._result("failed", key=key, error=str(err))
                    raise
        finally:
            if not entered:
                self._waiting -= 1
        self.counts["flashed"] += 1
        self.queue.stats["flashes"] += 1
        self.queue.emit("flash", {"key": key, "count": spec.count})
        return {"result": "flashed", "key": key, **out}

    async def _run(self, h: Held, spec: FlashSpec) -> dict:
        before = await h.status()
        snap = take_snapshot(before, self.queue.mode)
        on = spec.on_body()
        for i in range(spec.count):
            if i == 0 or spec.off_mode != "power":
                await h.send(on)
            else:
                await h.send(p.body_power(True))
            await h.idle(spec.on_seconds)
            if i < spec.count - 1 and spec.off_mode != "none":
                await h.send(p.body_color((0, 0, 0), 1) if spec.off_mode == "dark" else p.body_power(False))
                await h.idle(spec.off_seconds)
        restored: list[str] = []
        if spec.restore:
            cur = await h.status()
            # The flash changed the stored look, so compare against "flash mode" rather than the real one.
            bodies = restore_bodies(snap, cur, MODE_THEME if spec.theme is not None else MODE_COLOR, music=False)
            await deliver_bodies(h, bodies)
            restored.extend(b.hex(" ") for b in bodies)
            self.queue.mode = snap.mode
        await h.idle(0.3)
        after = await h.status()
        self.queue.on_state(after)
        return {"frames": h.frames, "restored": bool(spec.restore), "snapshot": snap.as_dict()}


# ------------------------------------------------------------------ shows
ACTIONS = ("power", "theme", "color", "brightness", "play_song", "pause", "resume", "volume", "music_mode", "wait",
           "holiday_theme")
TIMING = ("at", "at_time", "delay")


@dataclass
class Step:
    action: str
    value: Any = None
    extra: dict = field(default_factory=dict)
    at: float | None = None
    at_time: tuple[int, int, int] | None = None
    delay: float = 0.0
    label: str | None = None


@dataclass
class Show:
    name: str
    steps: list[Step]
    description: str = ""
    restore: bool = True
    repeat: int = 1
    max_duration: float = DEFAULT_SHOW_SECONDS
    source: str = "service"
    frenzy: "Frenzy | None" = None      # set for Random Frenzy: the hops are generated live instead of listed as steps

    def songs(self) -> list[int]:
        return [s.value for s in self.steps if s.action == "play_song"]

    def estimated_seconds(self) -> float | None:
        if self.frenzy is not None or any(s.at_time for s in self.steps):
            return None
        t = 0.0
        for s in self.steps:
            if s.at is not None:
                t = max(t, s.at)
            t += s.delay
            if s.action == "wait":
                t += s.value
            else:
                t += FRAME_INTERVAL
        return round(t * self.repeat, 2)

    def summary(self, playable=None) -> dict:
        ok, reason = check_playable(self, playable)
        return {"name": self.name, "description": self.description, "source": self.source,
                "steps": len(self.steps), "repeat": self.repeat, "restore": self.restore,
                "estimated_seconds": self.estimated_seconds(),
                "uses_clock_times": any(s.at_time for s in self.steps),
                "songs": [sid + 1 for sid in self.songs()], "playable": ok, "reason": reason}


# ------------------------------------------------------------------ random frenzy
def frenzy_pool() -> list[tuple[int, int]]:
    """Every built-in theme + effect combination Random Frenzy may pick, all valid for the hub:
    the four preset shows (Lightshow only), Multichange and the two/three-colour combos and solid colours (all five effects),
    and the holiday themes (effects 0-3 only). Plain whites (themes 5-10) are left out: they look washed out in a frenzy."""
    out: list[tuple[int, int]] = []
    for tid in sorted(c.THEMES):
        if 5 <= tid <= 10:
            continue
        if tid in c.PRESET_THEMES:
            out.append((tid, 4))
        elif tid in c.HOLIDAY_THEMES:
            out.extend((tid, eid) for eid in range(4))
        else:
            out.extend((tid, eid) for eid in range(5))
    return out


def next_frenzy_combo(rng: random.Random, prev: tuple[int, int] | None,
                      pool: list[tuple[int, int]] | None = None) -> tuple[int, int]:
    """A random combo that is never the same as the previous one, and never even the same theme (so every hop is a visible change)."""
    pool = pool or frenzy_pool()
    choices = [x for x in pool if prev is None or (x != prev and x[0] != prev[0])]
    return rng.choice(choices)


def clamp_frenzy_interval(value) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = FRENZY_DEFAULT_INTERVAL
    return round(max(FRENZY_MIN_INTERVAL, min(FRENZY_MAX_INTERVAL, v)), 2)


class Frenzy:
    """Live settings and counters of a running Random Frenzy. `interval` is read before every hop, so the number entity
    changes the speed of a frenzy that is already running."""

    def __init__(self, interval: Callable[[], float] | float = FRENZY_DEFAULT_INTERVAL, seed: int | None = None,
                 pool: list[tuple[int, int]] | None = None) -> None:
        self._interval = interval
        self.rng = random.Random(seed)
        self.pool = list(pool) if pool is not None else frenzy_pool()
        self.hops = 0
        self.last: tuple[int, int] | None = None
        self.history: list[tuple[int, int]] = []     # kept short, for the tests and diagnostics

    def interval(self) -> float:
        return clamp_frenzy_interval(self._interval() if callable(self._interval) else self._interval)

    def pick(self) -> tuple[int, int]:
        combo = next_frenzy_combo(self.rng, self.last, self.pool)
        self.last = combo
        self.hops += 1
        self.history = (self.history + [combo])[-20:]
        return combo


def christmas_frenzy_pool() -> list[tuple[int, int]]:
    """Valid theme + effect combinations whose colours are Christmas (red, green, gold, warm white)."""
    out: list[tuple[int, int]] = []
    for tid in CHRISTMAS_FRENZY_THEMES:
        if tid in c.PRESET_THEMES:
            out.append((tid, 4))
        elif tid in c.HOLIDAY_THEMES:
            out.extend((tid, eid) for eid in range(4))
        else:
            out.extend((tid, eid) for eid in range(5))
    return out


def pool_for(kind: str | None) -> list[tuple[int, int]]:
    if kind in (None, "random"):
        return frenzy_pool()
    if kind == "christmas":
        return christmas_frenzy_pool()
    raise ShowError(f"unknown frenzy pool {kind!r} (use random or christmas)")


def frenzy_show(interval: Callable[[], float] | float = FRENZY_DEFAULT_INTERVAL, seed: int | None = None,
                *, name: str = FRENZY_NAME, pool: list[tuple[int, int]] | None = None,
                kind: str = "random") -> Show:
    combos = pool if pool is not None else pool_for(kind)
    if kind == "christmas" or name == CHRISTMAS_FRENZY_NAME:
        name = CHRISTMAS_FRENZY_NAME
        description = "Hops between random Christmas-coloured theme and effect combinations"
    else:
        name = FRENZY_NAME
        description = "Hops between random built-in theme and effect combinations"
    return Show(name=name, steps=[], description=description,
                restore=True, repeat=1, max_duration=FRENZY_MAX_SECONDS, source="frenzy",
                frenzy=Frenzy(interval, seed, pool=combos))


def christmas_frenzy_show(interval: Callable[[], float] | float = FRENZY_CHRISTMAS_DEFAULT_INTERVAL,
                          seed: int | None = None) -> Show:
    return frenzy_show(interval, seed, kind="christmas")


def _num(v, what: str, lo: float, hi: float) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError) as err:
        raise ShowError(f"{what} must be a number") from err
    if not lo <= f <= hi:
        raise ShowError(f"{what} must be {lo:g}-{hi:g}")
    return f


def _parse_clock(v) -> tuple[int, int, int]:
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s*", str(v))
    if not m:
        raise ShowError(f"at_time must be HH:MM or HH:MM:SS, got {v!r}")
    h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    if h > 23 or mi > 59 or s > 59:
        raise ShowError(f"bad at_time {v!r}")
    return h, mi, s


def parse_step(raw: dict, i: int) -> Step:
    if not isinstance(raw, dict):
        raise ShowError(f"step {i + 1}: must be a mapping")
    keys = set(raw)
    acts = [k for k in ACTIONS if k in keys]
    if "color" in acts and "brightness" in acts:
        acts.remove("brightness")          # brightness next to color is the colour's brightness
    if len(acts) != 1:
        raise ShowError(f"step {i + 1}: needs exactly one action ({', '.join(ACTIONS)}), got {sorted(keys)}")
    unknown = keys - set(ACTIONS) - set(TIMING) - {"effect", "label"} - ({"brightness"} if acts[0] == "color" else set())
    if unknown:
        raise ShowError(f"step {i + 1}: unknown keys {sorted(unknown)}")
    a = acts[0]
    st = Step(action=a, label=raw.get("label"))
    if "at" in raw:
        st.at = _num(raw["at"], f"step {i + 1}: at", 0, MAX_SHOW_SECONDS)
    if "at_time" in raw:
        st.at_time = _parse_clock(raw["at_time"])
    if st.at is not None and st.at_time is not None:
        raise ShowError(f"step {i + 1}: use at or at_time, not both")
    if "delay" in raw:
        st.delay = _num(raw["delay"], f"step {i + 1}: delay", 0, 3600)
    v = raw[a]
    try:
        if a == "power":
            if not isinstance(v, bool):
                raise ShowError("power must be true or false")
            st.value = v
        elif a == "theme":
            st.value = theme_effect(v, raw.get("effect"))
        elif a == "color":
            st.value = parse_rgb(v)
            st.extra["brightness"] = int(_num(raw.get("brightness", 100), "brightness", 1, 100))
        elif a == "brightness":
            st.value = int(_num(v, "brightness", 1, 100))
        elif a == "play_song":
            st.value = song_id(v)
        elif a in ("pause", "resume", "holiday_theme"):
            if v is not True:
                raise ShowError(f"{a} must be true")
            st.value = True
        elif a == "volume":
            st.value = int(_num(v, "volume", 0, 100))
        elif a == "music_mode":
            mv = str(v).strip().lower()
            if mv not in ("loop", "random"):
                raise ShowError("music_mode must be loop or random")
            st.value = 0 if mv == "loop" else 1
        elif a == "wait":
            st.value = _num(v, "wait", 0, 3600)
    except ShowError as err:
        msg = str(err)
        raise ShowError(msg if msg.startswith("step ") else f"step {i + 1}: {msg}") from None
    if "effect" in raw and a != "theme":
        raise ShowError(f"step {i + 1}: effect only goes with theme")
    return st


def parse_show(data: dict, *, name: str | None = None, source: str = "service") -> Show:
    if not isinstance(data, dict):
        raise ShowError("a show must be a mapping with steps")
    nm = str(data.get("name") or name or "").strip()
    if not nm:
        raise ShowError("a show needs a name")
    steps_raw = data.get("steps")
    if not isinstance(steps_raw, list) or not steps_raw:
        raise ShowError(f"show {nm!r}: steps must be a non-empty list")
    if len(steps_raw) > 500:
        raise ShowError(f"show {nm!r}: at most 500 steps")
    steps = [parse_step(s, i) for i, s in enumerate(steps_raw)]
    extra = set(data) - {"name", "description", "restore", "repeat", "max_duration", "steps"}
    if extra:
        raise ShowError(f"show {nm!r}: unknown keys {sorted(extra)}")
    repeat = int(_num(data.get("repeat", 1), "repeat", 1, 100))
    maxd = _num(data.get("max_duration", DEFAULT_SHOW_SECONDS), "max_duration", 1, MAX_SHOW_SECONDS)
    restore = data.get("restore", True)
    if not isinstance(restore, bool):
        raise ShowError("restore must be true or false")
    return Show(name=nm, steps=steps, description=str(data.get("description", "")), restore=restore,
                repeat=repeat, max_duration=maxd, source=source)


def check_playable(show: Show, playable) -> tuple[bool, str | None]:
    if playable is None:
        return True, None
    for sid in show.songs():
        ok, reason = playable(sid)
        if not ok:
            return False, f"song {sid + 1} ({c.SONGS.get(sid, '?')}): {reason}"
    return True, None


def load_show_files(dirs: list[tuple[Path, str]]) -> tuple[dict[str, Show], list[str]]:
    """Load *.yaml / *.yml / *.json shows. Later directories override earlier ones by show name."""
    shows: dict[str, Show] = {}
    errors: list[str] = []
    for d, source in dirs:
        if not d.is_dir():
            continue
        for f in sorted(d.iterdir()):
            if f.suffix.lower() not in (".yaml", ".yml", ".json"):
                continue
            try:
                text = f.read_text(encoding="utf-8")
                if f.suffix.lower() == ".json":
                    data = json.loads(text)
                else:
                    import yaml  # PyYAML ships with Home Assistant
                    data = yaml.safe_load(text)
                show = parse_show(data, name=f.stem, source=source)
                shows[show.name] = show
            except Exception as err:  # noqa: BLE001 - one bad file must not hide the others
                errors.append(f"{f.name}: {err}")
    return shows, errors


def resolve_at_time(hms: tuple[int, int, int], base: _dt.datetime, anchor: _dt.datetime) -> _dt.datetime:
    """Next HH:MM:SS at or after the later of (show start - 5 min) and the previous clock anchor."""
    cand = base.replace(hour=hms[0], minute=hms[1], second=hms[2], microsecond=0)
    floor = max(base - _dt.timedelta(minutes=5), anchor)
    while cand < floor:
        cand += _dt.timedelta(days=1)
    return cand


class ShowRun:
    def __init__(self, queue: HubQueue, show: Show, *, playable=None, now_local=None, restore: bool = True) -> None:
        self.queue, self.show, self.playable = queue, show, playable
        self.now_local = now_local or (lambda: _dt.datetime.now().astimezone())
        self.restore = restore
        self.task: asyncio.Future | None = None
        self._stop = asyncio.Event()
        self.stop_reason: str | None = None
        self.step_index = 0
        self.started_at: str | None = None
        self.result: dict | None = None
        self.frame_times: list[float] = []

    def request_stop(self, *, restore: bool = True, reason: str = "stopped") -> None:
        self.restore = self.restore and restore
        self.stop_reason = reason
        self._stop.set()

    async def main(self) -> None:
        q = self.queue
        snap: Snapshot | None = None
        mode_before = q.mode
        try:
            ok, reason = check_playable(self.show, self.playable)
            if not ok:
                raise ShowError(f"show {self.show.name!r} cannot play here: {reason}")
            q.emit("show_started", {"show": self.show.name})
            out = await q.hold(f"show:{self.show.name}", self._run)
            snap = out.pop("_snap", None)
            self.result = {"result": self.stop_reason or "finished", **out}
        except asyncio.CancelledError:
            self.result = {"result": "cancelled"}
            raise
        except Exception as err:  # noqa: BLE001
            self.result = {"result": "failed", "error": str(err)}
            _LOGGER.warning("OOL show %s failed: %s", self.show.name, err)
            snap = getattr(self, "_snap", None)
            if snap is not None and self.restore:
                try:   # restore in a fresh session (the session gap rules still apply)
                    await q.hold("restore", lambda h: self._restore(h, snap, mode_before))
                    self.result["restored"] = True
                except p.OOLError as err2:
                    self.result["restore_error"] = str(err2)
        finally:
            if q.show is self:
                q.show = None
            q.emit("show_" + ("failed" if (self.result or {}).get("result") == "failed" else "ended"),
                   {"show": self.show.name, **{k: v for k, v in (self.result or {}).items() if k != "snapshot"}})

    async def _restore(self, h: Held, snap: Snapshot, mode_before: str) -> None:
        cur = await h.status()
        await deliver_bodies(h, restore_bodies(snap, cur, self.queue.mode if self.queue.mode_known else mode_before))
        self.queue.mode = snap.mode
        await h.idle(0.3)
        self.queue.on_state(await h.status())

    async def _frenzy(self, h: Held, fz: "Frenzy", t0: float) -> bool:
        """Hop between random combos on an absolute schedule, in the one session we hold. h.send spaces state frames
        0.25 s apart and h.idle sends a keepalive every 0.7 s, so the session is never quiet. Returns True when stopped."""
        clock = h.clock
        next_at = clock()
        while True:
            if self._stop.is_set():
                return True
            if clock() - t0 > self.show.max_duration:
                self.stop_reason = self.stop_reason or "max_duration"
                return True
            if clock() - next_at > 1.0:
                next_at = clock()          # fell behind (slow hub or event loop): resume the beat, do not burst
            if not await h.idle(next_at - clock(), self._stop):
                return True
            await h.send(p.body_theme(*fz.pick()))
            self.frame_times.append(clock() - t0)
            if len(self.frame_times) > 2000:
                del self.frame_times[:1000]
            next_at += fz.interval()

    async def _run(self, h: Held) -> dict:
        loop_clock = h.clock
        before = await h.status()
        snap = take_snapshot(before, self.queue.mode)
        self._snap = snap
        self.started_at = self.now_local().isoformat()
        t0 = loop_clock()
        base_dt = self.now_local()
        anchor = base_dt - _dt.timedelta(minutes=5)
        rgb = before.rgb
        bright = before.brightness or 100
        stopped = False
        frenzy = self.show.frenzy
        if frenzy is not None:
            stopped = await self._frenzy(h, frenzy, t0)
        for rep in range(0 if frenzy is not None else self.show.repeat):
            t_rep = loop_clock() - t0
            for i, st in enumerate(self.show.steps):
                self.step_index = i
                # timing before the action
                target = None
                if st.at is not None:
                    target = t0 + t_rep + st.at
                elif st.at_time is not None:
                    when = resolve_at_time(st.at_time, base_dt, anchor)
                    anchor = when
                    target = loop_clock() + (when - self.now_local()).total_seconds()
                if target is not None:
                    if target - loop_clock() > self.show.max_duration - (loop_clock() - t0):
                        raise ShowError(f"step {i + 1} is beyond the show's max_duration")
                    if not await h.idle(target - loop_clock(), self._stop):
                        stopped = True
                        break
                    if loop_clock() - target > 0.5:
                        h.late += 1
                if st.delay and not await h.idle(st.delay, self._stop):
                    stopped = True
                    break
                if loop_clock() - t0 > self.show.max_duration:
                    self.stop_reason = self.stop_reason or "max_duration"
                    stopped = True
                    break
                if self._stop.is_set():
                    stopped = True
                    break
                a = st.action
                if a == "wait":
                    if not await h.idle(st.value, self._stop):
                        stopped = True
                        break
                    continue
                if a == "play_song" and self.playable is not None:
                    ok, reason = self.playable(st.value)
                    if not ok:
                        raise ShowError(f"song {st.value + 1}: {reason}")
                body = None
                if a == "power":
                    body = p.body_power(st.value)
                elif a == "theme":
                    body = p.body_theme(*st.value)
                elif a == "color":
                    rgb, bright = st.value, st.extra["brightness"]
                    body = p.body_color(rgb, bright)
                elif a == "brightness":
                    bright = st.value
                    body = p.body_color(rgb, bright)
                elif a == "play_song":
                    body = p.body_music_play(st.value)
                elif a == "pause":
                    body = p.body_music_pause()
                elif a == "resume":
                    body = p.body_music_resume()
                elif a == "volume":
                    body = p.body_music_volume(st.value)
                elif a == "music_mode":
                    body = p.body_music_mode(st.value)
                elif a == "holiday_theme":
                    look = self.queue.holiday_look() if self.queue.holiday_look else (0, 4)
                    body = p.body_theme(*look)
                await h.send(body)
                self.frame_times.append(loop_clock() - t0)
            if stopped:
                break
        out: dict = {"frames": h.frames, "late_steps": h.late, "seconds": round(loop_clock() - t0, 2),
                     "steps_done": self.step_index + 1}
        if frenzy is not None:
            out["hops"] = frenzy.hops
            out["steps_done"] = 0
        if self.restore:
            cur = await h.status()
            bodies = restore_bodies(snap, cur, self.queue.mode)
            await deliver_bodies(h, bodies)
            self.queue.mode = snap.mode
            out["restored"] = True
            out["restore_frames"] = len(bodies)
        await h.idle(0.3)
        self.queue.on_state(await h.status())
        out["_snap"] = snap
        out["snapshot"] = snap.as_dict()
        return out


# ------------------------------------------------------------------ sets (smart plugs)
_ENTITY_RE = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")


def parse_set_map(text: str | None) -> dict[str, str]:
    """'Front strings: switch.front_plug' lines (':' or '='). Empty text -> no sets."""
    out: dict[str, str] = {}
    for n, line in enumerate((text or "").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        sep = ":" if ":" in line else "=" if "=" in line else None
        if sep is None:
            raise ShowError(f"line {n}: use 'Set name: switch.entity_id'")
        name, ent = (x.strip() for x in line.split(sep, 1))
        if not name or not _ENTITY_RE.match(ent):
            raise ShowError(f"line {n}: {ent!r} is not an entity id")
        if name in out:
            raise ShowError(f"line {n}: set {name!r} appears twice")
        out[name] = ent
    return out


# ------------------------------------------------------------------ watchdog
class Watchdog:
    """Power-cycles the hub through a smart plug when its TCP port stops answering.

    Only connect-stage failures count (refused or timed-out TCP connect). A session that connects and
    is then dropped, for example because the phone app holds the hub, does not count."""

    def __init__(self, *, switch: Callable[[bool], Awaitable[None]] | None, enabled: bool = False,
                 threshold: int = 3, cooldown: float = 1800.0, off_seconds: float = 10.0, grace: float = 180.0,
                 emit: Callable[[str, dict], None] | None = None, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                 wall: Callable[[], str] | None = None) -> None:
        self.switch, self.enabled = switch, enabled
        self.threshold, self.cooldown, self.off_seconds, self.grace = threshold, cooldown, off_seconds, grace
        self.emit = emit or (lambda kind, data: None)
        self.clock, self.sleep = clock, sleep
        self.wall = wall or (lambda: _dt.datetime.now().astimezone().isoformat(timespec="seconds"))
        self.consecutive = 0
        self.cycles = 0
        self.last_cycle: str | None = None
        self.last_skip: str | None = None
        self._last_cycle_mono: float | None = None
        self._episode_reported = False
        self._cycling = False

    def as_dict(self) -> dict:
        return {"enabled": self.enabled, "power_switch_set": self.switch is not None,
                "threshold_polls": self.threshold, "consecutive_failures": self.consecutive,
                "power_cycles": self.cycles, "last_power_cycle": self.last_cycle, "last_skip_reason": self.last_skip,
                "cooldown_seconds": self.cooldown}

    def record_success(self) -> None:
        self.consecutive = 0
        self._episode_reported = False

    async def record_failure(self, stage: str) -> str | None:
        if stage != "connect":
            return None
        self.consecutive += 1
        if self.consecutive < self.threshold or self._cycling:
            return None
        now = self.clock()
        reason = None
        if not self.enabled:
            reason = "disabled"
        elif self.switch is None:
            reason = "no_power_switch"
        elif self._last_cycle_mono is not None and now - self._last_cycle_mono < max(self.cooldown, self.grace):
            reason = "cooldown"
        if reason:
            self.last_skip = reason
            if not self._episode_reported:
                self._episode_reported = True
                self.emit("watchdog_skipped", {"reason": reason, "consecutive_failures": self.consecutive})
            return reason
        self._cycling = True
        try:
            self.emit("watchdog_power_cycle", {"phase": "off", "consecutive_failures": self.consecutive})
            await self.switch(False)
            await self.sleep(self.off_seconds)
            await self.switch(True)
            self.cycles += 1
            self._last_cycle_mono = self.clock()
            self.last_cycle = self.wall()
            self.consecutive = 0
            self.emit("watchdog_power_cycle", {"phase": "on", "power_cycles": self.cycles})
            return "power_cycled"
        except Exception as err:  # noqa: BLE001 - a broken plug must not break polling
            self.last_skip = "switch_failed"
            self._last_cycle_mono = self.clock()        # still honour the cooldown
            self.emit("watchdog_skipped", {"reason": "switch_failed", "error": str(err)})
            _LOGGER.warning("OOL watchdog could not power-cycle the hub: %s", err)
            return "switch_failed"
        finally:
            self._cycling = False


# ------------------------------------------------------------------ hub health (repair when the hub stops serving)
class HubHealth:
    """Tells the user to power-cycle the hub when connects keep being refused (or accepted and never answered).

    The hub's TCP server can die while the hub still answers pings (found 2026-12-06: one idle connection plus a second client
    retrying locks it up; see docs/findings-log.md section 12). Nothing but a power cycle clears it. A poll that fails like that
    ("refused" or "silent", see OOLConnectionError.kind) counts; one that merely times out (hub off or off the network) does
    not, and any good session resets the count. After `threshold` such polls in a row `on_stuck()` is called once; when the hub
    answers again `on_ok()` is called once."""

    def __init__(self, *, threshold: int = 3, on_stuck: Callable[[], None] | None = None,
                 on_ok: Callable[[], None] | None = None) -> None:
        self.threshold = max(1, int(threshold))
        self.on_stuck = on_stuck or (lambda: None)
        self.on_ok = on_ok or (lambda: None)
        self.consecutive = 0
        self.stuck = False

    def record_failure(self, kind: str) -> None:
        if kind not in ("refused", "silent"):
            self.consecutive = 0         # timed out / dropped mid-session: not this problem
            return
        self.consecutive += 1
        if self.consecutive >= self.threshold and not self.stuck:
            self.stuck = True
            self.on_stuck()

    def record_success(self) -> None:
        self.consecutive = 0
        if self.stuck:
            self.stuck = False
            self.on_ok()

    def as_dict(self) -> dict:
        return {"refused_in_a_row": self.consecutive, "threshold": self.threshold, "repair_open": self.stuck}
