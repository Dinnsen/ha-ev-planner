"""A pause at 0 A stands until EV Planner gives the current back itself (PLANREGLER regel 33, 2.5.2b35).

Frank, EVP-UXAM: a Zaptec (its switch ends the session, so a pause is 0 A) at a place with a fuse limit. The supply's
rest put the charger back at 16 A because it drew nothing, the pause set it to 0 A again: 2,346 times in eight hours.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import (
    CABLE,
    CARPORT,
    NIGHT,
    TESLA,
    SwitchCalls,
    carport_data,
    charger_sub,
    entry_with,
    move,
    set_prices,
    set_tesla,
    settle,
    tesla_data,
    vehicle_sub,
)

METER = "sensor.house_current"
NUMBER = "input_number.carport_max_current"
GUARD = {"supply_limit": 25, "supply_phases": "3", "supply_meter": [METER], "supply_guard": True}
LIMIT = {"supply_limit": 25, "supply_phases": "3"}


async def _zaptec(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, options: dict[str, Any]
) -> MockConfigEntry:
    switch = (
        er.async_get(hass)
        .async_get_or_create("switch", "zaptec", "z1_charger_operation_mode", suggested_object_id="carport_charging")
        .entity_id
    )

    async def record(call: ServiceCall) -> None:
        hass.states.async_set(call.data[ATTR_ENTITY_ID], str(call.data["value"]), {"min": 0, "max": 16})

    hass.services.async_register("input_number", "set_value", record)
    hass.states.async_set(switch, "on")
    hass.states.async_set(NUMBER, "16", {"min": 0, "max": 16})
    hass.states.async_set(METER, "3", {"unit_of_measurement": "A"})
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    entry = entry_with(
        charger_sub(carport_data(switch_entity=switch, current_entity=NUMBER)),
        vehicle_sub(TESLA, "Tesla", tesla_data(control="charger", control_entity=None)),
        options=options,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    return entry


def _amps(entry: MockConfigEntry) -> list[tuple[float, str]]:
    return [(float(e["amps"]), e["why"]) for e in entry.runtime_data.events.since() if e["kind"] == "current"]


async def _minutes(hass: HomeAssistant, freezer: FrozenDateTimeFactory, n: int) -> None:
    for minute in range(n):
        hass.states.async_set(METER, str(3 + minute % 3), {"unit_of_measurement": "A"})
        await move(hass, freezer, dt_util.now() + timedelta(minutes=1))


@pytest.mark.parametrize("options", [GUARD, LIMIT], ids=["guard", "limit"])
async def test_a_pause_at_0_a_stands_and_the_current_comes_back_once(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls, options: dict[str, Any]
) -> None:
    entry = await _zaptec(hass, now, freezer, options)
    household = entry.runtime_data
    charger = household.chargers[CARPORT]
    # Waiting for the night's prices: paused at 0 A, once, and it stays so for half an hour.
    await _minutes(hass, freezer, 30)
    assert _amps(entry) == [(0.0, "pause")]
    assert charger.held and household.vehicles[TESLA].paused_by == "current"
    assert hass.states.get(NUMBER).state == "0.0"

    # Charge now: the current comes back, and the pause is over.
    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    await settle(hass, freezer)
    assert _amps(entry)[-1][0] >= 6 and not charger.held
    sent = len(_amps(entry))
    await _minutes(hass, freezer, 10)
    assert all(amps >= 6 for amps, _why in _amps(entry)[sent:])

    # Smart again, then the cable out: the charger gets its current back once, and is left so.
    await move(hass, freezer, dt_util.now() + timedelta(minutes=16))
    await household.async_set_vehicle(TESLA, {"mode": "smart"})
    await settle(hass, freezer)
    assert _amps(entry)[-1] == (0.0, "pause") and charger.held
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    await _minutes(hass, freezer, 20)
    assert not charger.held
    after = [amps for amps, _why in _amps(entry)]
    assert after[-1] == 16.0
    assert after.count(0.0) == 2, "one pause each time, never sent again and again"


async def test_a_charger_with_no_car_still_rests_at_its_full_current(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await _zaptec(hass, now, freezer, GUARD)
    assert _amps(entry) == [(0.0, "pause")]
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    await _minutes(hass, freezer, 5)
    assert _amps(entry) == [(0.0, "pause"), (16.0, "release")]
    # Someone else turns the empty charger down: the rest gives it its full current again, once.
    hass.states.async_set(NUMBER, "6", {"min": 0, "max": 16})
    await _minutes(hass, freezer, 5)
    assert _amps(entry) == [(0.0, "pause"), (16.0, "release"), (16.0, "rest")]
    assert not entry.runtime_data.chargers[CARPORT].held
