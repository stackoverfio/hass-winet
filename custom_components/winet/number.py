from __future__ import annotations

import asyncio
import logging
import time

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later

from .api import WiNetApiError
from .const import (
    DOMAIN, CONF_HAS_WATER, MODE_LOCAL,
    CONF_HALF_DEGREES, DEFAULT_HALF_DEGREES, MIN_AIR_TEMP, MAX_AIR_TEMP, get_option,
    CONF_SEND_DELAY, DEFAULT_SEND_DELAY, MAX_SEND_DELAY,
)
from .entity import WiNetEntity

_LOGGER = logging.getLogger(__name__)

# Per quanto tempo mostrare il valore richiesto mentre la stufa lo applica.
# Alcune stufe impiegano decine di secondi a riportare il nuovo setpoint:
# finché non scade, la UI resta sul valore richiesto (niente sfarfallio).
PENDING_TIMEOUT_SECONDS = 90.0
# Verifica dopo l'invio: letture periodiche per vedere se la stufa ha applicato.
VERIFY_DELAY_SECONDS = 3.0
VERIFY_DELAY_SECONDS_CLOUD = 10.0
# Se dopo questo tempo la stufa non conferma, si reinvia una sola volta.
RESEND_AFTER_SECONDS = 30.0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    api = hass.data[DOMAIN][entry.entry_id]["api"]
    has_water = entry.data.get(CONF_HAS_WATER, False)
    temp_step = 0.5 if get_option(entry, CONF_HALF_DEGREES, DEFAULT_HALF_DEGREES) else 1
    try:
        delay = float(get_option(entry, CONF_SEND_DELAY, DEFAULT_SEND_DELAY))
    except (TypeError, ValueError):
        delay = DEFAULT_SEND_DELAY
    delay = min(max(delay, 0.0), MAX_SEND_DELAY)

    entities: list[NumberEntity] = [
        WiNetSetPowerNumber(coordinator, entry.entry_id, api.mode, api),
        WiNetSetAirTempNumber(coordinator, entry.entry_id, api.mode, api, temp_step),
    ]

    if api.mode == MODE_LOCAL and has_water:
        entities.append(
            WiNetSetWaterTempNumber(coordinator, entry.entry_id, api.mode, api, temp_step)
        )

    for entity in entities:
        entity.send_delay = delay
    async_add_entities(entities)


def _to_float(val) -> float | None:
    if val is None:
        return None
    if isinstance(val, str):
        val = val.strip().replace(",", ".")
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


class _DebouncedNumberBase(WiNetEntity, NumberEntity):
    """Number con invio debounced, stato ottimistico e verifica.

    Il valore richiesto viene mostrato subito (così i pulsanti +/- partono dal
    valore giusto). Dopo l'invio si rilegge la stufa: se non conferma il
    valore lo si reinvia una volta; se ancora non lo applica, la UI torna al
    valore reale e nel log compare un avviso (prima restava il valore
    ottimistico e sembrava che la stufa l'avesse ricevuto).
    """

    def __init__(self, coordinator, entry_id: str, mode: str, api):
        super().__init__(coordinator, entry_id, mode)
        self._api = api
        self._write_lock = asyncio.Lock()
        self._request_id = 0
        self._removed = False
        self._pending_value: float | None = None
        self._pending_until = 0.0
        self._unsub_expire = None
        self.send_delay = DEFAULT_SEND_DELAY

    def _raw_reported(self) -> float | None:
        """Valore riportato dalla stufa, senza arrotondamenti."""
        raise NotImplementedError

    def _reported_value(self) -> float | None:
        raw = self._raw_reported()
        return None if raw is None else self._clamp(raw)

    async def _send_value(self, value: float) -> None:
        raise NotImplementedError

    def _clamp(self, value: float) -> float:
        step = self.native_step or 1
        value = round(float(value) / step) * step
        return min(max(value, self.native_min_value), self.native_max_value)

    def _confirmed(self, value: float) -> bool:
        raw = self._raw_reported()
        return raw is not None and abs(raw - value) < 0.01

    @property
    def native_value(self):
        if self._pending_value is not None:
            if self._confirmed(self._pending_value) or time.monotonic() > self._pending_until:
                self._clear_pending()
            else:
                return self._pending_value
        return self._reported_value()

    def _clear_pending(self) -> None:
        self._pending_value = None
        if self._unsub_expire:
            self._unsub_expire()
            self._unsub_expire = None

    @callback
    def _pending_expired(self, _now) -> None:
        self._unsub_expire = None
        if self._pending_value is None:
            return
        _LOGGER.warning(
            "%s: la stufa non ha applicato il valore %s (riporta %s)",
            self.entity_id, self._pending_value, self._raw_reported(),
        )
        self._pending_value = None
        self.async_write_ha_state()

    async def async_will_remove_from_hass(self) -> None:
        self._removed = True
        self._clear_pending()
        await super().async_will_remove_from_hass()

    async def async_set_native_value(self, value: float) -> None:
        value = self._clamp(value)
        self._request_id += 1
        request_id = self._request_id

        # Stato ottimistico: la UI mostra subito il nuovo valore.
        self._clear_pending()
        self._pending_value = value
        self._pending_until = time.monotonic() + PENDING_TIMEOUT_SECONDS
        self._unsub_expire = async_call_later(
            self.hass, PENDING_TIMEOUT_SECONDS, self._pending_expired
        )
        self.async_write_ha_state()

        if self.send_delay > 0:
            await asyncio.sleep(self.send_delay)

        async with self._write_lock:
            if self._removed or request_id != self._request_id:
                return

            # Niente scrittura se la stufa ha già esattamente questo valore
            # (confronto sul dato grezzo, non arrotondato): la memoria della
            # scheda ha cicli di scrittura limitati. La cache può essere
            # vecchia di un polling, quindi la si rilegge solo quando dice
            # "già impostato": nel caso normale si invia subito.
            if self._confirmed(value):
                await self.coordinator.async_refresh()
                if self._removed or request_id != self._request_id:
                    return
            if self._confirmed(value):
                _LOGGER.debug("%s: la stufa ha già %s, nessun invio", self.entity_id, value)
                self._clear_pending()
                self.async_write_ha_state()
                return

            try:
                await self._send_value(value)
            except WiNetApiError as err:
                _LOGGER.warning("%s: invio di %s fallito: %s", self.entity_id, value, err)
                self._clear_pending()
                self.async_write_ha_state()
                raise HomeAssistantError(str(err)) from err

        # Verifica in background: la chiamata di servizio non resta appesa.
        self.hass.async_create_background_task(
            self._async_verify(value, request_id), f"{self.entity_id} verify"
        )

    async def _async_verify(self, value: float, request_id: int) -> None:
        delay = VERIFY_DELAY_SECONDS if self._mode == MODE_LOCAL else VERIFY_DELAY_SECONDS_CLOUD
        started = time.monotonic()
        resent = False
        while time.monotonic() - started < PENDING_TIMEOUT_SECONDS - delay:
            await asyncio.sleep(delay)
            if self._removed or request_id != self._request_id:
                return
            await self.coordinator.async_refresh()
            if self._confirmed(value):
                _LOGGER.debug(
                    "%s: valore %s confermato dalla stufa dopo %.0f s",
                    self.entity_id, value, time.monotonic() - started,
                )
                if self._pending_value == value:
                    self._clear_pending()
                    self.async_write_ha_state()
                return
            if not resent and time.monotonic() - started >= RESEND_AFTER_SECONDS:
                resent = True
                _LOGGER.info(
                    "%s: la stufa non riporta ancora %s (riporta %s), reinvio",
                    self.entity_id, value, self._raw_reported(),
                )
                async with self._write_lock:
                    if request_id != self._request_id:
                        return
                    try:
                        await self._send_value(value)
                    except WiNetApiError as err:
                        _LOGGER.warning(
                            "%s: reinvio di %s fallito: %s", self.entity_id, value, err
                        )
        # Il ritorno al valore reale lo fa il timer di PENDING_TIMEOUT_SECONDS.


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

    def _raw_reported(self):
        return _to_float(self.coordinator.data.get("power"))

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

    def _raw_reported(self):
        return _to_float(self.coordinator.data.get("setAir"))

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

    def _raw_reported(self):
        return _to_float(self.coordinator.data.get("setWater"))

    async def _send_value(self, value: float) -> None:
        await self._api.set_water_temperature(value)
