from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS, ATTR_EFFECT, ATTR_RGB_COLOR, ColorMode, LightEntity, LightEntityFeature)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OOLCoordinator
from .const import HOLIDAY_THEMES, PRESET_THEMES, THEMES
from .entity import OOLEntity
from . import protocol as p

THEME_IDS = {name: tid for tid, name in THEMES.items()}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([OOLLight(entry.runtime_data)])


class OOLLight(OOLEntity, LightEntity):
    _attr_name = None
    _attr_color_mode = ColorMode.RGB
    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_supported_features = LightEntityFeature.EFFECT
    _attr_effect_list = list(THEMES.values())

    def __init__(self, coordinator: OOLCoordinator) -> None:
        super().__init__(coordinator, "light")
        # The hub stores the colour pre-scaled by brightness, which loses precision at low brightness.
        # Remember the hue we last sent so it reads back exactly while the hub still holds our values.
        self._sent: tuple[tuple[int, int, int], int] | None = None

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.on

    @property
    def brightness(self) -> int:
        return round(self.coordinator.data.brightness * 255 / 100)

    @property
    def rgb_color(self) -> tuple[int, int, int]:
        st = self.coordinator.data
        if self._sent is not None:
            hue, br = self._sent
            if br == st.brightness and tuple(p.scale_rgb(hue, br)) == tuple(st.rgb_scaled):
                return hue
        return st.rgb

    @property
    def effect(self) -> str | None:
        return THEMES.get(self.coordinator.data.theme)

    async def async_turn_on(self, **kwargs: Any) -> None:
        st = self.coordinator.data
        bodies = [p.body_power(True)]
        if ATTR_RGB_COLOR in kwargs or ATTR_BRIGHTNESS in kwargs:
            rgb = kwargs.get(ATTR_RGB_COLOR) or st.rgb
            br = round(kwargs[ATTR_BRIGHTNESS] * 100 / 255) if ATTR_BRIGHTNESS in kwargs else st.brightness
            br = max(1, br)
            bodies.append(p.body_color(rgb, br))
            self._sent = (tuple(int(c) for c in rgb), br)
        if ATTR_EFFECT in kwargs and kwargs[ATTR_EFFECT] in THEME_IDS:
            theme = THEME_IDS[kwargs[ATTR_EFFECT]]
            effect = st.effect if st.effect <= 4 else 4
            if theme in HOLIDAY_THEMES:
                effect = min(effect, 3)
            elif theme in PRESET_THEMES:
                effect = 4   # presets only exist as Lightshow in the app
            bodies.append(p.body_theme(theme, effect))
        await self.coordinator.async_send(bodies)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_send([p.body_power(False)])
