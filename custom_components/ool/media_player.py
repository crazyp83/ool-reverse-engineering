from __future__ import annotations

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass, MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OOLCoordinator
from .const import EMPTY_SLOT, SONGS, THEMES, UNAVAILABLE_OP2, op2_song_blocked_message
from .entity import OOLEntity
from . import extras as ex
from . import protocol as p
from . import shows as sh


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data
    async_add_entities([OOLSpeaker(c), OOLShowsPlayer(c)])


class OOLSpeaker(OOLEntity, MediaPlayerEntity):
    """The OOL speaker, driven through the hub (built-in songs 0-11)."""

    _attr_name = "Speaker"
    _attr_supported_features = (
        MediaPlayerEntityFeature.PLAY | MediaPlayerEntityFeature.PAUSE | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.VOLUME_SET | MediaPlayerEntityFeature.SELECT_SOURCE)

    def __init__(self, coordinator: OOLCoordinator) -> None:
        super().__init__(coordinator, "speaker")

    @property
    def source_list(self) -> list[str]:
        names = list(self.coordinator.visible_songs.values())
        # HA requires the current source to be in the list.
        src = self.source
        if src and src not in names:
            names.append(src)
        return names

    @property
    def state(self) -> MediaPlayerState:
        return {1: MediaPlayerState.PLAYING, 3: MediaPlayerState.PLAYING, 2: MediaPlayerState.PAUSED}.get(
            self.coordinator.data.play_status, MediaPlayerState.IDLE)

    @property
    def volume_level(self) -> float:
        return self.coordinator.data.volume / 100

    @property
    def source(self) -> str | None:
        return self.coordinator.song_name(self.coordinator.data.play_index)

    @property
    def media_title(self) -> str | None:
        return self.source if self.state != MediaPlayerState.IDLE else None

    @property
    def extra_state_attributes(self) -> dict:
        """playlist_song_numbers uses 1-12 as in the app; 0 means an empty slot."""
        songs = (self.coordinator.data.songs + [EMPTY_SLOT] * 12)[:12]
        names, numbers = [], []
        for sid in songs:
            if sid == EMPTY_SLOT:
                names.append(None)
                numbers.append(0)
            else:
                names.append(self.coordinator.song_name(sid) or f"Song {sid + 1}")
                numbers.append(sid + 1)
        unlocked = self.coordinator.songs_unlocked
        silent = self.coordinator.silent_devices()
        attrs = {
            "playlist": [n for n in names if n],
            "playlist_slots": names,
            "playlist_song_numbers": numbers,
            "op2_songs": "available" if unlocked else "hidden",
            "op2_audio_devices": self.coordinator.op2_audio_devices,
            "original6_audio_devices": self.coordinator.original6_audio_devices,
        }
        # Keep source_list names short for HomeKit; explain songs 7-12 here.
        if unlocked:
            attrs["op2_speakers_only_songs"] = [
                name for sid, name in self.coordinator.visible_songs.items() if sid >= 6
            ]
            attrs["op2_speakers_only_note"] = (
                "Songs 7–12 play only on Operation 2 speakers and projectors. "
                "Previous-generation speakers and projectors are silent, and older lights glow warm white."
            )
        if silent:
            attrs["silent_devices"] = silent
        return attrs

    async def async_media_play(self) -> None:
        # Paused: send the app's resume frame (aa 00 00 01 03). Otherwise start the last song id.
        if self.coordinator.data.play_status == 2:
            await self.coordinator.async_send([p.body_music_resume()])
            return
        sid = self.coordinator.data.play_index
        try:
            self.coordinator.require_playable_song(sid)
        except ServiceValidationError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.async_send([p.body_music_play(sid)])

    async def async_media_pause(self) -> None:
        await self.coordinator.async_send([p.body_music_pause()])

    async def async_media_stop(self) -> None:
        # The hub/app have no stop frame (aa 00 00 01 03 is resume); the app's "stop" is pause.
        await self.coordinator.async_send([p.body_music_pause()])

    async def async_set_volume_level(self, volume: float) -> None:
        await self.coordinator.async_send([p.body_music_volume(round(volume * 100))])

    async def async_select_source(self, source: str) -> None:
        if source == UNAVAILABLE_OP2:
            raise ServiceValidationError(op2_song_blocked_message())
        allowed = {name: sid for sid, name in self.coordinator.visible_songs.items()}
        if source not in allowed:
            raise ServiceValidationError(f"Unknown or unavailable song: {source}")
        await self.coordinator.async_send([p.body_music_play(allowed[source])])

class OOLShowsPlayer(OOLEntity, MediaPlayerEntity, RestoreEntity):
    """One HomeKit picker tile for the distinct show scripts (a Television accessory)."""

    _attr_name = "Shows"
    _attr_icon = "mdi:theater"
    _attr_device_class = MediaPlayerDeviceClass.TV
    _attr_supported_features = (
        MediaPlayerEntityFeature.TURN_ON | MediaPlayerEntityFeature.TURN_OFF
        | MediaPlayerEntityFeature.SELECT_SOURCE)
    _attr_source_list = list(sh.SOURCES)

    def __init__(self, coordinator: OOLCoordinator) -> None:
        super().__init__(coordinator, "shows")
        self._last = sh.DEFAULT_SOURCE

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None:
            src = (last.attributes or {}).get("source")
            if src in sh.SOURCES:
                self._last = src
        inferred = self._inferred(last=None)
        if inferred in sh.SOURCES:
            # A show already running on the hub wins over a stale saved source.
            self._last = inferred

    def _hub(self) -> str:
        # media_player.orchestra_of_lights_hub_shows -> orchestra_of_lights_hub
        return self.entity_id.removeprefix("media_player.").removesuffix("_shows")

    def _inferred(self, last: str | None | object = ...) -> str | None:
        src = getattr(self.coordinator, "frenzy_source", None)
        if src:
            return src                # the hub look changes every hop; the running show is the truth
        st = getattr(self.coordinator, "data", None)
        if st is None:
            return None
        theme = THEMES.get(getattr(st, "theme", None))
        holiday = self._holiday_hub_theme()
        use_last = self._last if last is ... else last
        return sh.active_source(
            lights_on=bool(getattr(st, "on", False)),
            theme=theme,
            brightness=round(st.brightness * 255 / 100),
            playing=st.play_status in (1, 3),
            song=(st.play_index + 1) if st.play_status in (1, 3) else None,
            last=use_last,
            holiday_theme=holiday,
        )

    @property
    def state(self) -> MediaPlayerState:
        return MediaPlayerState.ON if self._inferred() else MediaPlayerState.OFF

    @property
    def source(self) -> str | None:
        return self._inferred() or self._last

    async def async_select_source(self, source: str) -> None:
        if source not in sh.SOURCES:
            raise ServiceValidationError(f"unknown show {source}")
        await self._run(sh.plan_show(source, holiday_theme=self._holiday_hub_theme()))
        self._last = source
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs) -> None:
        await self.async_select_source(self._last if self._last in sh.SOURCES else sh.DEFAULT_SOURCE)

    async def async_turn_off(self, **kwargs) -> None:
        await self._run(sh.plan_off())
        # On/off follows the hub: if the restored look is still a named show, the tile stays on.
        self.async_write_ha_state()

    def _holiday_hub_theme(self) -> str | None:
        key = self.coordinator.today_holiday()
        if not key:
            return None
        t = ex.theme_def(key, self.coordinator.team_colors)
        if t.ool[0] == "theme":
            return THEMES.get(t.ool[1])
        return None

    async def _run(self, actions: list[dict]) -> None:
        hub = self._hub()
        for step in actions:
            try:
                await self._step(hub, step)
            except Exception:  # noqa: BLE001 - quiet hours can refuse music; keep going like the scripts
                continue

    async def _step(self, hub: str, step: dict) -> None:
        hass = self.hass
        if "light" in step:
            data = {"entity_id": f"light.{hub}", **step["light"]}
            await hass.services.async_call("light", "turn_on", data, blocking=True)
            if style := step.get("style"):
                await hass.services.async_call(
                    "select", "select_option",
                    {"entity_id": f"select.{hub}_effect_style", "option": style}, blocking=True)
            return
        if "playlist" in step:
            await hass.services.async_call("ool", "set_playlist", {"songs": step["playlist"]}, blocking=True)
            return
        if "music_mode" in step:
            await hass.services.async_call(
                "select", "select_option",
                {"entity_id": f"select.{hub}_music_mode", "option": step["music_mode"]}, blocking=True)
            return
        if "volume" in step:
            await hass.services.async_call(
                "media_player", "volume_set",
                {"entity_id": f"media_player.{hub}_speaker", "volume_level": step["volume"]}, blocking=True)
            return
        if "play_song" in step:
            await hass.services.async_call("ool", "play_song", {"song": step["play_song"]}, blocking=True)
            return
        if "pause" in step:
            await hass.services.async_call(
                "media_player", "media_pause",
                {"entity_id": f"media_player.{hub}_speaker"}, blocking=True)
            return
        if "sync" in step:
            ev = "turn_on" if step["sync"] else "turn_off"
            await hass.services.async_call(
                "switch", ev,
                {"entity_id": f"switch.{hub}_sync_other_lights_to_music"}, blocking=True)
            return
        if "frenzy" in step:
            pool = step["frenzy"] if step["frenzy"] is not True else "random"
            data = {"pool": pool}
            if step.get("interval") is not None:
                data["interval"] = step["interval"]
            await hass.services.async_call("ool", "random_frenzy", data, blocking=True)
            return
        if "stop_show" in step:
            await hass.services.async_call(
                "ool", "stop_show", {"restore": bool(step["stop_show"].get("restore", True))}, blocking=True)
