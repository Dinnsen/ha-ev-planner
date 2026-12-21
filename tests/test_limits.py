"""The car's and the charger's real limits are planned with (GitHub #59, korsgaard; rule 39, 2.5.2b33).

Two nights in korsgaard's household:
- The Volvo EX40 (82 kWh, 11 kW, DEFA 11 kW on three phases) was set down to 10 A in its app: 6.9 kW, about 8 %/h. The
  plan used what it had learned at full power (9.35 kW, 12.3 %/h) and was 30-35 % too short. Volvo's own limit is a
  sensor that can only be read.
- The Micra charged on the dé charger (3.7 kW, one phase), whose current setting goes to 10 A at the most: 2.1-2.3 kW
  all night. The plan used 3.7 kW, and the car reached 55 % instead of 90 %.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.learning import ChargeMeter, Learned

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

LIMIT_SENSOR = "sensor.volvo_ex40_charging_limit"
DE_AMPS = "number.de_ev_charger_current_setpoint"


async def _setup(hass: HomeAssistant, freezer: FrozenDateTimeFactory, entry: MockConfigEntry) -> Any:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    return entry.runtime_data


def _hours(plan: Any) -> float:
    return sum((seg["end"] - seg["start"]).total_seconds() for seg in plan.segments) / 3600


async def test_the_volvo_set_to_10_a_in_its_app_is_planned_at_10_a(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """The Volvo's own limit, a sensor: 10 A on three phases is 6.9 kW, and the speed learned at the full 11 kW is
    10/16 of it. The plan is long enough at the 8 %/h it really charges at; before, at 12.3 %/h, it was a third short."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=30, limit=90)
    hass.states.async_set(LIMIT_SENSOR, "32", {"unit_of_measurement": "A"})
    entry = entry_with(
        charger_sub(carport_data(power=11.0)),
        vehicle_sub(
            TESLA,
            "Volvo EX40",
            tesla_data(battery_capacity=82.0, charge_power=11.0, imported_speed=None, car_current_limit=LIMIT_SENSOR),
        ),
    )
    household = await _setup(hass, freezer, entry)
    volvo = household.vehicles[TESLA]
    # What it had learned at full power, before 2.5.2b33.
    volvo.learned = Learned(speed=12.3, speed_count=6, power=9.35, power_count=6, basis=volvo.basis)
    await household.async_set_vehicle(TESLA, {"ready_by": "07:00"})
    await settle(hass, freezer)
    assert household.vehicle_power(volvo) == 9.35
    assert abs(volvo.charge_speed(9.35)[0] - 12.3) < 0.01, "at 32 A nothing is changed"
    full = volvo.plan
    assert full is not None

    hass.states.async_set(LIMIT_SENSOR, "10", {"unit_of_measurement": "A"})
    await household.async_recalculate(force=True)
    await settle(hass, freezer)
    power = household.vehicle_power(volvo)
    assert abs(power - 6.9) < 0.01, power
    speed = volvo.charge_speed(power)[0]
    assert abs(speed - 12.3 * 6.9 / 11.0) < 0.05, speed
    plan = volvo.plan
    assert plan is not None and not plan.short
    need = 90 - 30
    assert _hours(plan) * 8.0 >= need, (_hours(plan), need / 8.0)
    assert _hours(full) * 8.0 < need, "at 12.3 %/h it was too short"
    # The joint plan and the guard count it at 10 A, not 16.
    assert household.supply.full_amps(volvo) == 10.0
    # Its speed was learned at 11 kW: kept, only added.
    assert volvo.learned.speed_at == 11.0 and volvo.learned.speed == 12.3 and volvo.learned.power == 9.35


async def test_the_micra_on_the_de_charger_is_planned_at_what_its_current_setting_allows(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """The dé charger (3.7 kW, one phase) whose current setting goes to 10 A: 2.3 kW, not 3.7. The night's plan for
    45 -> 90 % of 40 kWh is long enough at the 2.1-2.3 kW it gives; a power learned at the DEFA (6.5 kW) is capped
    by it too."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=45, limit=90)
    hass.states.async_set(DE_AMPS, "10", {"min": 6, "max": 10, "unit_of_measurement": "A"})
    entry = entry_with(
        charger_sub(carport_data(power=3.7, current_entity=DE_AMPS)),
        vehicle_sub(TESLA, "Micra", tesla_data(battery_capacity=40.0, charge_power=11.0, imported_speed=None)),
    )
    household = await _setup(hass, freezer, entry)
    micra = household.vehicles[TESLA]
    await household.async_set_vehicle(TESLA, {"ready_by": "06:45"})
    await settle(hass, freezer)
    assert household.supply.charger_phases(micra) == 1
    power = household.vehicle_power(micra)
    assert abs(power - 2.3) < 0.01, power
    plan = micra.plan
    assert plan is not None
    # What the 10 A setting gives (10 A at 230 V, 2.3 kW) into the battery at 90 %: the plan's hours reach 90 %. At the
    # 9.6 A korsgaard saw (2.2 kW) it is within 5 %, and the speed measured during the night plans the rest of it.
    for given, share in ((2.3, 1.0), (2.2, 0.95)):
        real_speed = given * 0.9 / 40 * 100
        assert _hours(plan) * real_speed >= (90 - 45) * share, (given, _hours(plan), (90 - 45) / real_speed)
    # At 3.7 kW (before 2.5.2b33) the same need was planned in far fewer hours.
    assert _hours(plan) > (90 - 45) / (3.7 * 0.9 / 40 * 100) + 2
    # A power learned at the DEFA is capped by the dé charger.
    micra.learned = Learned(power=6.5, power_count=3, basis=micra.basis)
    assert abs(household.vehicle_power(micra) - 2.3) < 0.01


async def test_a_speed_learned_at_one_charger_is_planned_in_proportion_at_another(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """No learning per charger: the speed goes with what the car can be given. Learned at 2.3 kW, a car at 11 kW is
    planned faster (within what 11 kW can give); learned at 11 kW, at 2.3 kW slower."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=35, limit=90)
    hass.states.async_set(DE_AMPS, "16", {"min": 6, "max": 16, "unit_of_measurement": "A"})
    entry = entry_with(
        charger_sub(carport_data(power=11.0, current_entity=DE_AMPS)),
        vehicle_sub(TESLA, "Micra", tesla_data(battery_capacity=40.0, charge_power=11.0, imported_speed=None)),
    )
    household = await _setup(hass, freezer, entry)
    micra = household.vehicles[TESLA]
    micra.learned = Learned(speed=4.8, speed_count=3, speed_at=2.3, basis=micra.basis)
    power = household.vehicle_power(micra)
    assert power == 11.0
    assert abs(micra.charge_speed(power)[0] - 4.8 * 11.0 / 2.3) < 0.05
    hass.states.async_set(DE_AMPS, "10", {"min": 6, "max": 10, "unit_of_measurement": "A"})
    power = household.vehicle_power(micra)
    assert abs(power - 6.9) < 0.01
    assert abs(micra.charge_speed(power)[0] - 4.8 * 6.9 / 2.3) < 0.05


def test_a_charge_held_down_by_a_limit_teaches_its_speed_at_that_power_and_no_power() -> None:
    """A charge at 10 A (6.9 kW) of a car that takes 11 kW: its power is the limit's and is not learned; its speed is
    counted as it would have been at the power the speeds were learned at."""
    learned = Learned(speed=12.0, speed_count=3, power=9.4, power_count=3, speed_at=11.0)
    meter = ChargeMeter()
    meter.tick(3 * 3600, True, 6.4)
    meter.planned(3 * 3600, 6.9)
    meter.limited = True
    meter.reading(30)
    meter.charging_seconds += 3 * 3600
    meter.reading(63)
    assert meter.speed is not None
    assert learned.add(meter)
    assert learned.power == 9.4, "no power learned from a charge held down"
    measured = meter.speed * 11.0 / 6.9
    assert abs(learned.speed - (12.0 * 0.7 + measured * 0.3)) < 0.01
    assert learned.speed_at == 11.0
    round_trip = Learned.from_dict(learned.to_dict())
    assert round_trip.speed_at == 11.0
    meter_back = ChargeMeter.from_dict(meter.to_dict())
    assert meter_back.limited and abs((meter_back.at_power or 0) - 6.9) < 0.01


async def test_without_limits_the_power_and_speed_are_as_before(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """No current setting with a max, no car limit, the car at its own charger: as before 2.5.2b33."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=35, limit=90)
    entry = entry_with(
        charger_sub(carport_data(power=7.4)),
        vehicle_sub(TESLA, "Car", tesla_data(battery_capacity=60.0, charge_power=11.0)),
    )
    household = await _setup(hass, freezer, entry)
    car = household.vehicles[TESLA]
    assert household.vehicle_power(car) == 7.4
    car.learned = Learned(speed=11.0, speed_count=3, power=7.1, power_count=3, basis=car.basis)
    assert household.vehicle_power(car) == 7.1
    assert car.charge_speed(7.1)[0] == 11.0
    assert dt_util.now() < now + timedelta(minutes=5)
