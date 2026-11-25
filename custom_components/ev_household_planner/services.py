"""Actions for EV Planner."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr, service

from .const import (
    ATTR_CONFIG_ENTRY_ID,
    ATTR_MODE,
    ATTR_VEHICLE,
    DOMAIN,
    MODES,
    SERVICE_CLIMATE,
    SERVICE_GUEST_CHARGE_NOW,
    SERVICE_GUEST_LOOKUP,
    SERVICE_GUEST_PLAN,
    SERVICE_GUEST_STOP,
    SERVICE_NEW_GUEST,
    SERVICE_RECALCULATE,
    SERVICE_SET_MODE,
    SERVICE_SET_TRIP,
    SET_MODE,
)
from .household import EVPlannerConfigEntry, Household
from .schema import vol

ENTRY_SCHEMA = vol.Schema({vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string})
LOOKUP_SCHEMA = ENTRY_SCHEMA.extend({vol.Optional("license_plate"): vol.All(cv.string, vol.Length(min=1, max=20))})
# What a lookup answers with (GitHub #42). Never the VIN.
LOOKUP_ANSWER = {
    "brand": "car_brand",
    "model": "car_model",
    "variant": "car_variant",
    "model_year": "model_year",
    "fuel_type": "fuel_type",
    "fuel_type_text": "fuel_type_text",
    "battery_capacity": "car_battery_capacity",
    "battery_source": "battery_from",
    "match_score": "match_score",
    "source": "last_source",
}
MODE_SCHEMA = vol.Schema({vol.Required(ATTR_VEHICLE): cv.string, vol.Required(ATTR_MODE): vol.In(MODES)})
TRIP_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_VEHICLE): cv.string,
        # A departure's id from Settings → Departures (also one of your own), or "week".
        vol.Required("trip"): vol.All(cv.string, vol.Length(min=1, max=40)),
        vol.Optional("date"): cv.date,
        vol.Optional("target"): vol.All(vol.Coerce(float), vol.Range(min=10, max=100)),
    }
)
CLIMATE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_VEHICLE): cv.string,
        vol.Optional("on", default=True): cv.boolean,
        vol.Optional("temperature"): vol.All(vol.Coerce(float), vol.Range(min=10, max=32)),
    }
)


def _household(call: ServiceCall) -> Household:
    entry: EVPlannerConfigEntry = service.async_get_config_entry(call.hass, DOMAIN, call.data.get(ATTR_CONFIG_ENTRY_ID))
    return entry.runtime_data


def _vehicle(call: ServiceCall) -> tuple[Household, str]:
    """The household and car of a car device."""
    device = dr.async_get(call.hass).async_get(call.data[ATTR_VEHICLE])
    if device is not None:
        for entry in call.hass.config_entries.async_loaded_entries(DOMAIN):
            household: Household = entry.runtime_data
            for domain, identifier in device.identifiers:
                if domain == DOMAIN and identifier in household.vehicles:
                    return household, identifier
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="car_not_found")


async def _async_recalculate(call: ServiceCall) -> None:
    await _household(call).async_recalculate(force=True)


async def _async_set_mode(call: ServiceCall) -> None:
    household, vehicle_id = _vehicle(call)
    await household.async_set_vehicle(vehicle_id, {SET_MODE: call.data[ATTR_MODE]})


async def _async_set_trip(call: ServiceCall) -> None:
    household, vehicle_id = _vehicle(call)
    kind = call.data["trip"]
    await household.async_set_trip(
        vehicle_id, None if kind == "week" else kind, day=call.data.get("date"), target=call.data.get("target")
    )


async def _async_climate(call: ServiceCall) -> None:
    household, vehicle_id = _vehicle(call)
    await household.async_climate(vehicle_id, call.data["on"], call.data.get("temperature"))


async def _async_guest_lookup(call: ServiceCall) -> ServiceResponse:
    """Look the guest car up; with a ``license_plate``, look that plate up and write nothing to the guest car."""
    guest = _household(call).guest
    plate = call.data.get("license_plate")
    if plate:
        found = await guest.async_find(plate)
    else:
        await guest.async_lookup()
        found = guest.results
    if not call.return_response:
        return None
    return {name: found.get(key) for name, key in LOOKUP_ANSWER.items()}


async def _async_guest_plan(call: ServiceCall) -> None:
    await _household(call).guest.async_calculate()


async def _async_guest_charge_now(call: ServiceCall) -> None:
    await _household(call).guest.async_charge_now()


async def _async_guest_stop(call: ServiceCall) -> None:
    await _household(call).guest.async_stop_charging()


async def _async_new_guest(call: ServiceCall) -> None:
    await _household(call).guest.async_new_guest()


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    hass.services.async_register(DOMAIN, SERVICE_RECALCULATE, _async_recalculate, schema=ENTRY_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_SET_MODE, _async_set_mode, schema=MODE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_SET_TRIP, _async_set_trip, schema=TRIP_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_CLIMATE, _async_climate, schema=CLIMATE_SCHEMA)
    hass.services.async_register(
        DOMAIN,
        SERVICE_GUEST_LOOKUP,
        _async_guest_lookup,
        schema=LOOKUP_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(DOMAIN, SERVICE_GUEST_PLAN, _async_guest_plan, schema=ENTRY_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_GUEST_CHARGE_NOW, _async_guest_charge_now, schema=ENTRY_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_GUEST_STOP, _async_guest_stop, schema=ENTRY_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_NEW_GUEST, _async_new_guest, schema=ENTRY_SCHEMA)
