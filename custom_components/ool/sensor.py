from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, SIGNAL_STRENGTH_DECIBELS_MILLIWATT
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PLAY_STATUS
from .entity import OOLEntity
from . import extras as ex


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data
    async_add_entities([OOLPlayStatus(c), OOLRssi(c), OOLFirmware(c), OOLPairedDevices(c), OOLWatchdog(c), OOLHolidayTheme(c)])


class OOLPlayStatus(OOLEntity, SensorEntity):
    _attr_name = "Music status"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(PLAY_STATUS.values())

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "play_status")

    @property
    def native_value(self) -> str | None:
        return PLAY_STATUS.get(self.coordinator.data.play_status)


class OOLRssi(OOLEntity, SensorEntity):
    """Wi-Fi RSSI. Reads 'unknown' when the hub is on Ethernet (reply 0xff)."""

    _attr_name = "Wi-Fi signal"
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "rssi")

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.rssi


class OOLFirmware(OOLEntity, SensorEntity):
    _attr_name = "Firmware"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "firmware")

    @property
    def native_value(self) -> str | None:
        return self.coordinator.data.version

    @property
    def extra_state_attributes(self) -> dict:
        info = self.coordinator.hub_info
        attrs = {
            "generation": info["generation"],
            "radio_version": info["radio_version"],
            "playlist_slots": info["playlist_slots"],
            "max_tcp_clients": info["max_tcp_clients"],
            "untested": info["untested"],
            "firmware_update_frame": info["firmware_update_frame"],
        }
        return attrs


class OOLPairedDevices(OOLEntity, SensorEntity):
    """Number of lights/speakers/projectors paired (bound) to the hub, from the read-only a5 00 01 list.

    Polled every 10 minutes (and by the Refresh paired devices button / ool.refresh_devices)."""

    _attr_name = "Paired devices"
    _attr_icon = "mdi:lightbulb-group-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = "devices"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "paired_devices")

    @property
    def native_value(self) -> int | None:
        d = self.coordinator.devices
        return None if d is None else len(d.bound)

    @property
    def extra_state_attributes(self) -> dict:
        c = self.coordinator
        d = c.devices
        attrs: dict = {"last_updated": c.devices_updated.isoformat() if c.devices_updated else None}
        if c.devices_error:
            attrs["last_error"] = c.devices_error
        if d is not None:
            attrs["group"] = f"{d.group:04x}"
            attrs["known_devices"] = len(d.devices)
            attrs["devices"] = d.devices   # key, product_id, type, slot, bound
        return attrs


class OOLWatchdog(OOLEntity, SensorEntity):
    """Hub watchdog: how many times the hub has been power-cycled through its smart plug."""

    _attr_name = "Watchdog power cycles"
    _attr_icon = "mdi:restart-alert"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "watchdog")

    @property
    def available(self) -> bool:
        return True   # most useful exactly when the hub is not answering

    @property
    def native_value(self) -> int:
        return self.coordinator.watchdog.cycles

    @property
    def extra_state_attributes(self) -> dict:
        c = self.coordinator
        return {**c.watchdog.as_dict(), "hub_power_switch": c.hub_power_switch,
                "queue": dict(c.queue.stats), "flashes": dict(c.flashes.counts)}


class OOLHolidayTheme(OOLEntity, SensorEntity):
    """Today's holiday theme from the built-in calendar (US dates), or 'none'."""

    _attr_name = "Holiday theme"
    _attr_icon = "mdi:calendar-star"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "holiday_theme")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> str:
        key = self.coordinator.today_holiday()
        return ex.THEMES[key].name if key else "none"

    @property
    def extra_state_attributes(self) -> dict:
        c = self.coordinator
        key = c.today_holiday()
        return {"key": key, "auto_holiday": c.auto_holiday, "quiet_hours_now": c.quiet_now(),
                "themes": [t.name for t in ex.THEMES.values()],
                "bridge": None if c.bridge is None else {**c.bridge.stats, "active": c.bridge.active,
                                                          "error": c.bridge_error},
                "music_sync_lights": len(c.hue_lights) + len(c.wled_lights),
                "homekit_sync": getattr(c, "homekit_sync_status", None)}
