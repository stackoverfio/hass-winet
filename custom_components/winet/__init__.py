from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .dashboard import async_setup_dashboard
from .api import WiNetApi, WiNetApiError
from .const import (
    DOMAIN,
    CONF_MODE,
    CONF_HOST,
    CONF_STOVE_ID,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    MODE_CLOUD,
    MIN_SCAN_INTERVAL_CLOUD,
    DEFAULT_SCAN_INTERVAL_CLOUD,
    get_option,
)

LOGGER = logging.getLogger(__name__)
PLATFORMS = ["sensor", "switch", "number", "button"]


async def async_setup(hass, config):
    await async_setup_dashboard(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    mode = entry.data[CONF_MODE]
    if mode == MODE_CLOUD:
        min_scan, default_scan = MIN_SCAN_INTERVAL_CLOUD, DEFAULT_SCAN_INTERVAL_CLOUD
    else:
        min_scan, default_scan = MIN_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
    scan_interval = get_option(entry, CONF_SCAN_INTERVAL, default_scan)
    if not isinstance(scan_interval, int) or scan_interval < min_scan:
        scan_interval = max(min_scan, scan_interval) if isinstance(scan_interval, int) else default_scan

    api = WiNetApi(
        hass=hass,
        mode=mode,
        host=entry.data.get(CONF_HOST),
        stove_id=entry.data.get(CONF_STOVE_ID),
    )

    async def _async_update_data():
        try:
            return await api.get_all()
        except WiNetApiError as err:
            raise UpdateFailed(str(err)) from err

    coordinator = DataUpdateCoordinator(
        hass,
        LOGGER,
        name="winet",
        update_method=_async_update_data,
        update_interval=timedelta(seconds=scan_interval),
    )

    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "api": api,
        "coordinator": coordinator,
    }

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Le modifiche da Impostazioni ricaricano l'integrazione.
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok
