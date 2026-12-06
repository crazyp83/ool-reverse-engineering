from __future__ import annotations

from homeassistant.components.media_player import (
    MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OOLCoordinator
from .const import EMPTY_SLOT, SONGS
from .entity import OOLEntity
from . import protocol as p

SONG_IDS = {name: sid for sid, name in SONGS.items()}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([OOLSpeaker(entry.runtime_data)])


class OOLSpeaker(OOLEntity, MediaPlayerEntity):
    """The OOL speaker, driven through the hub (built-in songs 0-11)."""

    _attr_name = "Speaker"
    _attr_supported_features = (
        MediaPlayerEntityFeature.PLAY | MediaPlayerEntityFeature.PAUSE | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.VOLUME_SET | MediaPlayerEntityFeature.SELECT_SOURCE)
    _attr_source_list = list(SONGS.values())

    def __init__(self, coordinator: OOLCoordinator) -> None:
        super().__init__(coordinator, "speaker")

    @property
    def state(self) -> MediaPlayerState:
        return {1: MediaPlayerState.PLAYING, 3: MediaPlayerState.PLAYING, 2: MediaPlayerState.PAUSED}.get(
            self.coordinator.data.play_status, MediaPlayerState.IDLE)

    @property
    def volume_level(self) -> float:
        return self.coordinator.data.volume / 100

    @property
    def source(self) -> str | None:
        return SONGS.get(self.coordinator.data.play_index)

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
                names.append(SONGS.get(sid, f"Song {sid + 1}"))
                numbers.append(sid + 1)
        return {
            "playlist": [n for n in names if n],
            "playlist_slots": names,
            "playlist_song_numbers": numbers,
        }

    async def async_media_play(self) -> None:
        # Paused: send the app's resume frame (aa 00 00 01 03). Otherwise start the last song id.
        if self.coordinator.data.play_status == 2:
            await self.coordinator.async_send([p.body_music_resume()])
        else:
            await self.coordinator.async_send([p.body_music_play(self.coordinator.data.play_index)])

    async def async_media_pause(self) -> None:
        await self.coordinator.async_send([p.body_music_pause()])

    async def async_media_stop(self) -> None:
        # The hub/app have no stop frame (aa 00 00 01 03 is resume); the app's "stop" is pause.
        await self.coordinator.async_send([p.body_music_pause()])

    async def async_set_volume_level(self, volume: float) -> None:
        await self.coordinator.async_send([p.body_music_volume(round(volume * 100))])

    async def async_select_source(self, source: str) -> None:
        await self.coordinator.async_send([p.body_music_play(SONG_IDS[source])])
