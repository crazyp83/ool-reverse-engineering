from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST
from homeassistant.helpers.selector import (
    EntitySelector, EntitySelectorConfig, NumberSelector, NumberSelectorConfig, NumberSelectorMode,
    SelectSelector, SelectSelectorConfig, SelectSelectorMode, TextSelector, TextSelectorConfig, TextSelectorType,
    TimeSelector)

from .const import (
    CONF_HUB_POWER_SWITCH, CONF_KEY, CONF_POWER_OFF_REPEATS, CONF_SETS, CONF_SHOW_ALL_SONGS, CONF_WATCHDOG_COOLDOWN,
    CONF_WATCHDOG_ENABLED, CONF_WATCHDOG_POLLS, DEFAULT_PORT, DEFAULT_POWER_OFF_REPEATS,
    DEFAULT_WATCHDOG_COOLDOWN_MINUTES, DEFAULT_WATCHDOG_POLLS, DOMAIN)
from .const import (
    CONF_AUTO_HOLIDAY, CONF_BRIDGE_ENABLED, CONF_BRIDGE_PORT, CONF_BRIDGE_POWER, CONF_BRIDGE_PROTOCOL,
    CONF_BRIDGE_RESTORE, CONF_BRIDGE_START, CONF_BRIDGE_THEME, CONF_BRIDGE_UNIVERSE, CONF_HUE_LIGHTS,
    CONF_QUIET_END, CONF_QUIET_START, CONF_TEAM_COLORS, CONF_WLED_LIGHTS)
from .engine import ShowError, parse_set_map
from .extras import parse_hhmm, parse_team_colors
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

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Start reauthentication after the hub rejects the stored password."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the current hub password, check it, and reload the entry."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()
        if user_input is not None:
            try:
                await OOLClient(reauth_entry.data[CONF_HOST], user_input[CONF_KEY], DEFAULT_PORT).async_get_state()
            except OOLAuthError:
                errors["base"] = "invalid_auth"
            except OOLConnectionError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    reauth_entry, data_updates={CONF_KEY: user_input[CONF_KEY]})
        schema = vol.Schema({
            vol.Required(CONF_KEY): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
        })
        return self.async_show_form(step_id="reauth_confirm", data_schema=schema, errors=errors)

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
                data[CONF_POWER_OFF_REPEATS] = int(data.get(CONF_POWER_OFF_REPEATS, DEFAULT_POWER_OFF_REPEATS))
                self._data = {**self.config_entry.options, **data}
                return await self.async_step_lights()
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
                vol.Required(CONF_POWER_OFF_REPEATS,
                             default=int(opts.get(CONF_POWER_OFF_REPEATS, DEFAULT_POWER_OFF_REPEATS))):
                    NumberSelector(NumberSelectorConfig(min=1, max=5, step=1, mode=NumberSelectorMode.BOX)),
            }),
        )

    async def async_step_lights(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Other lights (Hue / WLED), team colours, auto holiday and quiet hours."""
        errors: dict[str, str] = {}
        opts = dict(self._data)
        if user_input is not None:
            data = dict(user_input)
            try:
                parse_team_colors(data.get(CONF_TEAM_COLORS))
            except ShowError:
                errors[CONF_TEAM_COLORS] = "bad_team_colors"
            try:
                qs, qe = parse_hhmm(data.get(CONF_QUIET_START)), parse_hhmm(data.get(CONF_QUIET_END))
                if (qs is None) != (qe is None):
                    errors[CONF_QUIET_END] = "quiet_needs_both"
            except ShowError:
                errors[CONF_QUIET_START] = "bad_time"
            if not errors:
                for k in (CONF_QUIET_START, CONF_QUIET_END):
                    if not data.get(k):
                        self._data.pop(k, None)
                        data.pop(k, None)
                self._data.pop("homekit_sync_bridge", None)
                self._data.update(data)
                return await self.async_step_bridge()
            opts.update(user_input)

        def opt(key):
            v = opts.get(key)
            return vol.Optional(key, description={"suggested_value": v}) if v else vol.Optional(key)
        return self.async_show_form(
            step_id="lights", errors=errors,
            data_schema=vol.Schema({
                vol.Optional(CONF_HUE_LIGHTS, default=list(opts.get(CONF_HUE_LIGHTS) or [])):
                    EntitySelector(EntitySelectorConfig(domain="light", multiple=True)),
                vol.Optional(CONF_WLED_LIGHTS, default=list(opts.get(CONF_WLED_LIGHTS) or [])):
                    EntitySelector(EntitySelectorConfig(domain="light", multiple=True)),
                vol.Optional(CONF_TEAM_COLORS, default=opts.get(CONF_TEAM_COLORS, "")): TextSelector(),
                vol.Required(CONF_AUTO_HOLIDAY, default=bool(opts.get(CONF_AUTO_HOLIDAY, False))): bool,
                opt(CONF_QUIET_START): TimeSelector(),
                opt(CONF_QUIET_END): TimeSelector(),
            }),
        )

    async def async_step_bridge(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """xLights / FPP bridge (DDP or E1.31), off by default."""
        opts = dict(self._data)
        if user_input is not None:
            data = dict(user_input)
            for k in (CONF_BRIDGE_PORT, CONF_BRIDGE_UNIVERSE, CONF_BRIDGE_START, CONF_BRIDGE_POWER, CONF_BRIDGE_THEME):
                data[k] = int(data.get(k) or 0)
            if not data[CONF_BRIDGE_PORT]:
                data[CONF_BRIDGE_PORT] = 5568 if data.get(CONF_BRIDGE_PROTOCOL) == "e131" else 4048
            self._data.update(data)
            return self.async_create_entry(title="", data=self._data)

        def num(key, default, lo, hi):
            return vol.Required(key, default=int(opts.get(key, default))), \
                NumberSelector(NumberSelectorConfig(min=lo, max=hi, step=1, mode=NumberSelectorMode.BOX))
        fields = dict([
            num(CONF_BRIDGE_PORT, 4048, 1024, 65535), num(CONF_BRIDGE_UNIVERSE, 1, 1, 63999),
            num(CONF_BRIDGE_START, 1, 1, 510), num(CONF_BRIDGE_POWER, 0, 0, 512), num(CONF_BRIDGE_THEME, 0, 0, 512)])
        return self.async_show_form(
            step_id="bridge",
            data_schema=vol.Schema({
                vol.Required(CONF_BRIDGE_ENABLED, default=bool(opts.get(CONF_BRIDGE_ENABLED, False))): bool,
                vol.Required(CONF_BRIDGE_PROTOCOL, default=opts.get(CONF_BRIDGE_PROTOCOL, "ddp")):
                    SelectSelector(SelectSelectorConfig(options=["ddp", "e131"], mode=SelectSelectorMode.LIST,
                                                        translation_key="bridge_protocol")),
                **fields,
                vol.Required(CONF_BRIDGE_RESTORE, default=bool(opts.get(CONF_BRIDGE_RESTORE, True))): bool,
            }),
        )
