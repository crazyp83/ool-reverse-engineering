"""Async client for the Orchestra of Lights hub (TCP 8087, local, no TLS). Unofficial.

Reverse-engineered protocol. Frame = u16le(len(body)) + body.
The hub accepts ONE client at a time and drops idle clients after ~2 s, so every
operation opens a session, runs the handshake, does its work and closes again.

SAFETY: every outgoing frame goes through guard().
  * Firmware/OTA frames (a6 bb, a6 0b) and frames whose purpose is unknown (a6 08,
    a5 03, a1 00 ...) are ALWAYS refused. There is no unlock for them.
  * Dangerous frames (a6 0c reset all lights, a5 ff/01/02 scan/bind/unbind, a0 02 set
    password, a1 01 Wi-Fi join) are refused unless the caller holds a valid
    DangerPermit: the Danger zone switch must be on (it relocks itself) AND the call
    must be confirmed.
"""
from __future__ import annotations

import asyncio
import datetime
import logging
import struct
import time
from dataclasses import dataclass, field

_LOGGER = logging.getLogger(__name__)

OP_SET, OP_AUTH, OP_QUERY, OP_KEEPALIVE = 0xAA, 0xA0, 0xA6, 0xAF
OP_PAIR, OP_WIFI = 0xA5, 0xA1


class OOLError(Exception):
    """Base error."""


class OOLConnectionError(OOLError):
    """Hub unreachable, busy (another client holds the socket) or dropped us. `stage` is "connect" when the TCP connect itself was refused or timed out
    (the hub's port is not answering), otherwise "session".

    `kind` says what the failure looks like from the network side:
      "unreachable"  the connect timed out or there is no route: the hub (or the network) is off.
      "refused"      the host answered but the hub's control port refused or reset us, or accepted and hung up before
                     replying. The hub's TCP server has stopped; this is the state the idle-holder lock-up leaves it in
                     (docs/findings-log.md section 12). Only a power cycle clears it.
      "silent"       the connection was accepted but the hub never answered the handshake (another client holds the hub).
      "dropped"      the session was working and then ended."""

    def __init__(self, msg: str = "", stage: str = "session", kind: str = "dropped") -> None:
        super().__init__(msg)
        self.stage = stage
        self.kind = kind

    @property
    def hub_not_serving(self) -> bool:
        """The hub answers on the network but its control port does not (refused, or accepted and silent)."""
        return self.kind in ("refused", "silent")


class OOLAuthError(OOLError):
    """Hub rejected the key."""


class OOLBlockedFrame(OOLError):
    """A frame on the safety deny-list (or outside the allow-list) was refused."""


# ------------------------------------------------------------------ safety guard
class DangerPermit:
    """Proof that the Danger zone is unlocked and the caller confirmed the action."""

    def __init__(self, expires_at: float, confirmed: bool) -> None:
        self.expires_at = expires_at   # time.monotonic() deadline
        self.confirmed = confirmed

    @property
    def valid(self) -> bool:
        return bool(self.confirmed) and time.monotonic() < self.expires_at


# a6 sub-commands that are never sent. bb = start OTA (firmware update). 0b = the app's dead
# "ota.bin" template. 08 = unanswered probe the iPhone app sends on connect; purpose unknown.
_NEVER_A6 = {0x08, 0x0B, 0xBB}
_DANGER_A6 = {0x0C}                    # reset all lights (MyApp.o)
_SAFE_A6 = {0x01, 0x02, 0x09, 0x0A}    # status, version, power, rssi
_ALLOW_AA_SUB = {0xE1, 0x02, 0x03, 0x01, 0xE0, 0x05, 0x06}  # clock, theme, colour, music, timer, playlist 6/12
_MAX_DEV = 12
_SENSITIVE_OPS = (OP_AUTH, OP_WIFI)


def _need_permit(what: str, permit: "DangerPermit | None") -> None:
    if permit is None or not permit.valid:
        raise OOLBlockedFrame(f"{what} needs the Danger zone unlocked and the call confirmed")


def guard(body: bytes, permit: "DangerPermit | None" = None) -> None:
    """Raise OOLBlockedFrame unless `body` may be sent. Messages never contain Wi-Fi/password bytes."""
    if not body:
        raise OOLBlockedFrame("empty frame")
    op = body[0]
    sub = body[1] if len(body) > 1 else None

    if op == OP_QUERY:
        if sub in _NEVER_A6:
            raise OOLBlockedFrame(f"a6 {sub:02x} is permanently blocked (firmware update / unknown)")
        if sub in _DANGER_A6:
            if len(body) != 2:
                raise OOLBlockedFrame("reset-all-lights frame must be 2 bytes")
            _need_permit("Reset All Lights", permit)
            return
        if sub == 0x0D:   # Bluetooth audio on/off, explicit 01/00 (MyApp.t)
            if len(body) == 3 and body[2] in (0, 1):
                return
            raise OOLBlockedFrame("Bluetooth frame must be a6 0d 00|01")
        if sub in _SAFE_A6:
            return
    elif op == OP_PAIR:
        if body == bytes([OP_PAIR, 0x00, 0x01]):      # list devices (MyApp.g), read-only
            return
        if body == bytes([OP_PAIR, 0xFF]):            # RF scan (MyApp.q)
            _need_permit("RF pairing scan", permit)
            return
        if sub == 0x01:                               # bind: a5 01 N gh gl N 20 key*N
            n = body[2] if len(body) > 2 else 0
            if (1 <= n <= _MAX_DEV and len(body) == 7 + 6 * n and body[5] == n and body[6] == 0x20):
                _need_permit("Bind device", permit)
                return
            raise OOLBlockedFrame("malformed bind frame")
        if sub == 0x02:                               # unbind: a5 02 N gh gl key*N
            n = body[2] if len(body) > 2 else 0
            if 1 <= n <= _MAX_DEV and len(body) == 5 + 6 * n:
                _need_permit("Unbind device", permit)
                return
            raise OOLBlockedFrame("malformed unbind frame")
        raise OOLBlockedFrame("a5 frame is not allowed (rename group and others are never sent)")
    elif op == OP_AUTH:
        if sub in (0x00, 0x01):
            return
        if sub == 0x02:                               # set hub password: a0 02 01 pw (MyApp.A)
            pw = body[3:]
            if (len(body) >= 4 and body[2] == 0x01 and PASSWORD_MIN <= len(pw) <= PASSWORD_MAX
                    and all(0x21 <= c <= 0x7E for c in pw)):
                _need_permit("Set hub password", permit)
                return
            raise OOLBlockedFrame("malformed set-password frame")
    elif op == OP_WIFI:
        if sub == 0x01 and len(body) >= 5:            # a1 01 ssidLen passLen auth ssid pass (MyApp.c)
            sl, pl = body[2], body[3]
            if 1 <= sl <= 32 and pl <= 63 and len(body) == 5 + sl + pl:
                _need_permit("Wi-Fi join", permit)
                return
            raise OOLBlockedFrame("malformed Wi-Fi frame")
        raise OOLBlockedFrame("a1 frame is not allowed (only the join frame, and only unlocked)")
    elif op == OP_KEEPALIVE:
        return
    elif op == OP_SET:
        if len(body) >= 4 and body[1] == 0 and body[2] == 0 and body[3] in _ALLOW_AA_SUB:
            if body[3] == 0x01 and (len(body) < 6 or body[4] > 4):
                raise OOLBlockedFrame("unknown music sub-command")
            if body[3] == 0x05 and len(body) != 11:
                raise OOLBlockedFrame("6-slot playlist must be 11 bytes")
            if body[3] == 0x06 and len(body) != 17:
                raise OOLBlockedFrame("12-slot playlist must be 17 bytes")
            if body[3] == 0xE0 and len(body) != 11:
                raise OOLBlockedFrame("timer frame must be 11 bytes")
            return
    if op in _SENSITIVE_OPS:
        raise OOLBlockedFrame("frame not on the allow-list")
    raise OOLBlockedFrame(f"frame not on the allow-list: {body.hex(' ')}")


PASSWORD_MIN, PASSWORD_MAX = 6, 10
SCAN_LISTEN_SECONDS = 26.0  # HomeActivity message 35: g() at T2==97 (~97*260 ms); hub listens 20 s


def frame(body: bytes) -> bytes:
    return struct.pack("<H", len(body)) + body


def wire(body: bytes) -> bytes:
    """Bytes put on the socket for `body`.

    Identical to frame() except for the Wi-Fi join: the app (MyApp.c / BluetoothRevThread.a) writes a
    HARD-CODED length byte 19 (0x13), the value for its factory demo credentials ECHO / 7894561230,
    whatever the real SSID/password lengths are. We mirror the app byte for byte.

    EXPERIMENTAL: Wi-Fi join is unused by the Home Assistant integration. It has not been verified
    on a real hub; a bad join can take the hub off the network.
    """
    if body[:2] == bytes([OP_WIFI, 0x01]):
        return struct.pack("<H", 19) + body
    return frame(body)


def split_frames(buf: bytes) -> tuple[list[bytes], bytes]:
    out, o = [], 0
    while o + 2 <= len(buf):
        n = struct.unpack_from("<H", buf, o)[0]
        if o + 2 + n > len(buf):
            break
        out.append(buf[o + 2 : o + 2 + n])
        o += 2 + n
    return out, buf[o:]


# ------------------------------------------------------------------ frame bodies
def _local_now(now: datetime.datetime | None, tz) -> datetime.datetime:
    """Wall-clock time to send. `tz` is a tzinfo (or a callable returning one) such as Home Assistant's
    configured time zone; without it the process time zone is used. Resolved on every call, so a daylight
    saving change is picked up by the next session instead of staying at the offset of start-up."""
    if callable(tz):
        tz = tz()
    now = now or datetime.datetime.now(datetime.timezone.utc)
    if tz is not None:
        return now.astimezone(tz)
    return now if now.tzinfo is not None else now.astimezone()  # aware: keep its zone; naive: process zone


def tz_tail(now: datetime.datetime | None = None, tz=None) -> bytes:
    """sign (1 = west of UTC), whole hours, 0, 0. The hub only takes whole hours (the app rounds the
    same way), so a +5:30 zone is sent as +5."""
    now = _local_now(now, tz)
    off = now.utcoffset().total_seconds() / 3600
    return bytes([1 if off < 0 else 0, int(abs(off)), 0, 0])


def body_hello(now: datetime.datetime | None = None, tz=None) -> bytes:
    now = _local_now(now, tz)
    return bytes([OP_SET, 0, 0, 0xE1, now.hour, now.minute, now.second]) + tz_tail(now)


def body_auth_probe() -> bytes:
    return bytes([OP_AUTH, 0x00, 0x01])


def body_auth_key(key: str) -> bytes:
    return bytes([OP_AUTH, 0x01]) + key.encode("ascii")


def body_version() -> bytes:
    return bytes([OP_QUERY, 0x02])


def body_status() -> bytes:
    return bytes([OP_QUERY, 0x01])


def body_rssi() -> bytes:
    return bytes([OP_QUERY, 0x0A])


def body_devices() -> bytes:
    """MyApp.g(): read the hub's device table. Read-only."""
    return bytes([OP_PAIR, 0x00, 0x01])


def body_bluetooth(on: bool) -> bytes:
    """MyApp.t(): a6 0d 01|00. The wire frame is an explicit on/off, not a toggle."""
    return bytes([OP_QUERY, 0x0D, 1 if on else 0])


def body_scan() -> bytes:
    """MyApp.q(): a5 ff, active RF scan. DANGER ZONE."""
    return bytes([OP_PAIR, 0xFF])


def _device_keys(keys) -> list[bytes]:
    out = []
    for k in keys:
        s = str(k).strip().lower().replace(":", "")
        if len(s) != 12 or any(c not in "0123456789abcdef" for c in s):
            raise ValueError(f"device key {k!r} must be 12 hex characters")
        out.append(bytes.fromhex(s))
    if not 1 <= len(out) <= _MAX_DEV:
        raise ValueError(f"1-{_MAX_DEV} devices per frame")
    return out


def body_bind(group: int, keys) -> bytes:
    """MyApp.a(): a5 01 N group_hi group_lo N 0x20 key*N. DANGER ZONE."""
    ks = _device_keys(keys)
    g = int(group)
    if not 0 <= g <= 0xFFFF:
        raise ValueError("group must be 0-65535")
    n = len(ks)
    return bytes([OP_PAIR, 0x01, n, g >> 8, g & 0xFF, n, 0x20]) + b"".join(ks)


def body_unbind(group: int, keys) -> bytes:
    """MyApp.T(): a5 02 N group_hi group_lo key*N. DANGER ZONE."""
    ks = _device_keys(keys)
    g = int(group)
    if not 0 <= g <= 0xFFFF:
        raise ValueError("group must be 0-65535")
    return bytes([OP_PAIR, 0x02, len(ks), g >> 8, g & 0xFF]) + b"".join(ks)


def body_reset() -> bytes:
    """MyApp.o(): a6 0c, Reset All Lights. DANGER ZONE."""
    return bytes([OP_QUERY, 0x0C])


def body_set_password(pw: str) -> bytes:
    """MyApp.A(): a0 02 01 <ascii>. DANGER ZONE."""
    return bytes([OP_AUTH, 0x02, 0x01]) + pw.encode("ascii")


def body_wifi(ssid: str, password: str, auth: int) -> bytes:
    """MyApp.c(): a1 01 ssidLen passLen auth ssid pass. DANGER ZONE.

    EXPERIMENTAL and unused by Home Assistant. Wi-Fi join has not been verified on a real hub.
    """
    s, w = ssid.encode("utf-8"), password.encode("utf-8")
    return bytes([OP_WIFI, 0x01, len(s), len(w), int(auth) & 0xFF]) + s + w


def body_keepalive() -> bytes:
    return bytes([OP_KEEPALIVE, 0, 0, 0])


def body_power(on: bool) -> bytes:
    return bytes([OP_QUERY, 0x09, 1 if on else 0])


def body_theme(theme: int, effect: int) -> bytes:
    return bytes([OP_SET, 0, 0, 0x02, theme, effect, 0, 0, 0, 0, 0])


def scale_rgb(rgb, brightness: int) -> tuple[int, int, int]:
    return tuple(round(c * brightness / 100) for c in rgb)  # type: ignore[return-value]


def body_color(rgb, brightness: int) -> bytes:
    """RGB is the full-intensity hue; it is pre-scaled by brightness (0-100) as the app does."""
    brightness = max(0, min(100, int(brightness)))
    r, g, b = scale_rgb(rgb, brightness)
    return bytes([OP_SET, 0, 0, 0x03, r, g, b, 0, 0, 0, brightness])


def body_color_raw(rgb_scaled, brightness: int) -> bytes:
    """Colour frame with RGB already scaled, byte for byte as the hub reports it in status (used to restore)."""
    r, g, b = (max(0, min(255, int(c))) for c in rgb_scaled)
    return bytes([OP_SET, 0, 0, 0x03, r, g, b, 0, 0, 0, max(0, min(100, int(brightness)))])


def body_music_play(song: int) -> bytes:
    return bytes([OP_SET, 0, 0, 0x01, 0x01, song & 0xFF, 0, 0, 0, 0, 0])


def body_music_pause() -> bytes:
    return bytes([OP_SET, 0, 0, 0x01, 0x02, 0, 0, 0, 0, 0, 0])


def body_music_resume() -> bytes:
    """aa 00 00 01 03: the app sends this to continue after a pause (MyApp.d(), HomeActivity play button
    when its paused flag is set). It is RESUME, not stop; the app has no stop frame (stop = pause)."""
    return bytes([OP_SET, 0, 0, 0x01, 0x03, 0, 0, 0, 0, 0, 0])


def body_music_volume(v: int) -> bytes:
    v = max(0, min(100, int(v)))
    return bytes([OP_SET, 0, 0, 0x01, 0x04, v, v, 0, 0, 0, 0])


def body_music_mode(mode: int) -> bytes:
    return bytes([OP_SET, 0, 0, 0x01, 0x00, mode & 1, 0, 0, 0, 0, 0])


EMPTY_SLOT = 0xFF


def body_timer(enable: bool, start_h: int, start_m: int, stop_h: int, stop_m: int) -> bytes:
    """aa 00 00 e0 en sH sM eH eM 00 00  (MyApp.Q; status bytes 20-24)."""
    for value, lo, hi, name in (
        (start_h, 0, 23, "start hour"), (start_m, 0, 59, "start minute"),
        (stop_h, 0, 23, "stop hour"), (stop_m, 0, 59, "stop minute"),
    ):
        if not lo <= int(value) <= hi:
            raise ValueError(f"{name} must be {lo}-{hi}")
    return bytes([OP_SET, 0, 0, 0xE0, 1 if enable else 0, int(start_h), int(start_m), int(stop_h), int(stop_m), 0, 0])


def _playlist_slots(songs, length: int) -> list[int]:
    slots = list(songs)[:length] + [EMPTY_SLOT] * length
    slots = [int(s) for s in slots[:length]]
    for s in slots:
        if s != EMPTY_SLOT and not 0 <= s <= 11:
            raise ValueError(f"song id {s} is not 0-11 or 255 (empty)")
    return slots


def body_playlist6(songs) -> bytes:
    """aa 00 00 05 00 s1..s6. Does not change slots 7-12."""
    return bytes([OP_SET, 0, 0, 0x05, 0] + _playlist_slots(songs, 6))


def body_playlist12(songs) -> bytes:
    """aa 00 00 06 00 s1..s12. Empty slot = 0xFF.

    Send this only when supports_playlist12() is true: radio byte >= 3 and the
    version string sorts *after* "5.7.2" (the official app's rule). Firmware
    5.7.2 itself stays on the 6-slot frame.
    """
    return bytes([OP_SET, 0, 0, 0x06, 0] + _playlist_slots(songs, 12))


PLAYLIST12_VERSION_GATE = "5.7.2"


def supports_playlist12(version: str | None, radio_version: int | None) -> bool:
    """True when the official app would write the 12-slot playlist (`aa 06`).

    The app gate is: `24g_ver` (the fourth byte of the `a6 02` reply) >= 3
    AND `version.compareToIgnoreCase("5.7.2") > 0`. That is a lexical compare,
    so "5.7.2" itself is 6-slot, and a future "5.10.0" would also sort as 6-slot.
    """
    if radio_version is None or radio_version < 3:
        return False
    if not version:
        return False
    return version.casefold() > PLAYLIST12_VERSION_GATE.casefold()


def body_playlist(songs, version: str | None = None, radio_version: int | None = None) -> bytes:
    """Pick the 12-slot or 6-slot playlist frame using the official app's rule."""
    if supports_playlist12(version, radio_version):
        return body_playlist12(songs)
    return body_playlist6(songs)


def classify_hub(version: str | None, radio_version: int | None) -> dict:
    """Describe a hub from its `a6 02` version string and radio byte.

    Labels match the public hub-versions doc. Firmware-update opcodes listed
    here are informational; both `a6 0b` and `a6 bb` stay hard-blocked.
    """
    ver = version or ""
    radio = radio_version
    untested = False
    parts = _version_tuple(ver) if ver else (0,)
    if ver.startswith("3") or (ver and parts and parts[0] == 3):
        generation = "Tower (3.x, unsupported/untested)"
        generation_id = "tower"
        untested = True
        max_clients = None
        update_frame = "a6 0b"
    elif ver and parts >= (5, 7, 2):
        generation = "V2 (5.7.2+)"
        generation_id = "v2"
        max_clients = 1
        update_frame = "a6 bb"
    elif ver.startswith("5"):
        generation = "2023 (5.5–5.6)"
        generation_id = "2023"
        max_clients = 3
        update_frame = "a6 0b"
    else:
        generation = "Unknown" if not ver else f"Unknown ({ver})"
        generation_id = "unknown"
        untested = True
        max_clients = None
        update_frame = "a6 bb"
    if radio is not None and radio < 3:
        untested = True
    playlist12 = supports_playlist12(version, radio)
    # Official rule: songs 7-12 need a 2024-2025 or Op. 2 hub. That is the V2
    # firmware line (5.7.2+), independent of the tighter 12-slot playlist gate.
    supports_op2_songs = generation_id not in ("tower", "2023")
    return {
        "generation": generation,
        "generation_id": generation_id,
        "untested": untested,
        "playlist_slots": 12 if playlist12 else 6,
        "supports_playlist12": playlist12,
        "supports_op2_songs": supports_op2_songs,
        "max_tcp_clients": max_clients,
        "firmware_update_frame": update_frame,
        "radio_version": radio,
        "version": version,
    }


# ------------------------------------------------------------------ state
@dataclass
class OOLState:
    on: bool = False
    theme: int = 0
    effect: int = 4
    rgb_scaled: tuple[int, int, int] = (0, 0, 0)
    brightness: int = 100  # 0-100
    play_mode: int = 0
    play_status: int = 0
    play_index: int = 0
    volume: int = 0
    bt_on: bool = False
    songs: list[int] = field(default_factory=list)
    timer_enabled: bool = False
    timer_start: tuple[int, int] = (0, 0)  # hour, minute
    timer_stop: tuple[int, int] = (0, 0)
    version: str | None = None
    rssi: int | None = None

    @property
    def rgb(self) -> tuple[int, int, int]:
        """Full-intensity hue recovered from the pre-scaled RGB stored by the hub."""
        if self.brightness <= 0 or max(self.rgb_scaled) == 0:
            return (255, 255, 255)
        k = 100 / self.brightness
        return tuple(min(255, round(c * k)) for c in self.rgb_scaled)  # type: ignore[return-value]


def parse_status(body: bytes) -> OOLState | None:
    if len(body) != 41 or body[0] != OP_QUERY or body[1] != 0x01:
        return None
    return OOLState(
        play_mode=body[3], play_status=body[4], play_index=body[5], volume=body[6],
        songs=list(body[7:13]) + list(body[35:41]),
        theme=body[13], effect=body[14], rgb_scaled=tuple(body[15:18]),  # type: ignore[arg-type]
        timer_enabled=bool(body[18]),
        timer_start=(body[19], body[20]),
        timer_stop=(body[21], body[22]),
        brightness=body[32], on=bool(body[33]), bt_on=bool(body[34]),
    )


@dataclass
class OOLDevices:
    group: int = 0
    devices: list[dict] = field(default_factory=list)

    @property
    def bound(self) -> list[dict]:
        return [d for d in self.devices if d["bound"]]


def parse_device_list(body: bytes) -> OOLDevices | None:
    """a5 00 reply (MyApp.D0). Body layout (frame offsets minus the 2-byte length):
    a5 00 cntA cntB group_hi group_lo ?? ?? then (cntA+cntB) records of 8 bytes:
    key[6] (first 2 = product id, little endian), slot (0xff = unbound), pad."""
    try:
        from .const import PRODUCT_NAMES
    except ImportError:   # loaded as a plain module by the offline tests
        import importlib.util, pathlib
        spec = importlib.util.spec_from_file_location("ool_const", pathlib.Path(__file__).with_name("const.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        PRODUCT_NAMES = mod.PRODUCT_NAMES
    if len(body) < 8 or body[0] != OP_PAIR or body[1] != 0x00:
        return None
    n = body[2] + body[3]
    if len(body) < 8 + 8 * n:
        return None
    out = OOLDevices(group=(body[4] << 8) | body[5])
    for i in range(n):
        rec = body[8 + 8 * i : 16 + 8 * i]
        pid = rec[0] | (rec[1] << 8)
        slot = rec[6]
        out.devices.append({
            "key": rec[:6].hex(), "product_id": pid,
            "type": PRODUCT_NAMES.get(pid, f"Unknown ({pid})"),
            "slot": None if slot == 0xFF else slot, "bound": slot != 0xFF,
        })
    return out


# ------------------------------------------------------------------ session
SESSION_GAP = 1.0       # seconds the hub is left alone between sessions (a burst of reconnects wedged it)
FAILURE_GAP = 5.0       # ... and after a failed/refused/unanswered session (5 s, then 10 s, then 15 s while it keeps failing)
FAILURE_GAP_STEPS = 3   # the gap grows to FAILURE_GAP * FAILURE_GAP_STEPS
MAX_IDLE = 0.7          # a connected session never goes longer than this without sending a frame (the hub drops quiet clients at ~2 s;
                        # a client that sits idle next to a second client is what locked the hub up in the 2026-12-06 stress test)


class _Session:
    # monotonic time before which no new session to a host may open (shared by every session in the process)
    _not_before: dict[str, float] = {}
    # consecutive failed sessions per host (reset by a session that completes cleanly); drives the growing failure gap
    _fail_streak: dict[str, int] = {}

    def __init__(self, host: str, port: int, timeout: float) -> None:
        self.host, self.port, self.timeout = host, port, timeout
        self._r: asyncio.StreamReader | None = None
        self._w: asyncio.StreamWriter | None = None
        self._buf = b""
        self._frames: list[bytes] = []
        self._failed = False
        self._last_tx: float | None = None
        self._opened_failed = False
        self.got_reply = False  # the hub has sent us at least one byte on this connection
        self.max_idle = 0.0     # longest stretch this session went without sending (checked by the tests)

    @classmethod
    def failure_gap(cls, host: str) -> float:
        return FAILURE_GAP * max(1, min(FAILURE_GAP_STEPS, cls._fail_streak.get(host, 0)))

    @classmethod
    def note_failure(cls, host: str, loop_time: float) -> None:
        cls._fail_streak[host] = cls._fail_streak.get(host, 0) + 1
        cls._not_before[host] = max(cls._not_before.get(host, 0.0), loop_time + cls.failure_gap(host))

    async def open(self) -> None:
        loop = asyncio.get_running_loop()
        wait = self._not_before.get(self.host, 0.0) - loop.time()
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            self._r, self._w = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), self.timeout)
        except (OSError, asyncio.TimeoutError) as err:
            self._failed = True
            self.note_failure(self.host, loop.time())
            self._opened_failed = True
            kind = "refused" if isinstance(err, (ConnectionRefusedError, ConnectionResetError)) else "unreachable"
            raise OOLConnectionError(f"cannot connect to {self.host}:{self.port}: {err}", stage="connect", kind=kind) from err
        self._last_tx = loop.time()

    async def send(self, body: bytes, permit: DangerPermit | None = None) -> None:
        guard(body, permit)
        assert self._w
        loop = asyncio.get_running_loop()
        if self._last_tx is not None:
            self.max_idle = max(self.max_idle, loop.time() - self._last_tx)
        try:
            self._w.write(wire(body))
            self._last_tx = loop.time()
            await asyncio.wait_for(self._w.drain(), self.timeout)
        except (OSError, asyncio.TimeoutError) as err:
            self._failed = True
            raise OOLConnectionError(f"send failed: {err}", kind="dropped" if self.got_reply else "refused") from err

    async def _pump(self, timeout: float) -> bool:
        assert self._r
        try:
            data = await asyncio.wait_for(self._r.read(4096), timeout)
        except asyncio.TimeoutError:
            return False
        except OSError as err:
            self._failed = True
            raise OOLConnectionError(f"read failed: {err}", kind="dropped" if self.got_reply else "refused") from err
        if not data:
            self._failed = True
            raise OOLConnectionError("hub closed the connection", kind="dropped" if self.got_reply else "refused")
        self.got_reply = True
        fr, self._buf = split_frames(self._buf + data)
        self._frames += fr
        return True

    async def wait_for(self, pred, timeout: float) -> bytes | None:
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        while True:
            for i, f in enumerate(self._frames):
                if pred(f):
                    del self._frames[: i + 1]
                    return f
            left = end - loop.time()
            if left <= 0 or not await self._pump(left):
                return None

    async def drain(self, quiet: float = 0.15) -> None:
        while await self._pump(quiet):
            pass
        self._frames.clear()

    async def close(self) -> None:
        if self._w:
            self._w.close()
            try:
                await asyncio.wait_for(self._w.wait_closed(), 1)
            except (OSError, asyncio.TimeoutError):
                pass
        self._r = self._w = None
        loop = asyncio.get_running_loop()
        if self._failed:
            if not self._opened_failed:      # a failed connect already counted itself in open()
                self.note_failure(self.host, loop.time())
        else:
            self._fail_streak[self.host] = 0
            self._not_before[self.host] = max(self._not_before.get(self.host, 0.0), loop.time() + SESSION_GAP)



def _version_tuple(v: str | None) -> tuple[int, ...]:
    """Parse a hub version such as 5.8.3 for comparison with 5.6.3."""
    if not v:
        return (5, 8, 3)
    out: list[int] = []
    for part in v.split("."):
        try:
            out.append(int(part))
        except ValueError:
            out.append(0)
    return tuple(out) or (0,)


class OOLClient:
    """Connect-per-operation client; operations are serialised."""

    def __init__(self, host: str, key: str, port: int = 8087, timeout: float = 3.0, tz=None) -> None:
        self.host, self.key, self.port, self.timeout = host, key, port, timeout
        self.tz = tz  # tzinfo or callable -> tzinfo for the clock sent in the hello (None = process time zone)
        self._lock = asyncio.Lock()
        self.version: str | None = None
        self.radio_version: int | None = None
        self._untested_warned = False

    async def _handshake(self, s: _Session) -> None:
        await s.send(body_hello(tz=self.tz))
        await s.wait_for(lambda f: f[:1] == bytes([OP_SET]), 1.0)
        await s.send(body_auth_probe())
        await s.wait_for(lambda f: f[:1] == bytes([OP_AUTH]), 1.0)
        if not s.got_reply:
            # Connected, but two frames went unanswered for 2 s. A hub that is serving someone else (or whose TCP server is
            # stuck) behaves like this. Give up now, close cleanly and back off; never sit on the connection.
            raise OOLConnectionError("the hub accepted the connection but did not answer (another client may be holding it)",
                                     kind="silent")
        await s.send(body_auth_key(self.key))
        r = await s.wait_for(lambda f: f[:2] == bytes([OP_AUTH, 0x01]), 1.0)
        if r is not None and len(r) >= 3 and r[2] != 0x01:
            raise OOLAuthError("hub rejected the key")
        await s.send(body_version())
        v = await s.wait_for(lambda f: f[:2] == bytes([OP_QUERY, 0x02]), 1.0)
        if v is not None and len(v) >= 5:
            self.version = f"{v[2]}.{v[3]}.{v[4]}"
        if v is not None and len(v) >= 6:
            self.radio_version = v[5]
        self._maybe_warn_untested()

    async def _status(self, s: _Session) -> OOLState:
        await s.send(body_status())
        raw = await s.wait_for(lambda f: parse_status(f) is not None, 2.0)
        if raw is None:
            raise OOLConnectionError("no status reply from hub")
        st = parse_status(raw)
        assert st
        st.version = self.version
        st.radio_version = self.radio_version
        await s.send(body_rssi())
        r = await s.wait_for(lambda f: f[:2] == bytes([OP_QUERY, 0x0A]), 0.6)
        if r is not None and len(r) >= 3 and r[2] != 0xFF:
            st.rssi = -(256 - r[2]) if r[2] > 127 else -r[2]
        return st

    async def _run(self, bodies: list[bytes], attempts: int, permit: DangerPermit | None = None) -> OOLState:
        for b in bodies:
            guard(b, permit)  # fail before touching the network
        last: Exception | None = None
        async with self._lock:
            for i in range(attempts):
                s = _Session(self.host, self.port, self.timeout)
                try:
                    await s.open()
                    await self._handshake(s)
                    if bodies:
                        for b in bodies:
                            await s.send(b, permit)
                            await asyncio.sleep(0.1)
                        await asyncio.sleep(0.25)
                        await s.drain(0.1)
                    return await self._status(s)
                except OOLConnectionError as err:
                    last = err
                    s._failed = True
                    _LOGGER.debug("OOL attempt %s/%s failed: %s", i + 1, attempts, err)
                    if i + 1 < attempts:
                        await asyncio.sleep(1.0)
                finally:
                    await s.close()
        raise last or OOLConnectionError("failed")

    @property
    def hub_info(self) -> dict:
        return classify_hub(self.version, self.radio_version)

    def _maybe_warn_untested(self) -> None:
        info = self.hub_info
        if self._untested_warned or not info["untested"]:
            return
        self._untested_warned = True
        _LOGGER.warning(
            "OOL hub firmware %s (radio %s) is classified as %s and is untested. "
            "Tower hubs (firmware 3.x) and hubs whose radio version is below 3 may not "
            "speak the same local protocol. Playlist editing uses the 6-slot frame on this hub.",
            info["version"] or "unknown",
            info["radio_version"] if info["radio_version"] is not None else "unknown",
            info["generation"],
        )

    async def async_get_state(self, attempts: int = 2) -> OOLState:
        return await self._run([], attempts)

    async def async_command(self, bodies: list[bytes], attempts: int = 3, permit: DangerPermit | None = None) -> OOLState:
        if permit is not None:
            attempts = 1   # never auto-retry a dangerous command
        return await self._run(bodies, attempts, permit)

    # ---------------------------------------------------------------- session helpers
    async def _session_op(self, op, attempts: int = 1):
        """Run op(session) after the handshake, under the client lock."""
        last: Exception | None = None
        async with self._lock:
            for i in range(attempts):
                s = _Session(self.host, self.port, self.timeout)
                try:
                    await s.open()
                    await self._handshake(s)
                    return await op(s)
                except OOLConnectionError as err:
                    last = err
                    s._failed = True
                    _LOGGER.debug("OOL session attempt %s/%s failed: %s", i + 1, attempts, err)
                    if i + 1 < attempts:
                        await asyncio.sleep(1.0)
                finally:
                    await s.close()
        raise last or OOLConnectionError("failed")

    async def async_hold(self, op):
        """Hold ONE authenticated session for op(session, client) (shows and flashes). Never retried:
        a held sequence that fails is not replayed blindly."""
        return await self._session_op(lambda s: op(s, self), attempts=1)

    async def async_session_status(self, s: "_Session") -> "OOLState":
        return await self._status(s)

    @staticmethod
    async def _settle(s: _Session, seconds: float) -> None:
        """Wait while keeping the idle-dropping hub connection alive (af keepalive every 0.7 s)."""
        loop = asyncio.get_running_loop()
        end = loop.time() + seconds
        while True:
            left = end - loop.time()
            if left <= 0:
                break
            await s.drain(min(0.7, left))
            if end - loop.time() > 0.05:
                await s.send(body_keepalive())

    @staticmethod
    async def _read_devices(s: _Session, timeout: float = 3.0) -> OOLDevices:
        await s.send(body_devices())
        raw = await s.wait_for(lambda f: parse_device_list(f) is not None, timeout)
        if raw is None:
            raise OOLConnectionError("no device list from hub")
        res = parse_device_list(raw)
        assert res
        return res

    async def async_read_devices(self, attempts: int = 2) -> OOLDevices:
        """Read-only paired-device list (a5 00 01)."""
        return await self._session_op(self._read_devices, attempts)

    # ---------------------------------------------------------------- danger zone operations
    async def _scan_then_list(self, s: _Session, permit: DangerPermit | None, wait: float) -> tuple[OOLDevices, bool]:
        """OnScanClicked + E() + message 35: BT off if on, a5 ff, listen, then MyApp.g() (a5 00 01).

        The real hub does not push a device list when the scan finishes (firmware listen window
        is 20 s; the app requests the list at ~26 s). An unsolicited list is kept as a fallback
        if the explicit list request is unanswered.
        """
        wait = max(0.3, min(120.0, float(wait)))
        await s.send(body_status())
        raw = await s.wait_for(lambda f: parse_status(f) is not None, 2.0)
        st = parse_status(raw) if raw else None
        bt_was_on = bool(st and st.bt_on)
        if bt_was_on:
            await s.send(body_bluetooth(False))
            await asyncio.sleep(0.2)
        await s.drain(0.1)
        await s.send(body_scan(), permit)
        loop = asyncio.get_running_loop()
        end = loop.time() + wait
        early: OOLDevices | None = None
        while loop.time() < end:
            raw = await s.wait_for(lambda f: parse_device_list(f) is not None, 0.7)
            if raw is not None:
                early = parse_device_list(raw)
            else:
                await s.send(body_keepalive())
        try:
            return await self._read_devices(s), bt_was_on
        except OOLConnectionError:
            if early is not None:
                return early, bt_was_on
            raise OOLConnectionError("the scan did not return a device list in time")

    async def async_scan(self, permit: DangerPermit | None, wait: float = SCAN_LISTEN_SECONDS) -> tuple[OOLDevices, bool]:
        """Mirror HomeActivity.OnScanClicked: if Bluetooth audio is on turn it off, send a5 ff,
        listen (default 26 s), then request the list with a5 00 01. Returns (devices, bluetooth_was_on)."""
        guard(body_scan(), permit)

        async def op(s: _Session):
            return await self._scan_then_list(s, permit, wait)

        return await self._session_op(op, 1)

    async def _bind_or_unbind(self, permit, keys, group, bind: bool) -> OOLDevices:
        ks = [str(k).strip().lower().replace(":", "") for k in keys]
        body_probe = (body_bind if bind else body_unbind)(0 if group is None else group, ks)
        guard(body_probe, permit)

        async def op(s: _Session):
            before = await self._read_devices(s)          # the app lists first (MyApp.g)
            grp = before.group if group is None else int(group)
            by_key = {d["key"]: d for d in before.devices}
            for k in (bytes.fromhex(x).hex() for x in ks):
                d = by_key.get(k)
                if d is None:
                    raise OOLError(f"device {k} is not in the hub's list (run a scan first)")
                if bind and d["bound"]:
                    raise OOLError(f"device {k} is already paired")
                if not bind and not d["bound"]:
                    raise OOLError(f"device {k} is not paired")
            body = (body_bind if bind else body_unbind)(grp, ks)
            await s.send(body, permit)
            await self._settle(s, 1.6)                     # app waits 1600 ms on hub > 5.6.3
            return await self._read_devices(s)

        return await self._session_op(op, 1)

    async def async_bind(self, permit, keys, group=None) -> OOLDevices:
        return await self._bind_or_unbind(permit, keys, group, True)

    async def async_unbind(self, permit, keys, group=None) -> OOLDevices:
        return await self._bind_or_unbind(permit, keys, group, False)


    async def async_scan_and_bind_all(self, permit: DangerPermit | None, wait: float = SCAN_LISTEN_SECONDS) -> dict:
        """OnScanClicked then OnBinAllClicked2 (the post-reset 'find and bind' path).

        1. If Bluetooth audio is on, turn it off (the app does not turn it back on).
        2. Send a5 ff, listen (default 26 s, hub RF window is 20 s), then request a5 00 01.
        3. Collect unbound keys in list order. Already-paired devices are left alone.
        4. Firmware > 5.6.3: one a5 01 with every unbound key. Firmware <= 5.6.3 and
           at most 5 keys: bind the first, settle, then the rest (as the app's Y3 loop does).
        5. Settle 1.6 s and re-list (MyApp.g). Returns found/bound counts; no firmware or reset frames.
        """
        guard(body_scan(), permit)

        async def op(s: _Session):
            scanned, bt_was_on = await self._scan_then_list(s, permit, wait)
            unbound = [d["key"] for d in scanned.devices if not d["bound"]]
            already = len(scanned.bound)
            if not unbound:
                return {
                    "scanned": scanned, "devices": scanned, "bound_keys": [],
                    "bluetooth_was_on": bt_was_on, "already_paired": already,
                }
            # Guard the bind frame before sending it (firmware frames stay blocked).
            grp = scanned.group
            old = _version_tuple(self.version) <= (5, 6, 3) and len(unbound) <= 5
            if old:
                first, rest = unbound[:1], unbound[1:]
                await s.send(body_bind(grp, first), permit)
                await self._settle(s, 1.6)
                if rest:
                    await s.send(body_bind(grp, rest), permit)
                    await self._settle(s, 1.6)
            else:
                await s.send(body_bind(grp, unbound), permit)
                await self._settle(s, 1.6)
            after = await self._read_devices(s)
            return {
                "scanned": scanned, "devices": after, "bound_keys": list(unbound),
                "bluetooth_was_on": bt_was_on, "already_paired": already,
            }

        return await self._session_op(op, 1)

    async def async_reset_all(self, permit, settle: float = 4.0) -> OOLDevices | None:
        """Mirror MyApp.o(): a6 0c, wait for the hub, then list devices again (MyApp.g)."""
        guard(body_reset(), permit)

        async def op(s: _Session):
            await s.send(body_reset(), permit)
            await self._settle(s, settle)
            try:
                return await self._read_devices(s, 5.0)
            except OOLConnectionError:
                return None

        return await self._session_op(op, 1)

    async def _try_auth(self, key: str) -> bool:
        s = _Session(self.host, self.port, self.timeout)
        try:
            await s.open()
            await s.send(body_hello(tz=self.tz))
            await s.wait_for(lambda f: f[:1] == bytes([OP_SET]), 1.0)
            await s.send(body_auth_key(key))
            r = await s.wait_for(lambda f: f[:2] == bytes([OP_AUTH, 0x01]), 1.5)
            return bool(r is not None and len(r) >= 3 and r[2] == 0x01)
        except OOLConnectionError:
            return False
        finally:
            await s.close()

    async def async_set_password(self, permit, new_key: str) -> None:
        """a0 02 01 <pw>; expects a0 02 01. Verifies the new key really authenticates before the
        caller stores it. Updates self.key on success."""
        if not (PASSWORD_MIN <= len(new_key) <= PASSWORD_MAX and all(0x21 <= ord(c) <= 0x7E for c in new_key)):
            raise OOLError(f"password must be {PASSWORD_MIN}-{PASSWORD_MAX} printable ASCII characters")
        body = body_set_password(new_key)
        guard(body, permit)
        reply = None
        async with self._lock:
            s = _Session(self.host, self.port, self.timeout)
            try:
                await s.open()
                await self._handshake(s)
                await s.send(body, permit)
                reply = await s.wait_for(lambda f: f[:2] == bytes([OP_AUTH, 0x02]), 5.0)
            except OOLConnectionError:
                reply = None
            finally:
                await s.close()
            if reply is not None and len(reply) >= 3 and reply[2] != 0x01:
                raise OOLError("the hub refused the new password")
            await asyncio.sleep(0.3)
            if await self._try_auth(new_key):
                self.key = new_key
                return
            if await self._try_auth(self.key):
                raise OOLError("the hub did not change the password (the old one still works)")
            raise OOLError("could not confirm the new password; check the hub before retrying")

    async def async_wifi_join(self, permit, ssid: str, password: str, auth: int, wait: float = 15.0) -> bool | None:
        """EXPERIMENTAL and unused by the Home Assistant integration.

        Wi-Fi join (a1 01) has not been verified on a real hub. The default auth mode is inferred,
        and the length prefix is a fixed 19 matching the official app. A bad join can take the hub
        off the network. Do not call this from Home Assistant until it is verified on hardware.

        The hub answers a1 01 01 (joined) or a1 01 00 (failed). None = no answer
        (the hub often drops the link while it switches network)."""
        body = body_wifi(ssid, password, auth)
        guard(body, permit)

        async def op(s: _Session):
            await s.send(body, permit)
            loop = asyncio.get_running_loop()
            end = loop.time() + wait
            while loop.time() < end:
                r = await s.wait_for(lambda f: f[:2] == bytes([OP_WIFI, 0x01]), 0.7)
                if r is not None and len(r) >= 3:
                    return r[2] == 0x01
                await s.send(body_keepalive())
            return None

        try:
            return await self._session_op(op, 1)
        except OOLConnectionError:
            return None
