from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OOLCoordinator
from .const import EFFECTS, EMPTY_OPTION, EMPTY_SLOT, HOLIDAY_THEMES, MUSIC_MODES, PRESET_THEMES, PLAYLIST_OPTIONS, SONGS
from .entity import OOLEntity
from . import protocol as p


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data
    async_add_entities(
        [OOLEffectStyle(c), OOLMusicMode(c)] + [OOLPlaylistSlot(c, i) for i in range(12)]
    )


class OOLEffectStyle(OOLEntity, SelectEntity):
    """Effect style applied to the current theme (Steady, Glimmer, ...)."""

    _attr_name = "Effect style"
    _attr_options = list(EFFECTS.values())

    def __init__(self, coordinator: OOLCoordinator) -> None:
        super().__init__(coordinator, "effect_style")

    @property
    def current_option(self) -> str | None:
        return EFFECTS.get(self.coordinator.data.effect)

    async def async_select_option(self, option: str) -> None:
        eid = next(k for k, v in EFFECTS.items() if v == option)
        theme = self.coordinator.data.theme
        if theme in HOLIDAY_THEMES and eid > 3:
            raise ServiceValidationError("Holiday themes only support Steady, Glimmer, Sparkle and Starry Night")
        if theme in PRESET_THEMES and eid != 4:
            raise ServiceValidationError("Preset light shows (Christmas LightShow, Rainbow Wave, Frozen Fire, Colour Frenzy) only run as Lightshow")
        await self.coordinator.async_send([p.body_theme(theme, eid)])


class OOLMusicMode(OOLEntity, SelectEntity):
    _attr_name = "Music mode"
    _attr_options = list(MUSIC_MODES.values())

    def __init__(self, coordinator: OOLCoordinator) -> None:
        super().__init__(coordinator, "music_mode")

    @property
    def current_option(self) -> str | None:
        return MUSIC_MODES.get(self.coordinator.data.play_mode)

    async def async_select_option(self, option: str) -> None:
        mid = next(k for k, v in MUSIC_MODES.items() if v == option)
        await self.coordinator.async_send([p.body_music_mode(mid)])


class OOLPlaylistSlot(OOLEntity, SelectEntity):
    """One of the hub's 12 playlist slots. Empty is 0xFF. Changing a slot writes the full 12-slot list."""

    _attr_icon = "mdi:playlist-music"
    _attr_options = PLAYLIST_OPTIONS
    _attr_entity_registry_enabled_default = True

    def __init__(self, coordinator: OOLCoordinator, index: int) -> None:
        super().__init__(coordinator, f"playlist_slot_{index + 1}")
        self._index = index
        self._attr_name = f"Playlist slot {index + 1}"

    @property
    def current_option(self) -> str | None:
        songs = self.coordinator.data.songs
        if self._index >= len(songs):
            return EMPTY_OPTION
        sid = songs[self._index]
        if sid == EMPTY_SLOT:
            return EMPTY_OPTION
        return SONGS.get(sid)

    async def async_select_option(self, option: str) -> None:
        songs = list(self.coordinator.data.songs)[:12] + [EMPTY_SLOT] * 12
        songs = songs[:12]
        if option == EMPTY_OPTION:
            songs[self._index] = EMPTY_SLOT
        else:
            songs[self._index] = next(k for k, v in SONGS.items() if v == option)
        await self.coordinator.async_send([p.body_playlist12(songs)])
