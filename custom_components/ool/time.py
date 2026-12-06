from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import OOLEntity
from . import protocol as p


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data
    async_add_entities([OOLTimerOnTime(c), OOLTimerOffTime(c)])


class _TimerTime(OOLEntity, TimeEntity):
    _attr_icon = "mdi:clock-outline"

    def _parts(self, which: str) -> tuple[int, int]:
        st = self.coordinator.data
        return st.timer_start if which == "on" else st.timer_stop

    @property
    def native_value(self) -> time:
        hour, minute = self._parts(self._which)
        return time(hour, minute)

    async def async_set_value(self, value: time) -> None:
        st = self.coordinator.data
        start = st.timer_start
        stop = st.timer_stop
        if self._which == "on":
            start = (value.hour, value.minute)
        else:
            stop = (value.hour, value.minute)
        await self.coordinator.async_send([p.body_timer(st.timer_enabled, *start, *stop)])


class OOLTimerOnTime(_TimerTime):
    _attr_name = "Timer on time"
    _which = "on"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "timer_on")


class OOLTimerOffTime(_TimerTime):
    _attr_name = "Timer off time"
    _which = "off"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "timer_off")
