"""EV Planner: cheap charging for the household's own cars, and for guests."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, device_registry as dr, entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from . import migration, places
from .checks import STORAGE_KEY as CHECKS_STORAGE_KEY
from .const import DOMAIN, PLATFORMS, STORAGE_KEY, STORAGE_VERSION
from .events import EVENTS_STORAGE_KEY, async_capture_logs
from .help import STORAGE_KEY as HELP_STORAGE_KEY
from .household import EVPlannerConfigEntry, Household
from .insight import INSIGHT_STORAGE_KEY
from .panel import async_register_panel, async_unregister_panel
from .selftest import STORAGE_KEY as SELFTEST_STORAGE_KEY
from .services import async_setup_services
from .websocket import async_register_websocket

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# Entities of older versions that are gone, by the end of their unique id.
RETIRED_ENTITIES = ("_charging_efficiency",)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions and the panel's websocket commands."""
    async_setup_services(hass)
    async_register_websocket(hass)
    async_capture_logs()
    return True


async def async_setup_entry(hass: HomeAssistant, entry: EVPlannerConfigEntry) -> bool:
    """Set up the household with its cars, chargers and guest."""
    # A household moved from EV Planner 1.x (domain ev_planner): take over its data and entities first.
    await migration.async_take_over(hass, entry)
    await migration.async_check_old_files(hass)
    _remove_retired_entities(hass, entry)
    # The home is a place of its own; a household from before that gets one, with its settings.
    places.async_ensure_home(hass, entry)
    household = Household(hass, entry)
    await household.async_initialize()
    entry.runtime_data = household
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Cars and chargers are subentries: adding, changing or removing one reloads the household.
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    await async_register_panel(hass)
    return True


def _remove_retired_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove entities that an update has made unused, so none is left unavailable."""
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id.endswith(RETIRED_ENTITIES):
            registry.async_remove(entity.entity_id)


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: EVPlannerConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_shutdown()
        if not [other for other in hass.config_entries.async_loaded_entries(DOMAIN) if other is not entry]:
            async_unregister_panel(hass)
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove the stored settings, plans and history with the household."""
    store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY.format(entry_id=entry.entry_id))
    await store.async_remove()
    await Store(hass, 1, EVENTS_STORAGE_KEY.format(entry_id=entry.entry_id)).async_remove()
    await Store(hass, 1, INSIGHT_STORAGE_KEY.format(entry_id=entry.entry_id)).async_remove()
    await Store(hass, 1, SELFTEST_STORAGE_KEY.format(entry_id=entry.entry_id)).async_remove()
    await Store(hass, 1, CHECKS_STORAGE_KEY.format(entry_id=entry.entry_id)).async_remove()
    await Store(hass, 1, HELP_STORAGE_KEY.format(entry_id=entry.entry_id)).async_remove()


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: EVPlannerConfigEntry, device: dr.DeviceEntry
) -> bool:
    """A car or charger device can be removed once its subentry is gone."""
    household = entry.runtime_data
    known = {*household.vehicles, *household.chargers, f"{entry.entry_id}_guest", entry.entry_id}
    return not any(identifier[1] in known for identifier in device.identifiers if identifier[0] == DOMAIN)
