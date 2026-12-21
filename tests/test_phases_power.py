"""A car that charges at under 4 kW is on one phase (rule 38, GitHub #55, 2.5.2b33).

AndersV209's plug-in hybrid (8 kWh, 3.6 kW, phases on Auto) is at a charger whose own meter never moves. Since 2.5.2b31
a car's phases are learned only from starts its charger's meter shows (rule 32), so this car could learn nothing, and
it was counted on the place's three phases: its 16 A were taken for 5 A on each, the bug of #49 back. Three phases
cannot go below about 4.1 kW (3 x 6 A), so a car that charges at less is on one.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import (
    NIGHT,
    TESLA,
    carport_data,
    charger_sub,
    entry_with,
    set_prices,
    set_tesla,
    settle,
    tesla_data,
    vehicle_sub,
)

L1, L2, L3 = "sensor.house_l1", "sensor.house_l2", "sensor.house_l3"
CAR_KW = "sensor.phev_power"
AMPS = "number.carport_current"
OPTIONS = {
    "supply_limit": 25,
    "supply_phases": "3",
    "supply_meter": [L1, L2, L3],
    "supply_guard": True,
    "supply_margin": 1,
    "supply_reserve": 6,
}


def _entry(charge_power: float = 3.6) -> MockConfigEntry:
    # The charger has an energy meter that stands still, and no power meter: no start it shows can be told.
    return entry_with(
        charger_sub(carport_data(power=11.0, current_entity=AMPS)),
        vehicle_sub(
            TESLA,
            "Plug-in",
            tesla_data(power_entity=CAR_KW, charge_power=charge_power, battery_capacity=8.0, imported_speed=None),
        ),
        options=OPTIONS,
    )


async def _setup(hass: HomeAssistant, freezer: FrozenDateTimeFactory, entry: MockConfigEntry) -> Any:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    return entry.runtime_data


def _house(hass: HomeAssistant, l1: float, l2: float, l3: float) -> None:
    for entity, value in ((L1, l1), (L2, l2), (L3, l3)):
        hass.states.async_set(entity, str(value), {"unit_of_measurement": "A"})


async def test_a_car_under_4_kw_on_auto_is_one_phase_and_the_guard_counts_its_16_a_on_one(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """Anders' setup: 3.6 kW, Auto, the charger's meter never moves. The car is on one phase: its 3.6 kW are about
    16 A on the phase it charges on (the busiest), not 5 A on each; and a car held at 10 A by the guard charges at
    2.3 kW, not 6.9."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=40, charging=True)
    hass.states.async_set(CAR_KW, "3.6", {"unit_of_measurement": "kW"})
    hass.states.async_set(AMPS, "16", {"min": 6, "max": 16})
    _house(hass, 4.0 + 15.7, 3.0, 2.5)
    household = await _setup(hass, freezer, _entry())
    supply = household.supply
    car = household.vehicles[TESLA]
    assert car.settings.get("phases", "auto") == "auto"
    assert supply.seen_phases(car) is None, "nothing could be learned"
    assert supply.car_phases(car) == 1
    channels = [channel for channel in supply.channels(dt_util.now()) if channel.vehicle is car]
    assert len(channels) == 1
    assert 15.0 < channels[0].draw < 16.5, channels[0].draw
    per = supply._house_phases(channels)
    assert per is not None
    loads, drawn = per
    assert round(drawn[0], 1) == round(channels[0].draw, 1) and drawn[1] == drawn[2] == 0.0
    assert [round(value, 1) for value in loads] == [4.0, 3.0, 2.5]

    # The guard holds it at 10 A: 10 A on one phase.
    hass.states.async_set(AMPS, "10", {"min": 6, "max": 16})
    await hass.async_block_till_done()
    held = supply.held_kw(car)
    assert held is not None and abs(held - 2.3) < 0.01, held


async def test_the_cars_own_setting_and_three_starts_go_first_and_a_car_of_4_kw_or_more_is_the_places(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """The order: the car's own setting; on Auto, three starts alike; then under 4 kW one phase; else the place's.
    A learned power counts before the setup's."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=40)
    hass.states.async_set(AMPS, "16", {"min": 6, "max": 16})
    _house(hass, 4.0, 3.0, 2.5)
    household = await _setup(hass, freezer, _entry())
    supply = household.supply
    car = household.vehicles[TESLA]
    assert supply.car_phases(car) == 1
    car.phases_seen = {"phases": 3, "phase": None, "count": 3, "by": "charger"}
    assert supply.car_phases(car) == 3, "three starts alike go before the power"
    car.phases_seen = None
    await household.async_set_vehicle(TESLA, {"phases": "3"})
    await settle(hass, freezer)
    assert supply.car_phases(car) == 3, "the car's own setting first"
    await household.async_set_vehicle(TESLA, {"phases": "auto"})
    await settle(hass, freezer)
    car.learned.power = 7.2
    assert supply.car_phases(car) == 3, "a learned 7.2 kW is not one phase"
    car.learned.power = 3.5
    assert supply.car_phases(car) == 1


async def test_a_car_of_11_kw_is_the_places_three_phases(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """As before 2.5.2b33: a car set up at 11 kW with nothing learned is on the place's phases."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=40)
    hass.states.async_set(AMPS, "16", {"min": 6, "max": 16})
    _house(hass, 4.0, 3.0, 2.5)
    household = await _setup(hass, freezer, _entry(charge_power=11.0))
    assert household.supply.car_phases(household.vehicles[TESLA]) == 3
