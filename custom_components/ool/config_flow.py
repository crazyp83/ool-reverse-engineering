from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .const import CONF_KEY, CONF_SHOW_ALL_SONGS, DEFAULT_PORT, DOMAIN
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
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        current = bool(self.config_entry.options.get(CONF_SHOW_ALL_SONGS, False))
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Required(CONF_SHOW_ALL_SONGS, default=current): bool,
            }),
        )
