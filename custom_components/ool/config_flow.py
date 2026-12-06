from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST
from homeassistant.helpers.selector import (
    EntitySelector, EntitySelectorConfig, NumberSelector, NumberSelectorConfig, NumberSelectorMode,
    TextSelector, TextSelectorConfig, TextSelectorType)

from .const import (
    CONF_HUB_POWER_SWITCH, CONF_KEY, CONF_SETS, CONF_SHOW_ALL_SONGS, CONF_WATCHDOG_COOLDOWN, CONF_WATCHDOG_ENABLED,
    CONF_WATCHDOG_POLLS, DEFAULT_PORT, DEFAULT_WATCHDOG_COOLDOWN_MINUTES, DEFAULT_WATCHDOG_POLLS, DOMAIN)
from .engine import ShowError, parse_set_map
from .protocol import OOLAuthError, OOLClient, OOLConnectionError


class OOLConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            await self.async_set_unique_id(host)
            self._abort_if_unique_id_configured()
            try:
                await OOLClient(host, user_input[CONF_KEY], DEFAULT_PORT).async_get_state()
            except OOLAuthError:
                errors["base"] = "invalid_auth"
            except OOLConnectionError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title=f"Orchestra of Lights ({host})", data={CONF_HOST: host, CONF_KEY: user_input[CONF_KEY]})
        schema = vol.Schema({
            vol.Required(CONF_HOST, default=(user_input or {}).get(CONF_HOST, "")): str,
            vol.Required(CONF_KEY): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return OOLOptionsFlow()


class OOLOptionsFlow(OptionsFlow):
    """Per-hub options. self.config_entry is set by Home Assistant."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        opts = dict(self.config_entry.options)
        if user_input is not None:
            data = dict(user_input)
            if not data.get(CONF_HUB_POWER_SWITCH):
                data.pop(CONF_HUB_POWER_SWITCH, None)
            try:
                parse_set_map(data.get(CONF_SETS, ""))
            except ShowError:
                errors[CONF_SETS] = "bad_sets"
            if data.get(CONF_WATCHDOG_ENABLED) and not data.get(CONF_HUB_POWER_SWITCH):
                errors[CONF_WATCHDOG_ENABLED] = "watchdog_needs_switch"
            if not errors:
                data[CONF_WATCHDOG_POLLS] = int(data.get(CONF_WATCHDOG_POLLS, DEFAULT_WATCHDOG_POLLS))
                data[CONF_WATCHDOG_COOLDOWN] = int(data.get(CONF_WATCHDOG_COOLDOWN, DEFAULT_WATCHDOG_COOLDOWN_MINUTES))
                return self.async_create_entry(title="", data=data)
            opts.update(user_input)
        power = opts.get(CONF_HUB_POWER_SWITCH)
        power_key = vol.Optional(CONF_HUB_POWER_SWITCH, description={"suggested_value": power}) if power \
            else vol.Optional(CONF_HUB_POWER_SWITCH)
        return self.async_show_form(
            step_id="init",
            errors=errors,
            data_schema=vol.Schema({
                vol.Required(CONF_SHOW_ALL_SONGS, default=bool(opts.get(CONF_SHOW_ALL_SONGS, False))): bool,
                power_key: EntitySelector(EntitySelectorConfig(domain=["switch", "light", "input_boolean"])),
                vol.Required(CONF_WATCHDOG_ENABLED, default=bool(opts.get(CONF_WATCHDOG_ENABLED, False))): bool,
                vol.Required(CONF_WATCHDOG_POLLS, default=int(opts.get(CONF_WATCHDOG_POLLS, DEFAULT_WATCHDOG_POLLS))):
                    NumberSelector(NumberSelectorConfig(min=2, max=20, step=1, mode=NumberSelectorMode.BOX)),
                vol.Required(CONF_WATCHDOG_COOLDOWN,
                             default=int(opts.get(CONF_WATCHDOG_COOLDOWN, DEFAULT_WATCHDOG_COOLDOWN_MINUTES))):
                    NumberSelector(NumberSelectorConfig(min=5, max=1440, step=1, mode=NumberSelectorMode.BOX,
                                                        unit_of_measurement="min")),
                vol.Optional(CONF_SETS, default=opts.get(CONF_SETS, "")):
                    TextSelector(TextSelectorConfig(multiline=True)),
            }),
        )
