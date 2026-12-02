from __future__ import annotations

import asyncio
import time

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import WiNetApiError
from .const import (
    DOMAIN, CONF_HAS_WATER, MODE_LOCAL,
    CONF_HALF_DEGREES, DEFAULT_HALF_DEGREES, MIN_AIR_TEMP, MAX_AIR_TEMP, get_option,
)
from .entity import WiNetEntity

DEBOUNCE_SECONDS = 2.0
# Per quanto tempo mostrare il valore richiesto mentre la stufa lo applica.
PENDING_TIMEOUT_SECONDS = 60.0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    api = hass.data[DOMAIN][entry.entry_id]["api"]
    has_water = entry.data.get(CONF_HAS_WATER, False)
    temp_step = 0.5 if get_option(entry, CONF_HALF_DEGREES, DEFAULT_HALF_DEGREES) else 1

    entities: list[NumberEntity] = [
        WiNetSetPowerNumber(coordinator, entry.entry_id, api.mode, api),
        WiNetSetAirTempNumber(coordinator, entry.entry_id, api.mode, api, temp_step),
    ]

    if api.mode == MODE_LOCAL and has_water:
        entities.append(
            WiNetSetWaterTempNumber(coordinator, entry.entry_id, api.mode, api, temp_step)
        )

    async_add_entities(entities)


def _to_float(val) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


class _DebouncedNumberBase(WiNetEntity, NumberEntity):
    """Number con invio debounced e stato ottimistico.

    Il valore richiesto viene mostrato subito (così i pulsanti +/- partono dal
    valore giusto) e resta visibile finché la stufa non lo conferma o finché
    scade PENDING_TIMEOUT_SECONDS.
    """

    def __init__(self, coordinator, entry_id: str, mode: str, api):
        super().__init__(coordinator, entry_id, mode)
        self._api = api
        self._write_lock = asyncio.Lock()
        self._request_id = 0
        self._removed = False
        self._pending_value: float | None = None
        self._pending_until = 0.0

    def _reported_value(self) -> float | None:
        raise NotImplementedError

    async def _send_value(self, value: float) -> None:
        raise NotImplementedError

    def _clamp(self, value: float) -> float:
        step = self.native_step or 1
        value = round(float(value) / step) * step
        return min(max(value, self.native_min_value), self.native_max_value)

    @property
    def native_value(self):
        reported = self._reported_value()
        if self._pending_value is not None:
            if reported == self._pending_value or time.monotonic() > self._pending_until:
                self._pending_value = None
            else:
                return self._pending_value
        return reported

    async def async_will_remove_from_hass(self) -> None:
        self._removed = True
        await super().async_will_remove_from_hass()

    async def async_set_native_value(self, value: float) -> None:
        value = self._clamp(value)
        self._request_id += 1
        request_id = self._request_id

        # Stato ottimistico: la UI mostra subito il nuovo valore.
        self._pending_value = value
        self._pending_until = time.monotonic() + PENDING_TIMEOUT_SECONDS
        self.async_write_ha_state()

        await asyncio.sleep(DEBOUNCE_SECONDS)

        async with self._write_lock:
            if self._removed or request_id != self._request_id:
                return

            # Niente scrittura se la stufa ha già questo valore:
            # la memoria della scheda ha cicli di scrittura limitati.
            if self._reported_value() == value:
                self._pending_value = None
                self.async_write_ha_state()
                return

            try:
                await self._send_value(value)
            except WiNetApiError as err:
                self._pending_value = None
                self.async_write_ha_state()
                raise HomeAssistantError(str(err)) from err

            await self.coordinator.async_request_refresh()


class WiNetSetPowerNumber(_DebouncedNumberBase):
    _attr_name = "WiNet Set Power"
    _attr_icon = "mdi:fire"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 1
    _attr_native_max_value = 5
    _attr_native_step = 1

    def __init__(self, coordinator, entry_id: str, mode: str, api):
        super().__init__(coordinator, entry_id, mode, api)
        self._attr_unique_id = f"{entry_id}_set_power"

    def _reported_value(self):
        val = _to_float(self.coordinator.data.get("power"))
        return None if val is None else int(val)

    async def _send_value(self, value: float) -> None:
        await self._api.set_power(int(value))


class WiNetSetAirTempNumber(_DebouncedNumberBase):
    _attr_name = "WiNet Set Air Temperature"
    _attr_icon = "mdi:thermostat"
    _attr_native_unit_of_measurement = "°C"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = MIN_AIR_TEMP
    _attr_native_max_value = MAX_AIR_TEMP

    def __init__(self, coordinator, entry_id: str, mode: str, api, step: float = 1):
        super().__init__(coordinator, entry_id, mode, api)
        self._attr_unique_id = f"{entry_id}_set_air_temp"
        # Passo scelto nel wizard / in Impostazioni (mezzi gradi sì o no).
        self._attr_native_step = step

    def _reported_value(self):
        val = _to_float(self.coordinator.data.get("setAir"))
        return None if val is None else self._clamp(val)

    async def _send_value(self, value: float) -> None:
        await self._api.set_air_temperature(value)


class WiNetSetWaterTempNumber(_DebouncedNumberBase):
    _attr_name = "WiNet Set Water Temperature"
    _attr_icon = "mdi:water-thermometer"
    _attr_native_unit_of_measurement = "°C"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 40
    _attr_native_max_value = 80

    def __init__(self, coordinator, entry_id: str, mode: str, api, step: float = 1):
        super().__init__(coordinator, entry_id, mode, api)
        self._attr_unique_id = f"{entry_id}_set_water_temp"
        self._attr_native_step = step

    def _reported_value(self):
        val = _to_float(self.coordinator.data.get("setWater"))
        return None if val is None else self._clamp(val)

    async def _send_value(self, value: float) -> None:
        await self._api.set_water_temperature(value)
