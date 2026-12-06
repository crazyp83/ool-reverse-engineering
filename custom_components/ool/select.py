from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OOLCoordinator
from .const import SHOW_NONE, EFFECTS, EMPTY_OPTION, EMPTY_SLOT, HOLIDAY_THEMES, MUSIC_MODES, PRESET_THEMES, UNAVAILABLE_OP2, op2_song_blocked_message
from .entity import OOLEntity
from . import protocol as p
from . import engine as eng


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data
    async_add_entities(
        [OOLEffectStyle(c), OOLMusicMode(c), OOLShowSelect(c)] + [OOLPlaylistSlot(c, i) for i in range(12)]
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
    """One of the hub's playlist slots. Empty is 0xFF. Changing a slot writes the full list (6 or 12 slots, per firmware)."""

    _attr_icon = "mdi:playlist-music"
    _attr_entity_registry_enabled_default = True

    def __init__(self, coordinator: OOLCoordinator, index: int) -> None:
        super().__init__(coordinator, f"playlist_slot_{index + 1}")
        self._index = index
        self._attr_name = f"Playlist slot {index + 1}"

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        # Slots 7-12 exist as entities for a stable unique_id, but are unavailable
        # on hubs that only accept the 6-slot playlist frame.
        if self._index >= 6 and not self.coordinator.hub_info["supports_playlist12"]:
            return False
        return True

    @property
    def options(self) -> list[str]:
        opts = [EMPTY_OPTION] + list(self.coordinator.visible_songs.values())
        current = self.current_option
        if current and current not in opts:
            opts.append(current)
        return opts

    @property
    def current_option(self) -> str | None:
        songs = self.coordinator.data.songs
        if self._index >= len(songs):
            return EMPTY_OPTION
        sid = songs[self._index]
        if sid == EMPTY_SLOT:
            return EMPTY_OPTION
        return self.coordinator.song_name(sid)

    async def async_select_option(self, option: str) -> None:
        if option == UNAVAILABLE_OP2:
            raise ServiceValidationError(op2_song_blocked_message())
        slots = self.coordinator.hub_info["playlist_slots"]
        if self._index >= slots:
            raise ServiceValidationError(
                f"Playlist slot {self._index + 1} is not available on this hub firmware "
                "(the 12-slot command needs firmware newer than 5.7.2 and radio version 3 or higher)"
            )
        songs = list(self.coordinator.data.songs)[:slots] + [EMPTY_SLOT] * slots
        songs = songs[:slots]
        if option == EMPTY_OPTION:
            songs[self._index] = EMPTY_SLOT
        else:
            allowed = {name: sid for sid, name in self.coordinator.visible_songs.items()}
            if option not in allowed:
                raise ServiceValidationError(f"Unknown or unavailable song: {option}")
            songs[self._index] = allowed[option]
        await self.coordinator.async_send([self.coordinator.playlist_frame(songs)])


class OOLShowSelect(OOLEntity, SelectEntity):
    """Runs a show (built-in or from <config>/ool_shows). "None" stops the running show and restores."""

    _attr_name = "Show"
    _attr_icon = "mdi:movie-open-play-outline"

    def __init__(self, coordinator: OOLCoordinator) -> None:
        super().__init__(coordinator, "show")

    @property
    def available(self) -> bool:
        return True   # stays usable (to stop a show) even while the hub misses a poll

    @property
    def options(self) -> list[str]:
        names = sorted(self.coordinator.shows)
        run = self.coordinator.queue.show
        if run is not None and run.show.name not in names:
            names.append(run.show.name)   # a show passed in service data
        return [SHOW_NONE] + names

    @property
    def current_option(self) -> str | None:
        run = self.coordinator.queue.show
        return run.show.name if run is not None else SHOW_NONE

    @property
    def extra_state_attributes(self) -> dict:
        c = self.coordinator
        run = c.queue.show
        attrs = {"last_result": c.last_show_result, "load_errors": c.show_errors or None}
        if run is not None:
            attrs.update(step=run.step_index + 1, steps=len(run.show.steps), started_at=run.started_at)
        return attrs

    async def async_select_option(self, option: str) -> None:
        c = self.coordinator
        if option == SHOW_NONE:
            await c.queue.stop_show(restore=True, reason="stopped")
            return
        show = c.shows.get(option)
        if show is None:
            raise ServiceValidationError(f"Unknown show {option!r}")
        ok, reason = eng.check_playable(show, c.song_playable)
        if not ok:
            raise ServiceValidationError(f"Show {option!r} cannot play on this setup: {reason}")
        if c.queue.show is not None:
            await c.queue.stop_show(restore=True, reason="replaced")
        c.start_show(show)
