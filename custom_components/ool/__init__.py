"""Orchestra of Lights (OOL) integration, unofficial (local polling, connect-per-operation)."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from time import monotonic  # NOT "import time": the package has a time.py platform that shadows it
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, Platform
import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_HOMEKIT_SYNC,
    CONF_KEY, CONF_SHOW_ALL_SONGS, DANGER_UNLOCK_SECONDS, DEFAULT_PORT, DEVICE_REFRESH_MINUTES, DOMAIN, PASSWORD_MAX_LEN,
    PASSWORD_MIN_LEN, PLAY_STATUS, SCAN_INTERVAL_SECONDS, SERVICE_BIND_DEVICE, SERVICE_REFRESH_DEVICES,
    SERVICE_RESET_ALL_LIGHTS, SERVICE_SET_HUB_PASSWORD, SERVICE_START_PAIRING_SCAN, SERVICE_UNBIND_DEVICE,
    SERVICE_SCAN_AND_BIND_ALL, SERVICE_WIFI_JOIN, SONGS, WIFI_DEFAULT_AUTH,
    CONF_HUB_POWER_SWITCH, CONF_SETS, CONF_WATCHDOG_COOLDOWN, CONF_WATCHDOG_ENABLED, CONF_WATCHDOG_POLLS,
    CONF_POWER_OFF_REPEATS, DEFAULT_POWER_OFF_REPEATS, DEFAULT_WATCHDOG_COOLDOWN_MINUTES, DEFAULT_WATCHDOG_POLLS,
    SERVICE_FLASH, SERVICE_LIST_SHOWS, SERVICE_RUN_SHOW,
    SERVICE_STOP_SHOW, SHOWS_DIR, WATCHDOG_OFF_SECONDS,
    CONF_AUTO_HOLIDAY, CONF_BRIDGE_ENABLED, CONF_BRIDGE_PORT, CONF_BRIDGE_POWER, CONF_BRIDGE_PROTOCOL,
    CONF_BRIDGE_RESTORE, CONF_BRIDGE_START, CONF_BRIDGE_THEME, CONF_BRIDGE_UNIVERSE, CONF_HUE_LIGHTS,
    CONF_QUIET_END, CONF_QUIET_START, CONF_TEAM_COLORS, CONF_WLED_LIGHTS, SERVICE_APPLY_THEME,
    SERVICE_RUN_COUNTDOWN, SERVICE_RANDOM_FRENZY, SERVICE_CHRISTMAS_FRENZY, REFUSED_POLLS_BEFORE_REPAIR,
    audio_devices, op2_song_blocked_message, song_display_name, songs_unlocked, visible_songs)
from .protocol import (
    DangerPermit, OOLBlockedFrame, OOLClient, OOLConnectionError, OOLDevices, OOLError, OOLState,
    body_playlist, classify_hub)
from . import engine as eng
from . import extras as ex
from . import homekit_sync as hks

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.BUTTON, Platform.LIGHT, Platform.SELECT, Platform.MEDIA_PLAYER, Platform.NUMBER, Platform.SENSOR, Platform.SWITCH, Platform.TIME]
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
        # 0.4.0: every hub write goes through this queue (shows and flashes hold it exclusively)
        self.queue = eng.HubQueue(client, on_state=self._on_queue_state, emit=self.emit_event)
        self.apply_options()
        self.flashes = eng.FlashManager(self.queue)
        self.shows: dict[str, eng.Show] = {}
        self.show_errors: list[str] = []
        self.last_show_result: dict | None = None
        opts = entry.options
        power = opts.get(CONF_HUB_POWER_SWITCH) or None
        self.watchdog = eng.Watchdog(
            switch=self._power_switch_fn(power) if power else None,
            enabled=bool(opts.get(CONF_WATCHDOG_ENABLED, False)),
            threshold=int(opts.get(CONF_WATCHDOG_POLLS, DEFAULT_WATCHDOG_POLLS)),
            cooldown=60.0 * float(opts.get(CONF_WATCHDOG_COOLDOWN, DEFAULT_WATCHDOG_COOLDOWN_MINUTES)),
            off_seconds=WATCHDOG_OFF_SECONDS, emit=self.emit_event,
            wall=lambda: dt_util.now().isoformat(timespec="seconds"))
        self.hub_power_switch = power
        # 0.7.0: tell the user to power-cycle the hub when connects keep being refused while the host answers
        self.health = eng.HubHealth(threshold=REFUSED_POLLS_BEFORE_REPAIR, on_stuck=self._open_hub_repair,
                                    on_ok=self._close_hub_repair)
        self.frenzy_interval: float = eng.FRENZY_DEFAULT_INTERVAL   # Random Frenzy hop interval (seconds), set by the number entity
        self.sets: dict[str, str] = {}
        try:
            self.sets = eng.parse_set_map(opts.get(CONF_SETS))
        except eng.ShowError as err:
            _LOGGER.warning("OOL sets option ignored: %s", err)

        # 0.5.0: other lights, holidays, quiet hours, music sync, xLights/FPP bridge
        self.hue_lights: list[str] = list(opts.get(CONF_HUE_LIGHTS) or [])
        self.wled_lights: list[str] = list(opts.get(CONF_WLED_LIGHTS) or [])
        try:
            self.team_colors = ex.parse_team_colors(opts.get(CONF_TEAM_COLORS))
        except eng.ShowError as err:
            _LOGGER.warning("OOL team colours ignored: %s", err)
            self.team_colors = list(ex.DEFAULT_TEAM_COLORS)
        self.auto_holiday = bool(opts.get(CONF_AUTO_HOLIDAY, False))
        try:
            self.quiet_start = ex.parse_hhmm(opts.get(CONF_QUIET_START))
            self.quiet_end = ex.parse_hhmm(opts.get(CONF_QUIET_END))
        except eng.ShowError:
            self.quiet_start = self.quiet_end = None
        self.queue.holiday_look = self.holiday_look
        self.music_sync = ex.MusicSync(self._call_light, self.hue_lights, self.wled_lights,
                                       snapshot=self._snapshot_lights, restore=self._restore_lights)
        self._sync_key: tuple | None = None
        self.bridge: ex.Bridge | None = None
        self._bridge_transport = None
        self.bridge_error: str | None = None

    # ---- 0.5.0 helpers
    def today_holiday(self) -> str | None:
        return ex.holiday_for(dt_util.now().date())

    def holiday_look(self) -> tuple[int, int]:
        """Theme for `holiday_theme` show steps: today's holiday when Auto holiday is on, else Christmas LightShow."""
        key = self.today_holiday() if self.auto_holiday else None
        t = ex.THEMES.get(key) if key else None
        if t is not None and t.ool[0] == "theme":
            return eng.theme_effect(t.ool[1], t.ool[2])
        return (0, 4)

    def apply_options(self) -> None:
        """Apply options that can change without a reload (currently the power-off repeat count)."""
        opts = self.config_entry.options
        self.queue.power_off_repeats = eng.clamp_power_off_repeats(
            opts.get(CONF_POWER_OFF_REPEATS, DEFAULT_POWER_OFF_REPEATS))

    def quiet_now(self) -> bool:
        return ex.in_window(dt_util.now().time(), self.quiet_start, self.quiet_end)

    def _quiet_message(self) -> str:
        return (f"Quiet hours ({self.quiet_start.strftime('%H:%M')}-{self.quiet_end.strftime('%H:%M')}): "
                "music is not started now. Change Quiet hours in the integration options.")

    async def _call_light(self, domain: str, service: str, data: dict) -> None:
        await self.hass.services.async_call(domain, service, data, blocking=False)

    async def _snapshot_lights(self, entities: list[str]) -> None:
        if self.hass.services.has_service("scene", "create"):
            await self.hass.services.async_call(
                "scene", "create", {"scene_id": "ool_music_sync_restore", "snapshot_entities": entities}, blocking=True)

    async def _restore_lights(self) -> None:
        if self.hass.states.get("scene.ool_music_sync_restore") is not None:
            await self.hass.services.async_call(
                "scene", "turn_on", {"entity_id": "scene.ool_music_sync_restore"}, blocking=True)

    @callback
    def _sync_listener(self) -> None:
        st = self.data
        if st is None:
            return
        key = (st.play_status in (1, 3), st.play_index, self.music_sync.enabled)
        if key != self._sync_key:
            self._sync_key = key
            self.hass.async_create_task(self.music_sync.update(key[0], st.play_index))

    async def async_start_bridge(self) -> None:
        o = self.config_entry.options
        if not o.get(CONF_BRIDGE_ENABLED):
            return
        proto = o.get(CONF_BRIDGE_PROTOCOL, "ddp")
        cfg = ex.BridgeConfig(
            protocol=proto, port=int(o.get(CONF_BRIDGE_PORT) or (ex.E131_PORT if proto == "e131" else ex.DDP_PORT)),
            universe=int(o.get(CONF_BRIDGE_UNIVERSE, 1)), start_channel=int(o.get(CONF_BRIDGE_START, 1)),
            power_channel=int(o.get(CONF_BRIDGE_POWER, 0)), theme_channel=int(o.get(CONF_BRIDGE_THEME, 0)),
            restore=bool(o.get(CONF_BRIDGE_RESTORE, True)))
        self.bridge = ex.Bridge(self.queue, cfg)
        try:
            self._bridge_transport = await ex.start_listener(self.bridge)
            _LOGGER.info("OOL %s bridge listening on UDP %s", proto.upper(), cfg.port)
        except OSError as err:
            self.bridge_error = f"cannot listen on UDP {cfg.port}: {err}"
            _LOGGER.warning("OOL bridge: %s", self.bridge_error)

    async def async_stop_extras(self) -> None:
        if self._bridge_transport is not None:
            self._bridge_transport.close()
            self._bridge_transport = None
        if self.bridge is not None:
            await self.bridge.close()
        await self.music_sync.set_enabled(False)

    def _power_switch_fn(self, entity_id: str):
        async def _switch(on: bool) -> None:
            await self.hass.services.async_call(
                "homeassistant", "turn_on" if on else "turn_off", {"entity_id": entity_id}, blocking=True)
        return _switch

    @callback
    def emit_event(self, kind: str, data: dict) -> None:
        self.hass.bus.async_fire("ool_event", {"type": kind, **data, "host": self.client.host})
        self.async_update_listeners()

    @callback
    def _on_queue_state(self, state: OOLState) -> None:
        self._failures = 0
        self.watchdog.record_success()
        self.health.record_success()
        self._emit_events(state)
        self.async_set_updated_data(state)

    # ---- shows
    def show_dirs(self) -> list[tuple[Path, str]]:
        return [(Path(__file__).parent / "shows", "built-in"), (Path(self.hass.config.path(SHOWS_DIR)), "config")]

    async def async_load_shows(self) -> dict[str, eng.Show]:
        shows, errors = await self.hass.async_add_executor_job(eng.load_show_files, self.show_dirs())
        self.shows, self.show_errors = shows, errors
        for err in errors:
            _LOGGER.warning("OOL show file skipped: %s", err)
        self.async_update_listeners()
        return shows

    def song_playable(self, sid: int) -> tuple[bool, str | None]:
        if self.quiet_now():
            return False, self._quiet_message()
        try:
            self.require_playable_song(sid)
        except ServiceValidationError as err:
            return False, str(err)
        return True, None

    def start_show(self, show: eng.Show, restore: bool | None = None) -> eng.ShowRun:
        run = self.queue.start_show(show, playable=self.song_playable, now_local=dt_util.now, restore=restore)

        def _done(_fut) -> None:
            self.last_show_result = {"show": show.name, **(run.result or {})}
            self.last_show_result.pop("snapshot", None)
            self.async_update_listeners()
        run.task.add_done_callback(_done)
        self.async_update_listeners()
        return run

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
        if self.data is not None and (self.queue.busy or self.queue.show is not None):
            return self.data   # a show or flash holds the hub; it publishes state itself
        try:
            state = await self.queue.poll()
        except OOLConnectionError as err:
            self._failures += 1
            self.health.record_failure(getattr(err, "kind", "dropped"))
            self.hass.async_create_background_task(
                self.watchdog.record_failure(getattr(err, "stage", "session")), "ool_watchdog")
            if self.data is not None and self._failures <= MAX_SOFT_FAILURES:
                _LOGGER.debug("OOL poll failed (%s), keeping previous state", err)
                return self.data
            raise UpdateFailed(str(err)) from err
        except OOLError as err:
            raise UpdateFailed(str(err)) from err
        self._failures = 0
        self.watchdog.record_success()
        self.health.record_success()
        self._emit_events(state)
        return state

    # ---- 0.7.0: hub not serving (repair + notification)
    @property
    def _hub_issue_id(self) -> str:
        return f"hub_not_serving_{self.config_entry.entry_id}"

    @callback
    def _open_hub_repair(self) -> None:
        host = self.client.host
        ir.async_create_issue(self.hass, DOMAIN, self._hub_issue_id, is_fixable=False, severity=ir.IssueSeverity.ERROR,
                              translation_key="hub_not_serving", translation_placeholders={"host": host})
        from homeassistant.components import persistent_notification
        persistent_notification.async_create(
            self.hass,
            f"The Orchestra of Lights hub at {host} answers on the network, but its control port keeps refusing connections "
            "or never replies, so the lights cannot be controlled from Home Assistant. Close the Orchestra of Lights phone app, "
            "then unplug the hub, wait 10 seconds and plug it back in. This notice goes away by itself once the hub answers.",
            title="Orchestra of Lights hub needs a power cycle", notification_id=self._hub_issue_id)
        _LOGGER.warning("OOL hub %s refused or ignored %d polls in a row while the host answers: power-cycle the hub",
                        host, self.health.consecutive)
        self.emit_event("hub_not_serving", {"consecutive_failures": self.health.consecutive})

    @callback
    def _close_hub_repair(self) -> None:
        ir.async_delete_issue(self.hass, DOMAIN, self._hub_issue_id)
        from homeassistant.components import persistent_notification
        persistent_notification.async_dismiss(self.hass, self._hub_issue_id)
        self.emit_event("hub_serving_again", {})

    # ---- 0.7.0: Random Frenzy
    async def async_start_frenzy(self, interval: float | None = None, kind: str = "random") -> eng.ShowRun:
        """Start Random Frenzy or Christmas Frenzy (replacing any running show, whose earlier look is restored first)."""
        kind = kind or "random"
        if kind not in eng.FRENZY_POOLS:
            raise eng.ShowError(f"unknown frenzy pool {kind!r} (use random or christmas)")
        if interval is not None:
            self.frenzy_interval = eng.clamp_frenzy_interval(interval)
            self.async_update_listeners()
        elif kind == "christmas":
            # Christmas Frenzy defaults to the fastest clean hop; it still shares the number entity.
            self.frenzy_interval = eng.FRENZY_CHRISTMAS_DEFAULT_INTERVAL
            self.async_update_listeners()
        if self.queue.show is not None:
            await self.queue.stop_show(restore=True, reason="replaced")
        return self.start_show(eng.frenzy_show(lambda: self.frenzy_interval, kind=kind))

    @property
    def frenzy_running(self) -> bool:
        run = self.queue.show
        return run is not None and run.show.frenzy is not None

    @property
    def frenzy_source(self) -> str | None:
        """The OOL Shows input for the running frenzy, or None if no frenzy is running."""
        run = self.queue.show
        if run is None or run.show.frenzy is None:
            return None
        return run.show.name

    async def async_refresh_devices(self, raise_on_error: bool = False) -> OOLDevices | None:
        """Read the paired-device list (a5 00 01, read-only). Polled rarely; also on demand."""
        if self.queue.busy or self.queue.show is not None:
            if raise_on_error:
                raise HomeAssistantError("The hub is busy with a show or flash; try again when it ends")
            return None
        try:
            res = await self.queue.exclusive(self.client.async_read_devices)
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

        Goes through the shared HubQueue (one session at a time; the client enforces the
        session gaps and retries if the hub is busy). A running show is stopped first.
        """
        if self.quiet_now() and any(ex.is_music_start(b) for b in bodies):
            raise ServiceValidationError(self._quiet_message())
        try:
            await self.queue.command(bodies)   # stops a running show first; publishes state via _on_queue_state
        except OOLError as err:
            raise HomeAssistantError(f"OOL hub command failed: {err}") from err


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
    await coordinator.async_load_shows()
    entry.async_on_unload(coordinator.async_add_listener(coordinator._sync_listener))
    await coordinator.async_start_bridge()
    entry.async_on_unload(coordinator.async_stop_extras)   # HA awaits the returned coroutine

    async def _stop_show_on_unload() -> None:
        await coordinator.queue.stop_show(restore=True, reason="unload")
    entry.async_on_unload(_stop_show_on_unload)
    reload_keys = (CONF_HUB_POWER_SWITCH, CONF_SETS, CONF_WATCHDOG_ENABLED, CONF_WATCHDOG_POLLS, CONF_WATCHDOG_COOLDOWN,
                   CONF_HUE_LIGHTS, CONF_WLED_LIGHTS, CONF_TEAM_COLORS, CONF_AUTO_HOLIDAY, CONF_QUIET_START,
                   CONF_QUIET_END, CONF_BRIDGE_ENABLED, CONF_BRIDGE_PROTOCOL, CONF_BRIDGE_PORT, CONF_BRIDGE_UNIVERSE,
                   CONF_BRIDGE_START, CONF_BRIDGE_POWER, CONF_BRIDGE_THEME, CONF_BRIDGE_RESTORE)
    loaded_opts = {k: entry.options.get(k) for k in reload_keys}

    async def _options_updated(hass: HomeAssistant, updated: ConfigEntry) -> None:
        # Recompute source lists / playlist options without reconnecting.
        coord = getattr(updated, "runtime_data", None)
        if any(updated.options.get(k) != loaded_opts.get(k) for k in reload_keys):
            hass.config_entries.async_schedule_reload(updated.entry_id)   # sets / watchdog changed
            return
        if coord is not None:
            coord.apply_options()
            coord.async_update_listeners()
            if updated.options.get(CONF_HOMEKIT_SYNC) != loaded_opts.get("_hk"):
                loaded_opts["_hk"] = updated.options.get(CONF_HOMEKIT_SYNC)
                coord.homekit_sync_soon(2)

    loaded_opts["_hk"] = entry.options.get(CONF_HOMEKIT_SYNC)
    entry.async_on_unload(entry.add_update_listener(_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _setup_homekit_sync(hass, entry, coordinator)
    async_register_services(hass)
    return True


def _setup_homekit_sync(hass: HomeAssistant, entry: ConfigEntry, coordinator) -> None:
    """Option "Keep HomeKit bridge in sync": rewrite a UI HomeKit Bridge's include list on start-up and
    whenever entities change (debounced 15 s). Off when the option is empty."""
    from homeassistant.helpers.entity_registry import EVENT_ENTITY_REGISTRY_UPDATED
    from homeassistant.helpers.start import async_at_started

    pending: dict = {"cancel": None}
    coordinator.homekit_sync_status = None

    async def _run(_now=None) -> None:
        pending["cancel"] = None
        name = (entry.options.get(CONF_HOMEKIT_SYNC) or "").strip()
        if not name:
            coordinator.homekit_sync_status = None
            return
        try:
            st = await hks.async_sync(hass, entry.entry_id, name)
        except Exception as err:  # noqa: BLE001 - never break the integration over HomeKit
            st = {"bridge": name, "changed": False, "error": str(err)}
        if st.get("error"):
            _LOGGER.warning("OOL HomeKit sync: %s", st["error"])
        coordinator.homekit_sync_status = st

    @callback
    def soon(delay: float = 15) -> None:
        if pending["cancel"]:
            pending["cancel"]()
        pending["cancel"] = async_call_later(hass, delay, _run)

    @callback
    def _registry_changed(event) -> None:
        # any entity added, removed or renamed may change the list; the sync is a no-op when nothing differs
        d = event.data
        if d.get("action") in ("create", "remove") or (d.get("action") == "update" and (
                "entity_id" in (d.get("changes") or {}) or "name" in (d.get("changes") or {}))):
            soon()

    @callback
    def _started(_hass) -> None:
        soon(10)

    coordinator.homekit_sync_soon = soon
    entry.async_on_unload(hass.bus.async_listen(EVENT_ENTITY_REGISTRY_UPDATED, _registry_changed))
    entry.async_on_unload(async_at_started(hass, _started))

    @callback
    def _cancel() -> None:
        if pending["cancel"]:
            pending["cancel"]()
    entry.async_on_unload(_cancel)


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
        res, bt_was_on = await c.queue.exclusive(lambda: c.client.async_scan(permit))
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
        res = await c.queue.exclusive(lambda: (c.client.async_bind if bind else c.client.async_unbind)(permit, keys, group))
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
        raw = await c.queue.exclusive(lambda: c.client.async_scan_and_bind_all(permit, wait))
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
        res = await c.queue.exclusive(lambda: c.client.async_reset_all(permit))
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
        await c.queue.exclusive(lambda: c.client.async_set_password(permit, new))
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
        ok = await c.queue.exclusive(lambda: c.client.async_wifi_join(
            permit, call.data["ssid"], call.data.get("password", ""), call.data.get("auth", WIFI_DEFAULT_AUTH)))
    except ValueError as err:
        raise ServiceValidationError(str(err)) from err
    except OOLError as err:
        raise _wrap(err) from err
    finally:
        c.danger.lock()
    return {"joined": ok, "result": {True: "joined", False: "failed", None: "no_answer"}[ok]}


# ---------------------------------------------------------------- 0.4.0: flashes and shows
def _show_error(err: Exception) -> ServiceValidationError:
    return ServiceValidationError(str(err))


async def _async_flash(call: ServiceCall) -> dict:
    c = _coordinator(call.hass)
    d = call.data
    try:
        spec = eng.FlashSpec(
            rgb=eng.parse_rgb(d["color"]) if d.get("color") is not None else None,
            theme=d.get("theme"), effect=d.get("effect"),
            brightness=int(d.get("brightness", 100)), count=int(d.get("count", 3)),
            on_seconds=float(d.get("on_seconds", 0.5)), off_seconds=float(d.get("off_seconds", 0.5)),
            off_mode=d.get("off_mode", "dark"), restore=bool(d.get("restore", True)),
            key=d.get("key"), coalesce_seconds=float(d.get("coalesce_seconds", 5)))
        if spec.rgb is not None and spec.theme is not None:
            raise eng.ShowError("give either color or theme, not both")
        return await c.flashes.request(spec)
    except eng.ShowError as err:
        raise _show_error(err) from err
    except OOLError as err:
        raise _wrap(err) from err


async def _async_run_show(call: ServiceCall) -> dict:
    c = _coordinator(call.hass)
    d = call.data
    try:
        if d.get("definition") is not None:
            show = eng.parse_show(d["definition"], name=d.get("show") or "service show", source="service")
        else:
            name = d.get("show")
            if not name:
                raise eng.ShowError("give show (a name from ool.list_shows) or definition")
            shows = await c.async_load_shows()
            match = shows.get(name) or next((s for n, s in shows.items() if n.lower() == str(name).lower()), None)
            if match is None:
                raise eng.ShowError(f"no show named {name!r}; known: {', '.join(sorted(shows)) or 'none'}")
            show = match
        ok, reason = eng.check_playable(show, c.song_playable)
        if not ok:
            raise eng.ShowError(f"show {show.name!r} cannot play on this setup: {reason}")
        if c.queue.show is not None:
            await c.queue.stop_show(restore=True, reason="replaced")
        c.start_show(show, d.get("restore"))
    except eng.ShowError as err:
        raise _show_error(err) from err
    return {"started": show.name, **show.summary(c.song_playable)}


async def _async_random_frenzy(call: ServiceCall) -> dict:
    c = _coordinator(call.hass)
    interval = call.data.get("interval")
    kind = call.data.get("pool") or "random"
    try:
        run = await c.async_start_frenzy(interval, kind=kind)
    except eng.ShowError as err:
        raise _show_error(err) from err
    return {"started": run.show.name, "pool": kind, "interval": c.frenzy_interval, "max_seconds": run.show.max_duration}


async def _async_christmas_frenzy(call: ServiceCall) -> dict:
    c = _coordinator(call.hass)
    try:
        run = await c.async_start_frenzy(call.data.get("interval"), kind="christmas")
    except eng.ShowError as err:
        raise _show_error(err) from err
    return {"started": run.show.name, "pool": "christmas", "interval": c.frenzy_interval, "max_seconds": run.show.max_duration}


async def _async_stop_show(call: ServiceCall) -> dict:
    c = _coordinator(call.hass)
    if c.queue.show is None:
        return {"result": "no_show_running"}
    name = c.queue.show.show.name
    res = await c.queue.stop_show(restore=bool(call.data.get("restore", True)), reason="stopped")
    out = {"show": name, **(res or {})}
    out.pop("snapshot", None)
    return out


async def _async_list_shows(call: ServiceCall) -> dict:
    c = _coordinator(call.hass)
    shows = await c.async_load_shows()
    run = c.queue.show
    return {"shows": [s.summary(c.song_playable) for s in shows.values()],
            "running": run.show.name if run else None, "errors": c.show_errors,
            "shows_folder": c.hass.config.path(SHOWS_DIR)}


# ---------------------------------------------------------------- 0.5.0: themes and countdowns
async def _async_apply_theme(call: ServiceCall) -> dict:
    c = _coordinator(call.hass)
    d = call.data
    name = d.get("theme") or "today"
    try:
        if str(name).strip().lower() in ("today", "auto", "holiday"):
            key = c.today_holiday()
            if key is None:
                raise eng.ShowError("no holiday theme today; name a theme instead")
        else:
            key = ex.theme_key(name)
        t = ex.theme_def(key, c.team_colors)
    except eng.ShowError as err:
        raise _show_error(err) from err
    out: dict = {"theme": t.name, "key": key, "ool": None, "other_lights": 0}
    if d.get("include_ool", True):
        await c.async_send([ex.ool_body(t)])
        out["ool"] = list(t.ool)
    if d.get("include_other_lights", True) and (c.hue_lights or c.wled_lights):
        effects = {e: (call.hass.states.get(e).attributes.get("effect_list") or [])
                   for e in c.wled_lights if call.hass.states.get(e) is not None}
        plan = ex.plan_apply(t, c.hue_lights, c.wled_lights, effects,
                             brightness=round(int(d.get("brightness", 80)) * 255 / 100))
        for domain, service, data in plan:
            await call.hass.services.async_call(domain, service, data, blocking=False)
        out["other_lights"] = len(plan)
    return out


async def _async_run_countdown(call: ServiceCall) -> dict:
    c = _coordinator(call.hass)
    d = call.data
    target = d["target"]
    if isinstance(target, str):
        target = dt_util.parse_datetime(target)
        if target is None:
            raise ServiceValidationError("target must be a date and time, for example 2026-12-25 07:00:00")
    if target.tzinfo is None:
        target = target.replace(tzinfo=dt_util.get_default_time_zone())
    try:
        start = ex.look_step(d.get("theme"), d.get("effect"), d.get("color"))
        final = ex.look_step(d.get("final_theme", "Colour Frenzy"), d.get("final_effect"), d.get("final_color"))
        song = d.get("song")
        show_dict = ex.build_countdown(target, dt_util.now(), start=start, final=final,
                                       song=int(song) if song else None, hold=float(d.get("hold_seconds", 60)),
                                       name=d.get("name") or "Countdown")
        show = eng.parse_show(show_dict, source="countdown")
        ok, reason = eng.check_playable(show, c.song_playable)
        if not ok:
            raise eng.ShowError(f"countdown cannot play: {reason}")
        if c.queue.show is not None:
            await c.queue.stop_show(restore=True, reason="replaced")
        c.start_show(show)
    except eng.ShowError as err:
        raise _show_error(err) from err
    return {"started": show.name, "target": target.isoformat(), "steps": len(show.steps)}


_CONFIRM = {vol.Optional("confirm", default=False): cv.boolean}
_SERVICES = {
    SERVICE_FLASH: (_async_flash, vol.Schema({
        vol.Optional("color"): vol.Any(cv.string, [vol.All(vol.Coerce(int), vol.Range(min=0, max=255))]),
        vol.Optional("theme"): vol.Any(cv.positive_int, cv.string),
        vol.Optional("effect"): vol.Any(cv.positive_int, cv.string),
        vol.Optional("brightness", default=100): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
        vol.Optional("count", default=3): vol.All(vol.Coerce(int), vol.Range(min=1, max=10)),
        vol.Optional("on_seconds", default=0.5): vol.All(vol.Coerce(float), vol.Range(min=0.25, max=10)),
        vol.Optional("off_seconds", default=0.5): vol.All(vol.Coerce(float), vol.Range(min=0.25, max=10)),
        vol.Optional("off_mode", default="dark"): vol.In(["dark", "power", "none"]),
        vol.Optional("restore", default=True): cv.boolean,
        vol.Optional("key"): cv.string,
        vol.Optional("coalesce_seconds", default=5): vol.All(vol.Coerce(float), vol.Range(min=0, max=3600)),
    }), SupportsResponse.OPTIONAL),
    SERVICE_RUN_SHOW: (_async_run_show, vol.Schema({
        vol.Optional("show"): cv.string, vol.Optional("definition"): dict, vol.Optional("restore"): cv.boolean}),
        SupportsResponse.OPTIONAL),
    SERVICE_RANDOM_FRENZY: (_async_random_frenzy, vol.Schema({
        vol.Optional("interval"): vol.All(vol.Coerce(float), vol.Range(min=eng.FRENZY_MIN_INTERVAL, max=eng.FRENZY_MAX_INTERVAL)),
        vol.Optional("pool", default="random"): vol.In(list(eng.FRENZY_POOLS))}),
        SupportsResponse.OPTIONAL),
    SERVICE_CHRISTMAS_FRENZY: (_async_christmas_frenzy, vol.Schema({
        vol.Optional("interval"): vol.All(vol.Coerce(float), vol.Range(min=eng.FRENZY_MIN_INTERVAL, max=eng.FRENZY_MAX_INTERVAL))}),
        SupportsResponse.OPTIONAL),
    SERVICE_STOP_SHOW: (_async_stop_show, vol.Schema({vol.Optional("restore", default=True): cv.boolean}),
        SupportsResponse.OPTIONAL),
    SERVICE_LIST_SHOWS: (_async_list_shows, vol.Schema({}), SupportsResponse.ONLY),
    SERVICE_APPLY_THEME: (_async_apply_theme, vol.Schema({
        vol.Optional("theme"): cv.string,
        vol.Optional("include_ool", default=True): cv.boolean,
        vol.Optional("include_other_lights", default=True): cv.boolean,
        vol.Optional("brightness", default=80): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
    }), SupportsResponse.OPTIONAL),
    SERVICE_RUN_COUNTDOWN: (_async_run_countdown, vol.Schema({
        vol.Required("target"): vol.Any(cv.datetime, cv.string),
        vol.Optional("name"): cv.string,
        vol.Optional("theme"): vol.Any(cv.positive_int, cv.string),
        vol.Optional("effect"): vol.Any(cv.positive_int, cv.string),
        vol.Optional("color"): vol.Any(cv.string, [vol.All(vol.Coerce(int), vol.Range(min=0, max=255))]),
        vol.Optional("final_theme", default="Colour Frenzy"): vol.Any(cv.positive_int, cv.string),
        vol.Optional("final_effect"): vol.Any(cv.positive_int, cv.string),
        vol.Optional("final_color"): vol.Any(cv.string, [vol.All(vol.Coerce(int), vol.Range(min=0, max=255))]),
        vol.Optional("song"): vol.All(vol.Coerce(int), vol.Range(min=1, max=12)),
        vol.Optional("hold_seconds", default=60): vol.All(vol.Coerce(float), vol.Range(min=5, max=1800)),
    }), SupportsResponse.OPTIONAL),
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
