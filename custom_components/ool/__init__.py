"""Gemmy Orchestra of Lights (OOL) integration (local polling, connect-per-operation)."""
from __future__ import annotations

import logging
from time import monotonic  # NOT "import time": the package has a time.py platform that shadows it
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, Platform
import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_KEY, CONF_SHOW_ALL_SONGS, DANGER_UNLOCK_SECONDS, DEFAULT_PORT, DEVICE_REFRESH_MINUTES, DOMAIN, PASSWORD_MAX_LEN,
    PASSWORD_MIN_LEN, PLAY_STATUS, SCAN_INTERVAL_SECONDS, SERVICE_BIND_DEVICE, SERVICE_REFRESH_DEVICES,
    SERVICE_RESET_ALL_LIGHTS, SERVICE_SET_HUB_PASSWORD, SERVICE_START_PAIRING_SCAN, SERVICE_UNBIND_DEVICE,
    SERVICE_SCAN_AND_BIND_ALL, SERVICE_WIFI_JOIN, SONGS, WIFI_DEFAULT_AUTH,
    audio_devices, op2_song_blocked_message, song_display_name, songs_unlocked, visible_songs)
from .protocol import (
    DangerPermit, OOLBlockedFrame, OOLClient, OOLConnectionError, OOLDevices, OOLError, OOLState,
    body_playlist, classify_hub)

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.BUTTON, Platform.LIGHT, Platform.SELECT, Platform.MEDIA_PLAYER, Platform.SENSOR, Platform.SWITCH, Platform.TIME]
MAX_SOFT_FAILURES = 2  # keep last state through this many consecutive failed polls


class DangerZone:
    """The "Danger zone unlocked" state: off by default, in memory only, relocks after 2 minutes."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._until: float | None = None
        self._until_dt: datetime | None = None
        self._cancel = None
        self._listeners: list = []

    @property
    def unlocked(self) -> bool:
        return self._until is not None and monotonic() < self._until

    @property
    def relocks_at(self) -> datetime | None:
        return self._until_dt if self.unlocked else None

    @callback
    def add_listener(self, cb):
        self._listeners.append(cb)

        @callback
        def remove() -> None:
            if cb in self._listeners:
                self._listeners.remove(cb)
        return remove

    @callback
    def _notify(self) -> None:
        for cb in list(self._listeners):
            cb()

    @callback
    def unlock(self) -> None:
        self._clear_timer()
        self._until = monotonic() + DANGER_UNLOCK_SECONDS
        self._until_dt = dt_util.utcnow() + timedelta(seconds=DANGER_UNLOCK_SECONDS)
        self._cancel = async_call_later(self._hass, DANGER_UNLOCK_SECONDS, self._expired)
        _LOGGER.warning("OOL Danger zone UNLOCKED for %s seconds", DANGER_UNLOCK_SECONDS)
        self._notify()

    @callback
    def lock(self) -> None:
        was = self.unlocked
        self._clear_timer()
        self._until = self._until_dt = None
        if was:
            _LOGGER.info("OOL Danger zone locked")
        self._notify()

    @callback
    def _expired(self, _now) -> None:
        self._cancel = None
        self.lock()

    def _clear_timer(self) -> None:
        if self._cancel is not None:
            self._cancel()
            self._cancel = None

    @callback
    def permit(self, confirm) -> DangerPermit:
        """Return a permit, or raise before anything is sent."""
        if not self.unlocked:
            raise ServiceValidationError(
                "The Danger zone is locked. Turn on the 'Danger zone unlocked' switch first (it relocks after 2 minutes).")
        if confirm is not True:
            raise ServiceValidationError("This action needs confirm: true")
        return DangerPermit(self._until, True)


class OOLCoordinator(DataUpdateCoordinator[OOLState]):
    """Polls the hub; the connection is released after every poll/command so the phone app can use it."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: OOLClient) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry,
                         update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS))
        self.client = client
        self._failures = 0
        self.danger = DangerZone(hass)
        self.devices: OOLDevices | None = None
        self.devices_updated: datetime | None = None
        self.devices_error: str | None = None
        self._compat_event_key: int | None = None  # play_index already announced as silent-on-some

    def _emit_events(self, new: OOLState) -> None:
        """Fire ool_event when power or music status changes (also usable as triggers)."""
        old = self.data
        if old is not None:
            if old.on != new.on:
                self.hass.bus.async_fire("ool_event", {"type": "power", "on": new.on, "host": self.client.host})
            if old.play_status != new.play_status:
                self.hass.bus.async_fire("ool_event", {
                    "type": "music",
                    "status": PLAY_STATUS.get(new.play_status, str(new.play_status)),
                    "song_index": new.play_index,
                    "host": self.client.host,
                })
        self._maybe_compat_event(new)

    async def _async_update_data(self) -> OOLState:
        try:
            state = await self.client.async_get_state()
        except OOLConnectionError as err:
            self._failures += 1
            if self.data is not None and self._failures <= MAX_SOFT_FAILURES:
                _LOGGER.debug("OOL poll failed (%s), keeping previous state", err)
                return self.data
            raise UpdateFailed(str(err)) from err
        except OOLError as err:
            raise UpdateFailed(str(err)) from err
        self._failures = 0
        self._emit_events(state)
        return state

    async def async_refresh_devices(self, raise_on_error: bool = False) -> OOLDevices | None:
        """Read the paired-device list (a5 00 01, read-only). Polled rarely; also on demand."""
        try:
            res = await self.client.async_read_devices()
        except OOLError as err:
            self.devices_error = str(err)
            _LOGGER.debug("OOL device list failed: %s", err)
            self.async_update_listeners()
            if raise_on_error:
                raise HomeAssistantError(f"Could not read the device list: {err}") from err
            return None
        self.set_devices(res)
        return res

    @callback
    def set_devices(self, res: OOLDevices) -> None:
        self.devices = res
        self.devices_updated = dt_util.utcnow()
        self.devices_error = None
        self.async_update_listeners()
        if self.data is not None:
            self._maybe_compat_event(self.data)

    @property
    def show_all_songs(self) -> bool:
        return bool(self.config_entry.options.get(CONF_SHOW_ALL_SONGS, False))

    @property
    def hub_allows_op2_songs(self) -> bool:
        """2024-2025 / Op. 2 hubs (V2 firmware). 2023 and Tower hubs are capped at 6 songs."""
        return bool(self.hub_info.get("supports_op2_songs", True))

    @property
    def songs_unlocked(self) -> bool:
        """Songs 7-12 are offered when an Op. 2 speaker/projector is paired, or the override is on, and the hub is eligible."""
        return songs_unlocked(self.devices, self.show_all_songs, self.hub_allows_op2_songs)

    @property
    def visible_songs(self) -> dict[int, str]:
        return visible_songs(self.devices, self.show_all_songs, self.hub_allows_op2_songs)

    def song_name(self, sid: int) -> str | None:
        return song_display_name(sid, self.devices, self.show_all_songs, self.hub_allows_op2_songs)

    def require_playable_song(self, sid: int) -> None:
        """Raise if sid is not a song this hub should be asked to play."""
        if sid not in SONGS:
            raise ServiceValidationError(f"Unknown song id {sid}")
        if sid >= 6 and not self.songs_unlocked:
            raise ServiceValidationError(op2_song_blocked_message(hub_allows=self.hub_allows_op2_songs))

    @property
    def op2_audio_devices(self) -> list[dict]:
        return audio_devices(self.devices, "op2")

    @property
    def original6_audio_devices(self) -> list[dict]:
        return audio_devices(self.devices, "original6")

    def silent_devices(self, play_index: int | None = None, play_status: int | None = None) -> list[dict]:
        """Original-6 speakers/projectors that stay silent while a song 7-12 is playing or paused."""
        if self.data is None and play_index is None:
            return []
        idx = self.data.play_index if play_index is None else play_index
        status = self.data.play_status if play_status is None else play_status
        if idx < 6 or status not in (1, 2, 3):
            return []
        return self.original6_audio_devices

    def _maybe_compat_event(self, new) -> None:
        """Fire song_not_supported_on_some_speakers once per play of a song 7-12."""
        if new.play_status == 0 or new.play_index < 6:
            self._compat_event_key = None
            return
        if new.play_status not in (1, 3):
            return  # paused: keep the key so resume does not fire again
        silent = audio_devices(self.devices, "original6")
        if not silent:
            return  # device list may arrive later; leave the key unset
        if self._compat_event_key == new.play_index:
            return
        self._compat_event_key = new.play_index
        self.hass.bus.async_fire("ool_event", {
            "type": "song_not_supported_on_some_speakers",
            "song_index": new.play_index,
            "song_number": new.play_index + 1,
            "song": SONGS.get(new.play_index, f"Song {new.play_index + 1}"),
            "silent_devices": silent,
            "host": self.client.host,
        })

    @property
    def hub_info(self) -> dict:
        return classify_hub(self.client.version, self.client.radio_version)

    def playlist_frame(self, songs) -> bytes:
        """6-slot or 12-slot playlist body, following the official app's version gate."""
        return body_playlist(songs, self.client.version, self.client.radio_version)

    async def async_send(self, bodies: list[bytes]) -> None:
        """Send frame bodies in one session and publish the resulting hub state.

        Calls are serialised by the client's lock, and the client retries if the
        hub is busy (for example the phone app is holding the socket).
        """
        try:
            state = await self.client.async_command(bodies)
        except OOLError as err:
            raise HomeAssistantError(f"OOL hub command failed: {err}") from err
        self._failures = 0
        self._emit_events(state)
        self.async_set_updated_data(state)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    client = OOLClient(
        entry.data[CONF_HOST], entry.data[CONF_KEY], DEFAULT_PORT,
        tz=lambda: dt_util.get_default_time_zone())  # HA's configured zone, re-read each session (DST-safe)
    coordinator = OOLCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    async def _refresh_devices(_now=None) -> None:
        await coordinator.async_refresh_devices()

    entry.async_on_unload(async_call_later(hass, 20, _refresh_devices))
    entry.async_on_unload(async_track_time_interval(
        hass, _refresh_devices, timedelta(minutes=DEVICE_REFRESH_MINUTES)))
    entry.async_on_unload(coordinator.danger.lock)

    async def _options_updated(hass: HomeAssistant, updated: ConfigEntry) -> None:
        # Recompute source lists / playlist options without reconnecting.
        coord = getattr(updated, "runtime_data", None)
        if coord is not None:
            coord.async_update_listeners()

    entry.async_on_unload(entry.add_update_listener(_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_register_services(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        async_unregister_services(hass)
    return unload_ok


SERVICE_SET_TIMER = "set_timer"
SERVICE_SET_PLAYLIST = "set_playlist"
SERVICE_PLAY_SONG = "play_song"


def _coordinator(hass: HomeAssistant) -> OOLCoordinator:
    entries = hass.config_entries.async_entries(DOMAIN)
    if not entries or not getattr(entries[0], "runtime_data", None):
        raise ServiceValidationError("The Orchestra of Lights integration is not loaded")
    return entries[0].runtime_data


def _parse_hhmm(value, default: tuple[int, int]) -> tuple[int, int]:
    if value is None:
        return default
    if hasattr(value, "hour") and hasattr(value, "minute"):
        return int(value.hour), int(value.minute)
    text = str(value).strip()
    parts = text.split(":")
    if len(parts) < 2:
        raise ServiceValidationError("Times must be HH:MM (24-hour)")
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except ValueError as err:
        raise ServiceValidationError("Times must be HH:MM (24-hour)") from err
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ServiceValidationError("Times must be HH:MM (24-hour)")
    return hour, minute


async def _async_set_timer(call: ServiceCall) -> None:
    coordinator = _coordinator(call.hass)
    st = coordinator.data
    enable = call.data["enable"] if "enable" in call.data else st.timer_enabled
    start = _parse_hhmm(call.data.get("on_time"), st.timer_start)
    stop = _parse_hhmm(call.data.get("off_time"), st.timer_stop)
    from . import protocol as p
    await coordinator.async_send([p.body_timer(bool(enable), *start, *stop)])


async def _async_play_song(call: ServiceCall) -> None:
    """Play a built-in song. `song` is 1-12 as shown in the app, or a song name."""
    from . import protocol as p
    raw = call.data.get("song")
    sid = None
    if isinstance(raw, str) and not raw.strip().lstrip("-").isdigit():
        name = raw.strip().lower()
        for idx, label in SONGS.items():
            if label.lower() == name:
                sid = idx
                break
        if sid is None:
            raise ServiceValidationError(f"Unknown song name: {raw}")
    else:
        try:
            n = int(raw)
        except (TypeError, ValueError) as err:
            raise ServiceValidationError("song must be a number 1-12 or a song name") from err
        if not 1 <= n <= 12:
            raise ServiceValidationError("song must be 1-12 (the numbers shown in the app)")
        sid = n - 1
    coordinator = _coordinator(call.hass)
    coordinator.require_playable_song(sid)
    await coordinator.async_send([p.body_music_play(sid)])


def _as_song_list(raw):
    if isinstance(raw, str):
        raw = [part.strip() for part in raw.replace(";", ",").split(",") if part.strip()]
    return raw


async def _async_set_playlist(call: ServiceCall) -> None:
    """songs is a list of 1-12 (app song numbers). 0 is an empty slot. Length follows the hub (6 or 12)."""
    from . import protocol as p
    raw = _as_song_list(call.data.get("songs"))
    if not isinstance(raw, list):
        raise ServiceValidationError("songs must be a list of song numbers 1-12 (0 = empty)")
    ids: list[int] = []
    for item in raw:
        try:
            n = int(item)
        except (TypeError, ValueError) as err:
            raise ServiceValidationError("songs must be integers 0 or 1-12") from err
        if n == 0:
            ids.append(p.EMPTY_SLOT)
        elif 1 <= n <= 12:
            ids.append(n - 1)
        else:
            raise ServiceValidationError(f"song number {n} is not 0 or 1-12")
    coordinator = _coordinator(call.hass)
    slots = coordinator.hub_info["playlist_slots"]
    if len(ids) > slots:
        extra = ids[slots:]
        if any(s != p.EMPTY_SLOT for s in extra):
            raise ServiceValidationError(
                f"This hub firmware only supports a {slots}-slot playlist "
                "(the 12-slot command needs firmware newer than 5.7.2 and radio version 3 or higher)"
            )
        ids = ids[:slots]
    for sid in ids:
        if sid != p.EMPTY_SLOT:
            coordinator.require_playable_song(sid)
    await coordinator.async_send([coordinator.playlist_frame(ids)])


def _devices_response(res: OOLDevices | None) -> dict:
    if res is None:
        return {"devices": [], "paired": 0, "group": None}
    return {"group": res.group, "paired": len(res.bound), "devices": res.devices}


def _wrap(err: Exception) -> HomeAssistantError:
    """Turn protocol errors into HA errors. Messages never contain passwords or SSIDs."""
    return HomeAssistantError(str(err))


def _device_arg(raw) -> list[str]:
    if isinstance(raw, str):
        raw = [part for part in raw.replace(";", ",").split(",") if part.strip()]
    if not isinstance(raw, list) or not raw:
        raise ServiceValidationError("device must be one or more 12-character device keys")
    return [str(x).strip() for x in raw]


async def _async_refresh_devices(call: ServiceCall) -> dict:
    c = _coordinator(call.hass)
    res = await c.async_refresh_devices(raise_on_error=True)
    return _devices_response(res)


async def _async_start_pairing_scan(call: ServiceCall) -> dict:
    c = _coordinator(call.hass)
    permit = c.danger.permit(call.data.get("confirm"))
    try:
        res, bt_was_on = await c.client.async_scan(permit)
    except OOLError as err:
        raise _wrap(err) from err
    c.set_devices(res)
    if bt_was_on:   # the app turns Bluetooth audio off before scanning; reflect it right away
        await c.async_request_refresh()
    out = _devices_response(res)
    out["bluetooth_was_turned_off"] = bt_was_on
    return out


async def _async_bind_unbind(call: ServiceCall, bind: bool) -> dict:
    c = _coordinator(call.hass)
    permit = c.danger.permit(call.data.get("confirm"))
    keys = _device_arg(call.data.get("device"))
    group = call.data.get("group")
    try:
        res = await (c.client.async_bind if bind else c.client.async_unbind)(permit, keys, group)
    except ValueError as err:
        raise ServiceValidationError(str(err)) from err
    except OOLError as err:
        raise _wrap(err) from err
    c.set_devices(res)
    return _devices_response(res)


async def _async_bind(call: ServiceCall) -> dict:
    return await _async_bind_unbind(call, True)


async def _async_unbind(call: ServiceCall) -> dict:
    return await _async_bind_unbind(call, False)



async def _async_scan_and_bind_all(call: ServiceCall) -> dict:
    """Scan, then bind every unbound device the scan found, in list order (OnScanClicked + OnBinAllClicked2)."""
    c = _coordinator(call.hass)
    permit = c.danger.permit(call.data.get("confirm"))
    wait = call.data.get("timeout", 26)
    try:
        raw = await c.client.async_scan_and_bind_all(permit, wait)
    except OOLError as err:
        raise _wrap(err) from err
    res = raw["devices"]
    c.set_devices(res)
    if raw["bluetooth_was_on"]:
        await c.async_request_refresh()
    bound = raw["bound_keys"]
    scanned = raw["scanned"]
    out = {
        "found": len(scanned.devices),
        "unbound_found": sum(1 for d in scanned.devices if not d["bound"]),
        "bound": len(bound),
        "already_paired": raw["already_paired"],
        "bluetooth_was_turned_off": raw["bluetooth_was_on"],
        "paired_now": len(res.bound),
        "group": res.group,
        "devices": res.devices,
        "bound_keys": bound,
    }
    c.hass.bus.async_fire("ool_event", {
        "type": "scan_and_bind", "found": out["found"], "bound": out["bound"],
        "already_paired": out["already_paired"], "host": c.client.host,
    })
    return out


async def _async_reset_all(call: ServiceCall) -> dict:
    c = _coordinator(call.hass)
    permit = c.danger.permit(call.data.get("confirm"))
    try:
        res = await c.client.async_reset_all(permit)
    except OOLError as err:
        raise _wrap(err) from err
    finally:
        c.danger.lock()
    if res is not None:
        c.set_devices(res)
    await c.async_request_refresh()
    return _devices_response(res)


async def _async_set_password(call: ServiceCall) -> None:
    c = _coordinator(call.hass)
    permit = c.danger.permit(call.data.get("confirm"))
    new = call.data["new_password"]
    if not PASSWORD_MIN_LEN <= len(new) <= PASSWORD_MAX_LEN:
        raise ServiceValidationError(f"The hub password must be {PASSWORD_MIN_LEN}-{PASSWORD_MAX_LEN} characters")
    entry = c.config_entry
    try:
        await c.client.async_set_password(permit, new)
    except OOLError as err:
        raise _wrap(err) from err
    finally:
        # The client adopts the new key the moment the hub accepts it; persist it so a restart
        # does not lock Home Assistant out.
        if c.client.key != entry.data.get(CONF_KEY):
            c.hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_KEY: c.client.key})
        c.danger.lock()


async def _async_wifi_join(call: ServiceCall) -> dict:
    c = _coordinator(call.hass)
    permit = c.danger.permit(call.data.get("confirm"))
    try:
        ok = await c.client.async_wifi_join(
            permit, call.data["ssid"], call.data.get("password", ""), call.data.get("auth", WIFI_DEFAULT_AUTH))
    except ValueError as err:
        raise ServiceValidationError(str(err)) from err
    except OOLError as err:
        raise _wrap(err) from err
    finally:
        c.danger.lock()
    return {"joined": ok, "result": {True: "joined", False: "failed", None: "no_answer"}[ok]}


_CONFIRM = {vol.Optional("confirm", default=False): cv.boolean}
_SERVICES = {
    SERVICE_SET_TIMER: (_async_set_timer, vol.Schema({
        vol.Optional("enable"): cv.boolean, vol.Optional("on_time"): cv.string, vol.Optional("off_time"): cv.string}),
        SupportsResponse.NONE),
    SERVICE_SET_PLAYLIST: (_async_set_playlist, vol.Schema({vol.Required("songs"): vol.Any(list, cv.string)}),
        SupportsResponse.NONE),
    SERVICE_PLAY_SONG: (_async_play_song, vol.Schema({vol.Required("song"): vol.Any(cv.positive_int, cv.string)}),
        SupportsResponse.NONE),
    SERVICE_REFRESH_DEVICES: (_async_refresh_devices, vol.Schema({}), SupportsResponse.OPTIONAL),
    SERVICE_START_PAIRING_SCAN: (_async_start_pairing_scan, vol.Schema({**_CONFIRM}), SupportsResponse.OPTIONAL),
    SERVICE_SCAN_AND_BIND_ALL: (_async_scan_and_bind_all, vol.Schema({
        vol.Optional("timeout", default=26): vol.All(vol.Coerce(float), vol.Range(min=5, max=120)),
        **_CONFIRM}), SupportsResponse.OPTIONAL),
    SERVICE_BIND_DEVICE: (_async_bind, vol.Schema({
        vol.Required("device"): vol.Any(list, cv.string), vol.Optional("group"): vol.All(vol.Coerce(int), vol.Range(min=0, max=65535)),
        **_CONFIRM}), SupportsResponse.OPTIONAL),
    SERVICE_UNBIND_DEVICE: (_async_unbind, vol.Schema({
        vol.Required("device"): vol.Any(list, cv.string), vol.Optional("group"): vol.All(vol.Coerce(int), vol.Range(min=0, max=65535)),
        **_CONFIRM}), SupportsResponse.OPTIONAL),
    SERVICE_RESET_ALL_LIGHTS: (_async_reset_all, vol.Schema({**_CONFIRM}), SupportsResponse.OPTIONAL),
    SERVICE_SET_HUB_PASSWORD: (_async_set_password, vol.Schema({vol.Required("new_password"): cv.string, **_CONFIRM}),
        SupportsResponse.NONE),
    SERVICE_WIFI_JOIN: (_async_wifi_join, vol.Schema({
        vol.Required("ssid"): vol.All(cv.string, vol.Length(min=1, max=32)),
        vol.Optional("password", default=""): vol.All(cv.string, vol.Length(max=63)),
        vol.Optional("auth"): vol.All(vol.Coerce(int), vol.Range(min=0, max=255)), **_CONFIRM}), SupportsResponse.OPTIONAL),
}


def async_register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_SET_TIMER):
        return
    for name, (handler, schema, resp) in _SERVICES.items():
        hass.services.async_register(DOMAIN, name, handler, schema=schema, supports_response=resp)


def async_unregister_services(hass: HomeAssistant) -> None:
    if len(hass.config_entries.async_entries(DOMAIN)) <= 1:
        for svc in _SERVICES:
            if hass.services.has_service(DOMAIN, svc):
                hass.services.async_remove(DOMAIN, svc)
