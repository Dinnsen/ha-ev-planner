"""A plugged-in car whose place says "away" for a moment (PLANREGLER.md, rule 28; 2.5.2b28).

The owner's Tesla: "located at home" fell off for about 7 seconds 5-7 times a day, and each time the charge was let
go of ("away") and taken again.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .conftest import (
    CABLE,
    NIGHT,
    TESLA,
    SwitchCalls,
    charger_sub,
    entry_with,
    move,
    set_prices,
    set_tesla,
    settle,
    tesla_data,
    vehicle_sub,
)

HOME = "binary_sensor.tesla_home"


async def _setup(hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory):
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(HOME, "on")
    entry = entry_with(charger_sub(), vehicle_sub(TESLA, "Tesla", tesla_data(home_entity=HOME)))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    return household, household.vehicles[TESLA]


async def test_away_for_a_few_seconds_while_plugged_in_is_not_away(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    household, tesla = await _setup(hass, now, freezer)
    assert tesla.at_home is True and tesla.decision.reason != "away"
    reason = tesla.decision.reason
    # Off for 7 seconds: nothing let go of.
    hass.states.async_set(HOME, "off")
    await hass.async_block_till_done()
    await move(hass, freezer, dt_util.now() + timedelta(seconds=7))
    assert tesla.at_home is True and tesla.decision.reason == reason
    hass.states.async_set(HOME, "on")
    await settle(hass, freezer)
    assert tesla.away_since is None and tesla.decision.reason == reason
    assert "away_wait" in [event["kind"] for event in household.events.items]
    # Unavailable for a moment: the same.
    hass.states.async_set(HOME, "unavailable")
    await settle(hass, freezer)
    assert tesla.at_home is True
    hass.states.async_set(HOME, "on")
    await settle(hass, freezer)
    # Away for longer: away after two minutes, as before.
    hass.states.async_set(HOME, "off")
    await settle(hass, freezer)
    assert tesla.at_home is True
    await move(hass, freezer, dt_util.now() + timedelta(minutes=2, seconds=5))
    assert tesla.at_home is False and tesla.decision.reason == "away"


async def test_the_cable_out_is_unplugged_at_once_and_a_car_away_unplugged_is_away_at_once(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    _household, tesla = await _setup(hass, now, freezer)
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    assert tesla.decision.reason == "unplugged"
    # Driven away, out of the plug: away at once.
    hass.states.async_set(HOME, "off")
    await settle(hass, freezer)
    assert tesla.at_home is False and tesla.away_since is None
