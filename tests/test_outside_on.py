"""Something else turns the switch on again after EV Planner paused the car (2.5.2b28, GitHub #57).

The tester's automation "Hold lader tændt" turned the Amina S on whenever it went off, and EV Planner paused it
again while it waited for the night's plan: on and off, with a "Pause ved" each time.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import CHARGE_SWITCH, TESLA, NotifyCalls, SwitchCalls, move, settle


async def test_a_switch_turned_on_by_something_else_while_paused_is_told_once(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    now: datetime,
) -> None:
    notify = NotifyCalls(hass)
    household = init_integration.runtime_data
    await household.async_update_settings({"phones": ["notify.mobile_app_phone"]})
    tesla = household.vehicles[TESLA]
    # 20.00, waiting for the cheap hours: paused by its switch.
    assert tesla.decision.reason == "waiting"
    hass.states.async_set(CHARGE_SWITCH, "off")
    await settle(hass, freezer)
    tesla.paused_by = "car"
    # Something else turns it on: in the timeline, nobody told yet.
    hass.states.async_set(CHARGE_SWITCH, "on")
    await settle(hass, freezer)
    outside = [event for event in household.events.items if event["kind"] == "outside_on"]
    assert len(outside) == 1 and outside[0]["name"] == "Tesla"
    assert not [call for call in notify.calls if "outside" in str(call.get("data", {}).get("tag", ""))]
    # EV Planner pauses it again, and it is turned on again: told once.
    hass.states.async_set(CHARGE_SWITCH, "off")
    await move(hass, freezer, dt_util.now() + timedelta(minutes=5))
    hass.states.async_set(CHARGE_SWITCH, "on")
    await settle(hass, freezer)
    told = [call for call in notify.calls if "outside_on" in str(call.get("data", {}).get("tag", ""))]
    assert len(told) == 1
    # A third time the same day: in the timeline only.
    hass.states.async_set(CHARGE_SWITCH, "off")
    await move(hass, freezer, dt_util.now() + timedelta(minutes=5))
    hass.states.async_set(CHARGE_SWITCH, "on")
    await settle(hass, freezer)
    assert len([call for call in notify.calls if "outside_on" in str(call.get("data", {}).get("tag", ""))]) == 1
    assert len([event for event in household.events.items if event["kind"] == "outside_on"]) == 3


async def test_a_switch_turned_on_by_ev_planner_or_while_charging_is_not_something_else(
    hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    household = init_integration.runtime_data
    tesla = household.vehicles[TESLA]
    # Charge now: EV Planner turns it on itself.
    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    await settle(hass, freezer)
    assert tesla.decision.reason == "charge_now"
    hass.states.async_set(CHARGE_SWITCH, "off")
    await hass.async_block_till_done()
    hass.states.async_set(CHARGE_SWITCH, "on")
    await settle(hass, freezer)
    assert not [event for event in household.events.items if event["kind"] == "outside_on"]
