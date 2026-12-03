from __future__ import annotations

import logging
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

from .const import (
    DOMAIN,
    CONF_MODE, MODE_LOCAL, MODE_CLOUD,
    CONF_HOST, CONF_STOVE_ID,
    CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, MIN_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL_CLOUD, MIN_SCAN_INTERVAL_CLOUD,
    CONF_HAS_WATER, DEFAULT_HAS_WATER,
    CONF_HALF_DEGREES, DEFAULT_HALF_DEGREES,
    CONF_HOME_TEMP, DEFAULT_HOME_TEMP,
    CONF_AWAY_TEMP, DEFAULT_AWAY_TEMP,
    MIN_AIR_TEMP, MAX_AIR_TEMP,
    CONF_SEND_DELAY, DEFAULT_SEND_DELAY, MAX_SEND_DELAY,
    get_option,
)
from .api import WiNetApi, WiNetApiError

_LOGGER = logging.getLogger(__name__)

_TEMP_SELECTOR = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=MIN_AIR_TEMP,
        max=MAX_AIR_TEMP,
        step=0.5,
        unit_of_measurement="°C",
        mode=selector.NumberSelectorMode.BOX,
    )
)


_DELAY_SELECTOR = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=0,
        max=MAX_SEND_DELAY,
        step=0.5,
        unit_of_measurement="s",
        mode=selector.NumberSelectorMode.BOX,
    )
)


def _scan_limits(mode: str) -> tuple[int, int]:
    if mode == MODE_CLOUD:
        return MIN_SCAN_INTERVAL_CLOUD, DEFAULT_SCAN_INTERVAL_CLOUD
    return MIN_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL


def _settings_schema(mode: str, values: dict) -> dict:
    """Campi comuni al wizard e alla pagina Impostazioni."""
    min_scan, default_scan = _scan_limits(mode)
    return {
        vol.Optional(
            CONF_HALF_DEGREES,
            default=values.get(CONF_HALF_DEGREES, DEFAULT_HALF_DEGREES),
        ): bool,
        vol.Optional(
            CONF_HOME_TEMP,
            default=values.get(CONF_HOME_TEMP, DEFAULT_HOME_TEMP),
        ): _TEMP_SELECTOR,
        vol.Optional(
            CONF_AWAY_TEMP,
            default=values.get(CONF_AWAY_TEMP, DEFAULT_AWAY_TEMP),
        ): _TEMP_SELECTOR,
        vol.Optional(
            CONF_SCAN_INTERVAL,
            default=max(min_scan, int(values.get(CONF_SCAN_INTERVAL, default_scan))),
        ): vol.All(vol.Coerce(int), vol.Range(min=min_scan)),
        vol.Optional(
            CONF_SEND_DELAY,
            default=float(values.get(CONF_SEND_DELAY, DEFAULT_SEND_DELAY)),
        ): _DELAY_SELECTOR,
    }


def _settings_from_input(mode: str, user_input: dict) -> dict:
    _, default_scan = _scan_limits(mode)
    return {
        CONF_HALF_DEGREES: user_input.get(CONF_HALF_DEGREES, DEFAULT_HALF_DEGREES),
        CONF_HOME_TEMP: float(user_input.get(CONF_HOME_TEMP, DEFAULT_HOME_TEMP)),
        CONF_AWAY_TEMP: float(user_input.get(CONF_AWAY_TEMP, DEFAULT_AWAY_TEMP)),
        CONF_SCAN_INTERVAL: user_input.get(CONF_SCAN_INTERVAL, default_scan),
        CONF_SEND_DELAY: float(user_input.get(CONF_SEND_DELAY, DEFAULT_SEND_DELAY)),
    }


class WiNetConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._mode: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return WiNetOptionsFlow()

    async def async_step_user(self, user_input=None) -> FlowResult:
        """Step 1: scegli Locale o Cloud."""
        if user_input is not None:
            self._mode = user_input[CONF_MODE]
            if self._mode == MODE_LOCAL:
                return await self.async_step_local()
            return await self.async_step_cloud()

        schema = vol.Schema({
            vol.Required(CONF_MODE, default=MODE_LOCAL): vol.In([MODE_LOCAL, MODE_CLOUD]),
        })
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_local(self, user_input=None) -> FlowResult:
        """Step 2 (Locale): IP, acqua, mezzi gradi, preset, intervallo."""
        errors = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            api = WiNetApi(hass=self.hass, mode=MODE_LOCAL, host=host)
            try:
                await api.get_all()
            except WiNetApiError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during WiNet local config flow")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(
                    title="WiNet Stove (Local)",
                    data={
                        CONF_MODE: MODE_LOCAL,
                        CONF_HOST: host,
                        CONF_HAS_WATER: user_input.get(CONF_HAS_WATER, DEFAULT_HAS_WATER),
                        **_settings_from_input(MODE_LOCAL, user_input),
                    },
                )

        values = user_input or {}
        schema = vol.Schema({
            vol.Required(CONF_HOST, default=values.get(CONF_HOST, vol.UNDEFINED)): str,
            vol.Optional(
                CONF_HAS_WATER, default=values.get(CONF_HAS_WATER, DEFAULT_HAS_WATER)
            ): bool,
            **_settings_schema(MODE_LOCAL, values),
        })
        return self.async_show_form(step_id="local", data_schema=schema, errors=errors)

    async def async_step_cloud(self, user_input=None) -> FlowResult:
        """Step 2 (Cloud): stove_id, mezzi gradi, preset, intervallo."""
        errors = {}

        if user_input is not None:
            stove_id = user_input[CONF_STOVE_ID].strip()
            api = WiNetApi(hass=self.hass, mode=MODE_CLOUD, stove_id=stove_id)
            try:
                await api.get_all()
            except WiNetApiError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during WiNet cloud config flow")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(
                    title="WiNet Stove (Cloud)",
                    data={
                        CONF_MODE: MODE_CLOUD,
                        CONF_STOVE_ID: stove_id,
                        **_settings_from_input(MODE_CLOUD, user_input),
                    },
                )

        values = user_input or {}
        schema = vol.Schema({
            vol.Required(CONF_STOVE_ID, default=values.get(CONF_STOVE_ID, vol.UNDEFINED)): str,
            **_settings_schema(MODE_CLOUD, values),
        })
        return self.async_show_form(step_id="cloud", data_schema=schema, errors=errors)


class WiNetOptionsFlow(config_entries.OptionsFlow):
    """Impostazioni modificabili dopo l'installazione."""

    async def async_step_init(self, user_input=None) -> FlowResult:
        entry = self.config_entry
        mode = entry.data[CONF_MODE]

        if user_input is not None:
            return self.async_create_entry(data=_settings_from_input(mode, user_input))

        current = {
            key: get_option(entry, key)
            for key in (CONF_HALF_DEGREES, CONF_HOME_TEMP, CONF_AWAY_TEMP, CONF_SCAN_INTERVAL, CONF_SEND_DELAY)
            if get_option(entry, key) is not None
        }
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(_settings_schema(mode, current)),
        )
