from __future__ import annotations

import asyncio
from time import monotonic  # NOT "import time": the package has a time.py platform that shadows it
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import OOLEntity
from . import extras as ex
from . import protocol as p
from . import engine as eng
from .const import EMPTY_SLOT, PRESET_THEMES


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data
    sets = [OOLSetSwitch(c, name, target) for name, target in c.sets.items()]
    async_add_entities([OOLTimerSwitch(c), OOLBluetoothSwitch(c), OOLDangerZoneSwitch(c),
                       OOLShuffleSwitch(c), OOLMusicSyncSwitch(c),
                       OOLChristmasLightsSwitch(c), OOLChristmasMusicSwitch(c)] + sets)


class OOLTimerSwitch(OOLEntity, SwitchEntity):
    """Enables the hub's daily on/off schedule. Times come from the Timer on/off time entities."""

    _attr_name = "Timer"
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "timer")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.timer_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        st = self.coordinator.data
        await self.coordinator.async_send([p.body_timer(True, *st.timer_start, *st.timer_stop)])

    async def async_turn_off(self, **kwargs: Any) -> None:
        st = self.coordinator.data
        await self.coordinator.async_send([p.body_timer(False, *st.timer_start, *st.timer_stop)])


class OOLBluetoothSwitch(OOLEntity, SwitchEntity):
    """Bluetooth audio on/off (a6 0d 01|00, MyApp.t; status byte bt_on).

    The app keeps a local on/off flag and flips it per tap, but the frame on the wire is an explicit
    01 or 00, so this switch sends explicit values (never a blind toggle)."""

    _attr_name = "Bluetooth audio"
    _attr_icon = "mdi:bluetooth-audio"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "bluetooth")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.bt_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_send([p.body_bluetooth(True)])

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_send([p.body_bluetooth(False)])


class OOLDangerZoneSwitch(OOLEntity, SwitchEntity):
    """Unlocks the dangerous hub functions (scan/bind/unbind, reset all lights, hub password).

    Off by default and after every restart; relocks itself 2 minutes after being turned on."""

    _attr_name = "Danger zone unlocked"
    _attr_icon = "mdi:shield-alert-outline"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "danger_zone")

    @property
    def available(self) -> bool:
        return True   # local state only, so it can always be turned off

    @property
    def is_on(self) -> bool:
        return self.coordinator.danger.unlocked

    @property
    def extra_state_attributes(self) -> dict:
        at = self.coordinator.danger.relocks_at
        return {"relocks_at": at.isoformat() if at else None}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.danger.add_listener(self.async_write_ha_state))

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.coordinator.danger.unlock()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.coordinator.danger.lock()


class OOLSetSwitch(OOLEntity, SwitchEntity):
    """One light set on its own smart plug (Options > Sets). Mirrors and drives the plug entity.

    The hub cannot address sets one by one, so per-set on/off is done by switching the set's power."""

    _attr_icon = "mdi:power-socket"

    def __init__(self, coordinator, name: str, target: str) -> None:
        import re
        slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "set"
        super().__init__(coordinator, f"set_{slug}")
        self._attr_name = f"Set {name}"
        self._target = target

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def _changed(_event: Event[EventStateChangedData]) -> None:
            self.async_write_ha_state()
        self.async_on_remove(async_track_state_change_event(self.hass, [self._target], _changed))

    @property
    def available(self) -> bool:
        st = self.hass.states.get(self._target) if self.hass else None
        return st is not None and st.state not in ("unavailable", "unknown")

    @property
    def is_on(self) -> bool | None:
        st = self.hass.states.get(self._target) if self.hass else None
        return None if st is None else st.state == "on"

    @property
    def extra_state_attributes(self) -> dict:
        return {"plug_entity": self._target}

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.hass.services.async_call("homeassistant", "turn_on", {"entity_id": self._target}, blocking=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.hass.services.async_call("homeassistant", "turn_off", {"entity_id": self._target}, blocking=True)


class OOLShuffleSwitch(OOLEntity, SwitchEntity):
    """Random (on) or Loop (off) for the hub playlist. A simple HomeKit switch instead of the Music mode select."""

    _attr_name = "Shuffle"
    _attr_icon = "mdi:shuffle-variant"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "shuffle")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.play_mode == 1

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_send([p.body_music_mode(1)])

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_send([p.body_music_mode(0)])


class OOLMusicSyncSwitch(OOLEntity, SwitchEntity, RestoreEntity):
    """Pulse the Hue / WLED lights from the options at the playing song's (estimated) tempo. Off by default."""

    _attr_name = "Sync other lights to music"
    _attr_icon = "mdi:music-circle-outline"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "music_sync")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state == "on":
            await self._set(True)

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.music_sync.enabled

    @property
    def extra_state_attributes(self) -> dict:
        ms = self.coordinator.music_sync
        return {"lights": len(ms.hue) + len(ms.wled), "pulsing": ms.running, "song_bpm_estimated":
                None if ms.song is None else ex.SONG_BPM_ESTIMATED.get(ms.song),
                "updates_sent": ms.calls, "last_error": ms.last_error,
                "note": "Tempo-matched from an estimated BPM table, not beat-locked. Does nothing with no lights set."}

    async def _set(self, on: bool) -> None:
        await self.coordinator.music_sync.set_enabled(on)
        self.coordinator._sync_key = None
        self.coordinator._sync_listener()
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)


class OOLChristmasLightsSwitch(OOLEntity, SwitchEntity):
    """HomeKit "Christmas Lights": the hub light's plain on/off as a switch.

    On sends the same frames as the light entity's plain turn_on; off sends the normal off frame (a6 09 00), repeated as the Off repeats option says."""

    _attr_name = "Christmas Lights"
    _attr_icon = "mdi:string-lights"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "christmas_lights")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.on

    async def async_turn_on(self, **kwargs: Any) -> None:
        # The hub can restart a song that was paused before the lights went off as soon as it is
        # powered on again. Remember whether music was playing, and if it was not, pause it again
        # when the hub brings it back (unless someone starts music on purpose meanwhile).
        c = self.coordinator
        was_on = c.data.on
        # A music start queued just before this switch (for example Christmas Music, then
        # Christmas Lights) has already set last_music_start, but the hub has not reported
        # playing yet. Count that recent start as deliberate. last_music_start is 0.0 until
        # the first start, and monotonic() can be under 15 soon after boot, so 0.0 is never
        # treated as recent.
        was_playing = c.data.play_status in PLAYING or music_started_recently(c)
        q = c.queue
        bodies = eng.plan_light_on(c.data, q.mode)
        # Snapshot before the send: async_send records a music start as soon as it is
        # queued, so a song started while this command waits for the hub must still
        # look newer than seq after the lights come on.
        seq = music_requests(c)
        await c.async_send(bodies)
        if was_on or was_playing:
            return
        if c.data.play_status in PLAYING:
            await self._pause_unwanted(seq)
        self.hass.async_create_background_task(self._watch_for_resume(seq), "ool_christmas_lights_music_watch")

    async def _pause_unwanted(self, seq: float) -> None:
        c = self.coordinator
        if music_requests(c) != seq or not c.data.on or c.data.play_status not in PLAYING:
            return
        await c.async_send([p.body_music_pause()])

    async def _watch_for_resume(self, seq: float) -> None:
        """Poll gently (every RESUME_WATCH_STEP s, for RESUME_WATCH_SECONDS s) and pause a song the hub restarted."""
        c = self.coordinator
        waited = 0.0
        while waited < RESUME_WATCH_SECONDS:
            await asyncio.sleep(RESUME_WATCH_STEP)
            waited += RESUME_WATCH_STEP
            if music_requests(c) != seq or not c.data.on:
                return
            if c.queue.busy or c.queue.show is not None:
                continue
            try:
                await c.async_request_refresh()
            except Exception:   # noqa: BLE001 - a failed poll is retried on the next step
                continue
            if c.data.play_status in PLAYING:
                await self._pause_unwanted(seq)
                return

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_send([p.body_power(False)])


PLAYING = (1, 3)               # play_status: 1 playing, 3 resumed (2 paused, 0 idle)
RESUME_WATCH_SECONDS = 12.0    # how long Christmas Lights watches for a song the hub restarts by itself
RESUME_WATCH_STEP = 3.0        # seconds between those status reads
MUSIC_START_GRACE = 15.0       # a music start this recent counts as deliberate when the lights turn on


def music_requests(coordinator) -> float:
    """Timestamp of the last music start the integration sent, so Christmas Lights does not pause it."""
    return getattr(coordinator, "last_music_start", 0.0)


def music_started_recently(coordinator) -> bool:
    """True when this integration queued a music start within MUSIC_START_GRACE seconds.

    The coordinator records that start with time.monotonic(), the same clock used here.
    0.0 means no start has been recorded yet.
    """
    started = music_requests(coordinator)
    return started > 0.0 and monotonic() - started < MUSIC_START_GRACE


CHRISTMAS_LIGHTSHOW = (0, 4)   # theme 0 "Christmas LightShow", effect 4 "Lightshow" (the app's preset)


class OOLChristmasMusicSwitch(OOLEntity, SwitchEntity):
    """HomeKit "Christmas Music": one on/off control for shuffled, looping music of every playable song.

    On: load the playlist with every song the paired speakers can play (if it is not already that set),
    set Random mode, start the Christmas LightShow if the lights are off or not running a show, and
    start playing. Off: pause (the hub has no stop frame; the app's stop is pause). Everything goes
    out in one hub session. Random is always set, so shuffle-all is the default."""

    _attr_name = "Christmas Music"
    _attr_icon = "mdi:music-note"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "christmas_music")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.play_status in (1, 3)   # 1 playing, 3 resumed

    def playable_song_ids(self) -> list[int]:
        """Songs 0-5, plus 6-11 only when an Operation 2 speaker is paired and no original-6 speaker is."""
        c = self.coordinator
        ids = list(range(6))
        if c.songs_unlocked and c.op2_audio_devices and not c.original6_audio_devices:
            ids += [sid for sid in range(6, 12)]
        slots = c.hub_info.get("playlist_slots", 6)
        return ids[:slots]

    @property
    def extra_state_attributes(self) -> dict:
        st = self.coordinator.data
        return {"playlist_song_numbers": [s + 1 for s in st.songs if s != EMPTY_SLOT],
                "music_mode": "Random" if st.play_mode == 1 else "Loop",
                "playable_song_numbers": [s + 1 for s in self.playable_song_ids()]}

    async def async_turn_on(self, **kwargs: Any) -> None:
        c = self.coordinator
        st = c.data
        wanted = self.playable_song_ids()
        bodies: list[bytes] = []
        loaded = {s for s in st.songs if s != EMPTY_SLOT}
        if loaded != set(wanted):
            bodies.append(c.playlist_frame(wanted))
        if st.play_mode != 1:
            bodies.append(p.body_music_mode(1))
        q = c.queue
        if not st.on:
            bodies += eng.plan_light_on(st, q.mode)
        in_color_mode = q.mode_known and q.mode == eng.MODE_COLOR
        if not st.on or in_color_mode or st.theme not in PRESET_THEMES:
            bodies.append(p.body_theme(*CHRISTMAS_LIGHTSHOW))
        if st.play_status not in (1, 3):
            sid = st.play_index if st.play_index in wanted else wanted[0]
            if st.play_status == 2 and sid == st.play_index:
                bodies.append(p.body_music_resume())
            else:
                bodies.append(p.body_music_play(sid))
        if bodies:
            await c.async_send(bodies)

    async def async_turn_off(self, **kwargs: Any) -> None:
        if self.coordinator.data.play_status in (1, 3):
            await self.coordinator.async_send([p.body_music_pause()])

