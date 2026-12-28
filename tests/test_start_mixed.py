"""Two cars told to charge in the same minute behind the fuse with the guard: one whose current is set and one that
can only be switched on and off (the review of 2.5.2b40). Each is decided before any is carried out, so the second
must see the room the first was given: with room for one, the second waits, whichever of the two comes first."""

from __future__ import annotations

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentryDataWithId
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import (
    NIGHT,
    TESLA,
    SwitchCalls,
    carport_data,
    charger_sub,
    entry_with,
    set_prices,
    set_tesla,
    settle,
    tesla_data,
    vehicle_sub,
)
from .test_finish_begun import GARAGE, GUARD, METER, SKODA, SKODA_CABLE, SKODA_CHARGING, _zaptec


async def _mixed(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, limit: float = 25
) -> MockConfigEntry:
    """The Tesla's charger has a current (carport), the Skoda's can only be switched (garage); 16 A each, a 25 A
    fuse, 3 A in the house, the meter and the guard."""

    async def record(call: ServiceCall) -> None:
        hass.states.async_set(call.data[ATTR_ENTITY_ID], str(call.data["value"]), {"min": 0, "max": 16})

    hass.services.async_register("input_number", "set_value", record)
    carport_switch, carport_current = _zaptec(hass, "carport")
    garage_switch, _garage_current = _zaptec(hass, "garage")
    hass.states.async_set(METER, "3", {"unit_of_measurement": "A"})
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=40)
    hass.states.async_set("sensor.skoda_battery", "76", {"unit_of_measurement": "%"})
    hass.states.async_set(SKODA_CABLE, "off")
    hass.states.async_set(SKODA_CHARGING, "off")
    skoda = tesla_data(
        battery_capacity=55.0,
        soc_entity="sensor.skoda_battery",
        target_entity=None,
        connected_entity=SKODA_CABLE,
        charging_entity=SKODA_CHARGING,
        control="charger",
        control_entity=None,
        charger=GARAGE,
        charge_power=11.0,
    )
    entry = entry_with(
        charger_sub(carport_data(switch_entity=carport_switch, current_entity=carport_current)),
        ConfigSubentryDataWithId(
            data=carport_data(switch_entity=garage_switch),
            subentry_id=GARAGE,
            subentry_type="charger",
            title="Garage",
            unique_id=None,
        ),
        vehicle_sub(TESLA, "Tesla", tesla_data(control="charger", control_entity=None, charge_power=11.0)),
        vehicle_sub(SKODA, "Skoda", skoda),
        options={**GUARD, "supply_limit": limit},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    household = entry.runtime_data
    for vid in (TESLA, SKODA):
        await household.async_set_vehicle(vid, {"continuous": True, "target_soc": 90})
    await settle(hass, freezer)
    return entry


@pytest.mark.parametrize("first", [TESLA, SKODA])
async def test_a_switched_car_and_a_set_car_at_once_with_room_for_one(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls, first: str
) -> None:
    entry = await _mixed(hass, now, freezer)
    household = entry.runtime_data
    hass.states.async_set(SKODA_CABLE, "on")
    await settle(hass, freezer)
    hass.states.async_set("input_number.carport_current", "0", {"min": 0, "max": 16})
    if first == SKODA:
        household.vehicles = {SKODA: household.vehicles[SKODA], TESLA: household.vehicles[TESLA]}
    real = household.async_recalculate

    async def later(**_kwargs: object) -> None:
        return None

    household.async_recalculate = later  # type: ignore[method-assign]
    for vid in (TESLA, SKODA):
        await household.async_set_vehicle(vid, {"mode": "charge_now"})
    household.async_recalculate = real  # type: ignore[method-assign]
    await household.async_recalculate(force=True)
    await hass.async_block_till_done()
    told = {vid: vehicle.decision.control for vid, vehicle in household.vehicles.items()}
    assert told[first] == "charge"
    assert sorted(told.values()) == ["charge", "pause"], told
    tesla = float(hass.states.get("input_number.carport_current").state) if told[TESLA] == "charge" else 0.0
    skoda = 16.0 if told[SKODA] == "charge" else 0.0
    assert tesla + skoda + 3 <= 25
    # The meter then shows the car that started (its own sensor may say so later): the other still waits.
    hass.states.async_set(METER, str(3 + skoda), {"unit_of_measurement": "A"})
    await settle(hass, freezer)
    assert {vid: vehicle.decision.control for vid, vehicle in household.vehicles.items()} == told


@pytest.mark.parametrize(("limit", "meter"), [(40, 19), (25, 3)])
async def test_a_car_told_before_that_draws_nothing_yet_keeps_no_room(
    hass: HomeAssistant,
    now: datetime,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    limit: float,
    meter: float,
) -> None:
    """The second review of 2.5.2b40: the switched Skoda was told to charge minutes before, and its own sensor does
    not say it charges (its cloud is behind, with the meter showing its 16 A; or it draws nothing). The Tesla told
    now starts at once, as before: only a car told in the same minute has its room kept."""
    entry = await _mixed(hass, now, freezer, limit)
    household = entry.runtime_data
    hass.states.async_set(SKODA_CABLE, "on")
    await settle(hass, freezer)
    hass.states.async_set("input_number.carport_current", "0", {"min": 0, "max": 16})
    await household.async_set_vehicle(SKODA, {"mode": "charge_now"})
    await settle(hass, freezer)
    assert household.vehicles[SKODA].decision.control == "charge"
    hass.states.async_set(METER, str(meter), {"unit_of_measurement": "A"})
    freezer.tick(timedelta(minutes=2))
    await settle(hass, freezer)
    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    await settle(hass, freezer)
    assert household.vehicles[TESLA].decision.control == "charge", household.vehicles[TESLA].decision
