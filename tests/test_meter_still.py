"""A charger's energy meter that stands still while the car charges (support #7; 2.5.1b7).

A cloud's meter reported now and then: it stood still, its minutes counted nothing, and its catch-up was thrown away
as too big. A 6 kWh night was 0.5 kWh in the history. Now the power counts while it stands still, and when it catches
up, what it counted more than that is added: the meter's own total in the end.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.ev_household_planner.selftest import check_chargers

from .conftest import (
    CARPORT,
    CHARGER_METER,
    CHARGER_SWITCH,
    CHARGING,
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

CAR_POWER = "sensor.tesla_charging_power"


async def test_a_meter_that_stands_still_is_made_up_for_when_it_catches_up(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(CHARGER_SWITCH, "on")
    hass.states.async_set(CHARGER_METER, "100.0", {"unit_of_measurement": "kWh", "device_class": "energy"})
    hass.states.async_set(CAR_POWER, "0", {"unit_of_measurement": "kW"})
    entry = entry_with(
        charger_sub(carport_data(switch_entity=CHARGER_SWITCH, energy_entity=CHARGER_METER)),
        vehicle_sub(
            TESLA,
            "Tesla",
            tesla_data(control="charger", control_entity=None, charger=CARPORT, power_entity=CAR_POWER),
        ),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]

    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    await settle(hass, freezer)
    hass.states.async_set(CHARGING, "on")
    hass.states.async_set(CAR_POWER, "6", {"unit_of_measurement": "kW"})
    await settle(hass, freezer)
    start = dt_util.now()
    # Half an hour with the meter standing still: the car's power counts once it has stood still a while.
    for minute in range(1, 31):
        await move(hass, freezer, start + timedelta(minutes=minute))
    assert tesla.session is not None
    counted = tesla.session.energy
    assert 2.0 < counted < 3.0, counted  # 25 minutes of 6 kW
    assert household.chargers[CARPORT].meter_still_at is not None
    assert any(e["kind"] == "meter_still" for e in household.events.items)
    # The meter catches up: 3.0 kWh in all. What the power counted is not counted twice.
    hass.states.async_set(CHARGER_METER, "103.0", {"unit_of_measurement": "kWh", "device_class": "energy"})
    await move(hass, freezer, start + timedelta(minutes=31))
    assert abs(tesla.session.energy - 3.0) < 0.15, tesla.session.energy
    # The setup test says the meter does not keep up.
    rows = [row for row in check_chargers(household, dt_util.now()) if row["key"] == "meter_still"]
    assert rows and rows[0]["state"] == "warn"


async def test_a_meter_that_keeps_up_counts_as_before(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """A meter that reports every few minutes: what it counts, and nothing in between."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(CHARGER_SWITCH, "on")
    hass.states.async_set(CHARGER_METER, "100.0", {"unit_of_measurement": "kWh", "device_class": "energy"})
    hass.states.async_set(CAR_POWER, "0", {"unit_of_measurement": "kW"})
    entry = entry_with(
        charger_sub(carport_data(switch_entity=CHARGER_SWITCH, energy_entity=CHARGER_METER)),
        vehicle_sub(
            TESLA,
            "Tesla",
            tesla_data(control="charger", control_entity=None, charger=CARPORT, power_entity=CAR_POWER),
        ),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    await settle(hass, freezer)
    hass.states.async_set(CHARGING, "on")
    # The car says 11 kW, the meter (in front of it) 6 kW: the meter is what counts.
    hass.states.async_set(CAR_POWER, "11", {"unit_of_measurement": "kW"})
    await settle(hass, freezer)
    start = dt_util.now()
    for minute in range(1, 31):
        if minute % 3 == 0:
            hass.states.async_set(
                CHARGER_METER, f"{100 + 0.3 * minute / 3:.1f}", {"unit_of_measurement": "kWh", "device_class": "energy"}
            )
        await move(hass, freezer, start + timedelta(minutes=minute))
    assert tesla.session is not None
    assert abs(tesla.session.energy - 3.0) < 0.35, tesla.session.energy
    assert household.chargers[CARPORT].meter_still_at is None
