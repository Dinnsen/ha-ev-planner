"""A charger switched off for a car that has gone is handed back to the other car (2.5.2b35, GitHub #43).

PalleRaa (14/12): one Easee for a BMW i3s (paused by the charger's switch) and a Tesla (by its own). With the BMW
unplugged, the Easee stayed off, and the Tesla could not charge at it.
"""

from __future__ import annotations

from datetime import datetime

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant

from .conftest import (
    CABLE,
    CHARGER_CAR,
    CHARGER_SWITCH,
    MERCEDES,
    NIGHT,
    TESLA,
    SwitchCalls,
    carport_data,
    charger_sub,
    entry_with,
    mercedes_data,
    set_prices,
    set_tesla,
    settle,
    tesla_data,
    vehicle_sub,
)


async def _setup(hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, *, other: bool):
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(CHARGER_SWITCH, "on")
    hass.states.async_set(CHARGER_CAR, "on")
    subs = [
        charger_sub(carport_data(switch_entity=CHARGER_SWITCH, connected_entity=CHARGER_CAR)),
        # The car EV Planner pauses by the charger's switch.
        vehicle_sub(TESLA, "BMW", tesla_data(control="charger", control_entity=None)),
    ]
    if other:
        # Another car at the same charger, not started by that switch (here: not at all).
        subs.append(vehicle_sub(MERCEDES, "Mercedes", mercedes_data()))
    entry = entry_with(*subs)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    return entry.runtime_data


async def test_the_charger_is_switched_on_again_for_the_other_car_when_the_first_is_unplugged(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    household = await _setup(hass, now, freezer, other=True)
    bmw = household.vehicles[TESLA]
    # 20.00, waiting for the cheap hours: paused by the charger's switch.
    assert bmw.decision.reason == "waiting" and hass.states.get(CHARGER_SWITCH).state == "off"
    assert bmw.paused_by == "charger"
    # Unplugged: the charger is switched on again, so the other car can charge.
    hass.states.async_set(CABLE, "off")
    hass.states.async_set(CHARGER_CAR, "off")
    await settle(hass, freezer)
    assert hass.states.get(CHARGER_SWITCH).state == "on"
    assert "hand_back" in [event["kind"] for event in household.events.items]
    assert not household.chargers[next(iter(household.chargers))].hand_back


async def test_a_charger_only_one_car_uses_stays_as_it_was(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    household = await _setup(hass, now, freezer, other=False)
    assert hass.states.get(CHARGER_SWITCH).state == "off"
    hass.states.async_set(CABLE, "off")
    hass.states.async_set(CHARGER_CAR, "off")
    await settle(hass, freezer)
    assert hass.states.get(CHARGER_SWITCH).state == "off"
    assert "hand_back" not in [event["kind"] for event in household.events.items]


async def test_set_to_off_while_paused_the_charger_is_handed_back(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    household = await _setup(hass, now, freezer, other=True)
    assert hass.states.get(CHARGER_SWITCH).state == "off"
    await household.async_set_vehicle(TESLA, {"mode": "off"})
    await settle(hass, freezer)
    assert hass.states.get(CHARGER_SWITCH).state == "on"
