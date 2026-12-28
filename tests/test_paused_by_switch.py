"""A car paused by its charger's switch is paused when the charger says so (2.5.1b7).

A tester, 1/12: EV Planner paused the charger 33 s after the cable came in, and the car charged 0.2 kWh; the car's own
"charging", read from its cloud every few minutes, said charging for 5 more minutes, and "Pause ved 33 %" came then.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .conftest import (
    CARPORT,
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

POWER = "sensor.carport_power"


async def test_a_car_paused_by_the_switch_is_paused_when_the_charger_draws_nothing(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(CHARGER_SWITCH, "on")
    hass.states.async_set(POWER, "0", {"unit_of_measurement": "kW"})
    entry = entry_with(
        charger_sub(carport_data(switch_entity=CHARGER_SWITCH, power_entity=POWER)),
        vehicle_sub(TESLA, "Tesla", tesla_data(control="charger", control_entity=None, charger=CARPORT)),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]

    # Charging, by the charger's switch.
    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    await settle(hass, freezer)
    assert switches.calls[-1] == ("turn_on", CHARGER_SWITCH)
    hass.states.async_set(CHARGING, "on")
    hass.states.async_set(POWER, "11", {"unit_of_measurement": "kW"})
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    assert tesla.charging is True

    # Paused by the switch. The car is not read again yet and still says it charges.
    await household.async_set_vehicle(TESLA, {"mode": "pause"})
    await settle(hass, freezer)
    assert switches.calls[-1] == ("turn_off", CHARGER_SWITCH) and tesla.paused_by == "charger"
    # The charger still draws: the car is taken at its word.
    await move(hass, freezer, dt_util.now() + timedelta(seconds=20))
    assert tesla.charging is True
    # The charger draws nothing: it is paused now, not when the car is read again.
    hass.states.async_set(POWER, "0", {"unit_of_measurement": "kW"})
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert hass.states.get(CHARGING).state == "on"
    assert tesla.charging is False
    assert tesla.session is not None and not tesla.session.charging
