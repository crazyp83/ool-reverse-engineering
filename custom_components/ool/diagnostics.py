"""Diagnostics with the hub key, Wi-Fi/SSID data and device keys redacted."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

TO_REDACT = {"key", "password", "new_password", "ssid", "token", "api_key"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    c = entry.runtime_data
    st = c.data
    devices = c.devices
    return {
        "entry": async_redact_data({"data": dict(entry.data), "title": entry.title, "unique_id": entry.unique_id}, TO_REDACT),
        "firmware": c.client.version,
        "radio_version": c.client.radio_version,
        "hub": c.hub_info,
        "state": None if st is None else {
            "on": st.on, "theme": st.theme, "effect": st.effect, "brightness": st.brightness,
            "play_status": st.play_status, "volume": st.volume, "bt_on": st.bt_on,
            "timer": [st.timer_enabled, st.timer_start, st.timer_stop], "songs": st.songs,
        },
        "danger_zone_unlocked": c.danger.unlocked,
        "queue": {**c.queue.stats, "mode": c.queue.mode, "busy_owner": c.queue.owner,
                  "show_running": c.queue.show.show.name if c.queue.show else None},
        "flashes": dict(c.flashes.counts),
        "shows": sorted(c.shows), "show_load_errors": c.show_errors, "last_show_result": c.last_show_result,
        "watchdog": c.watchdog.as_dict(),
        "sets": len(c.sets),
        "last_update_success": c.last_update_success,
        "devices": None if devices is None else {
            "group": devices.group,
            "paired": len(devices.bound),
            "known": len(devices.devices),
            # device keys are hardware addresses: keep only the product id/type and slot
            "devices": [{"product_id": d["product_id"], "type": d["type"], "slot": d["slot"], "bound": d["bound"]}
                        for d in devices.devices],
        },
        "devices_error": c.devices_error,
    }
