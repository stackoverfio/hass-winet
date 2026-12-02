"""Pulsanti preset "A casa" / "Fuori casa"."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    CONF_HOME_TEMP, DEFAULT_HOME_TEMP,
    CONF_AWAY_TEMP, DEFAULT_AWAY_TEMP,
    get_option,
)
from .entity import WiNetEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    mode = hass.data[DOMAIN][entry.entry_id]["api"].mode
    async_add_entities([
        WiNetPresetButton(
            coordinator, entry.entry_id, mode, "preset_home", "WiNet A casa",
            "mdi:home-thermometer",
            float(get_option(entry, CONF_HOME_TEMP, DEFAULT_HOME_TEMP)),
        ),
        WiNetPresetButton(
            coordinator, entry.entry_id, mode, "preset_away", "WiNet Fuori casa",
            "mdi:home-export-outline",
            float(get_option(entry, CONF_AWAY_TEMP, DEFAULT_AWAY_TEMP)),
        ),
    ])


class WiNetPresetButton(WiNetEntity, ButtonEntity):
    """Imposta il setpoint aria al valore del preset.

    Passa dall'entità number del setpoint, così vale lo stesso debounce e
    non si scrive nulla se la stufa ha già quel valore.
    """

    def __init__(self, coordinator, entry_id, mode, key, name, icon, temperature):
        super().__init__(coordinator, entry_id, mode)
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_name = name
        self._attr_icon = icon
        self._temperature = temperature
        self._attr_extra_state_attributes = {"temperature": temperature}

    async def async_press(self) -> None:
        target = er.async_get(self.hass).async_get_entity_id(
            "number", DOMAIN, f"{self._entry_id}_set_air_temp"
        )
        if not target:
            raise HomeAssistantError("Entità setpoint WiNet non trovata")
        await self.hass.services.async_call(
            "number", "set_value",
            {"entity_id": target, "value": self._temperature},
            blocking=False,
        )
