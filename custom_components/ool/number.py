"""Number entities: the Frenzy hop interval (Random Frenzy and Christmas Frenzy) (0.7.0). Not exposed to HomeKit (numbers are skipped by the HomeKit sync)."""
from __future__ import annotations

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OOLCoordinator
from . import engine as eng
from .entity import OOLEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([OOLFrenzyInterval(entry.runtime_data)])


class OOLFrenzyInterval(OOLEntity, RestoreNumber):
    """Seconds between hops of Random Frenzy. Changing it while a frenzy runs changes the speed at the next hop."""

    _attr_name = "Frenzy hop interval"
    _attr_icon = "mdi:timer-sand"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = eng.FRENZY_MIN_INTERVAL
    _attr_native_max_value = eng.FRENZY_MAX_INTERVAL
    _attr_native_step = 0.25
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: OOLCoordinator) -> None:
        super().__init__(coordinator, "frenzy_interval")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self.coordinator.frenzy_interval = eng.clamp_frenzy_interval(last.native_value)

    @property
    def native_value(self) -> float:
        return self.coordinator.frenzy_interval

    async def async_set_native_value(self, value: float) -> None:
        self.coordinator.frenzy_interval = eng.clamp_frenzy_interval(value)
        self.async_write_ha_state()
