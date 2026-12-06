from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import OOLEntity
from . import protocol as p


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data
    async_add_entities([OOLTimerSwitch(c), OOLBluetoothSwitch(c), OOLDangerZoneSwitch(c)])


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
    """Unlocks the dangerous hub functions (scan/bind/unbind, reset all lights, hub password, Wi-Fi).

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
