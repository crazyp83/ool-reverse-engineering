from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import OOLEntity
from .protocol import OOLError


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    c = entry.runtime_data
    async_add_entities([OOLRefreshDevices(c), OOLStartPairing(c), OOLScanAndBindAll(c), OOLResetAllLights(c)])


class OOLRefreshDevices(OOLEntity, ButtonEntity):
    """Read the paired-device list now (read-only)."""

    _attr_name = "Refresh paired devices"
    _attr_icon = "mdi:refresh"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "refresh_devices")

    async def async_press(self) -> None:
        await self.coordinator.async_refresh_devices(raise_on_error=True)


class _DangerButton(OOLEntity, ButtonEntity):
    """Disabled by default, config category, and only works while the Danger zone is unlocked.
    Pressing counts as the explicit confirmation (services need confirm: true)."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False


class OOLStartPairing(_DangerButton):
    _attr_name = "Start pairing mode"
    _attr_icon = "mdi:radar"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "start_pairing")

    async def async_press(self) -> None:
        c = self.coordinator
        permit = c.danger.permit(True)
        try:
            res, bt_was_on = await c.queue.exclusive(lambda: c.client.async_scan(permit))
        except OOLError as err:
            raise HomeAssistantError(str(err)) from err
        c.set_devices(res)
        if bt_was_on:
            await c.async_request_refresh()


class OOLResetAllLights(_DangerButton):
    _attr_name = "Reset all lights"
    _attr_icon = "mdi:lightbulb-alert-outline"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "reset_all_lights")

    async def async_press(self) -> None:
        c = self.coordinator
        permit = c.danger.permit(True)
        try:
            res = await c.queue.exclusive(lambda: c.client.async_reset_all(permit))
        except OOLError as err:
            raise HomeAssistantError(str(err)) from err
        finally:
            c.danger.lock()
        if res is not None:
            c.set_devices(res)
        await c.async_request_refresh()



class OOLScanAndBindAll(_DangerButton):
    """Scan, then bind every unbound device found, in the order the hub listed them."""

    _attr_name = "Scan and bind all"
    _attr_icon = "mdi:link-plus"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "scan_and_bind_all")

    async def async_press(self) -> None:
        c = self.coordinator
        permit = c.danger.permit(True)
        try:
            raw = await c.queue.exclusive(lambda: c.client.async_scan_and_bind_all(permit))
        except OOLError as err:
            raise HomeAssistantError(str(err)) from err
        c.set_devices(raw["devices"])
        if raw["bluetooth_was_on"]:
            await c.async_request_refresh()
        c.hass.bus.async_fire("ool_event", {
            "type": "scan_and_bind",
            "found": len(raw["scanned"].devices),
            "bound": len(raw["bound_keys"]),
            "already_paired": raw["already_paired"],
            "host": c.client.host,
        })
