from __future__ import annotations

from homeassistant.const import CONF_HOST
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import OOLCoordinator
from .const import DOMAIN


class OOLEntity(CoordinatorEntity[OOLCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: OOLCoordinator, key: str) -> None:
        super().__init__(coordinator)
        # Identity is the hub (config entry unique_id), not the connect host.
        # The connect host may be a local proxy.
        ident = coordinator.config_entry.unique_id or coordinator.config_entry.data[CONF_HOST]
        self._attr_unique_id = f"{ident}_{key}"
        self._host = ident

    @property
    def device_info(self) -> DeviceInfo:
        info = self.coordinator.hub_info
        model = info["generation"] if self.coordinator.client.version else "Orchestra of Lights Hub"
        return DeviceInfo(
            identifiers={(DOMAIN, self._host)}, name="Orchestra of Lights Hub",
            manufacturer="Gemmy", model=model,
            sw_version=self.coordinator.client.version, configuration_url=None,
        )
