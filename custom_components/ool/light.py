from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS, ATTR_EFFECT, ATTR_RGB_COLOR, ColorMode, LightEntity, LightEntityFeature)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OOLCoordinator
from .const import THEMES
from .entity import OOLEntity
from . import protocol as p
from . import engine as eng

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
        rgb = kwargs.get(ATTR_RGB_COLOR)
        br = round(kwargs[ATTR_BRIGHTNESS] * 100 / 255) if ATTR_BRIGHTNESS in kwargs else None
        effect = kwargs[ATTR_EFFECT] if kwargs.get(ATTR_EFFECT) in THEME_IDS else None
        bodies = eng.plan_light_on(st, self.coordinator.queue.mode, rgb=rgb, brightness=br, effect=effect)
        if ATTR_RGB_COLOR in kwargs or ATTR_BRIGHTNESS in kwargs:
            hue = tuple(int(c) for c in (rgb or st.rgb))
            self._sent = (hue, max(1, br if br is not None else st.brightness))
        await self.coordinator.async_send(bodies)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_send([p.body_power(False)])
