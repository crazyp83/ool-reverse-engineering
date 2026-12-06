from __future__ import annotations

from homeassistant.components.media_player import (
    MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OOLCoordinator
from .const import EMPTY_SLOT, SONGS, UNAVAILABLE_OP2, op2_song_blocked_message
from .entity import OOLEntity
from . import protocol as p


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([OOLSpeaker(entry.runtime_data)])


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
