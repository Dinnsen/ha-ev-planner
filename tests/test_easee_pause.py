"""An Easee charger that pauses a car by its current instead of its switch (2.5.0b109, GitHub #43).

Škoda cars on Easee chargers did not always start again after a pause by the charger's switch. With the option
on, a pause sets the charger's dynamic current to 0 A and leaves the switch; a start gives the current back.
Off (the default), everything is as before.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.supply_control import EASEE_TTL_MINUTES
from custom_components.ev_household_planner.websocket import panel_state

from .conftest import (
    CABLE,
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

METER = "sensor.house_current"


class Easee:
    """An Easee charger's device, its dynamic limit and Easee's own action, recorded."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        entry = MockConfigEntry(domain="easee")
        entry.add_to_hass(hass)
        self.device = dr.async_get(hass).async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={("easee", "EH1")}
        )
        self.entity = (
            er.async_get(hass)
            .async_get_or_create(
                "sensor",
                "easee",
                "EH1_dynamic_charger_limit",
                device_id=self.device.id,
                config_entry=entry,
                suggested_object_id="carport_dynamic_charger_limit",
            )
            .entity_id
        )
        hass.states.async_set(self.entity, "16")
        self.calls: list[dict[str, Any]] = []
        hass.services.async_register("easee", "set_charger_dynamic_limit", self._record)

    async def _record(self, call: ServiceCall) -> None:
        self.calls.append(dict(call.data))
        self.hass.states.async_set(self.entity, str(call.data["current"]))

    def amps(self) -> list[float]:
        return [call["current"] for call in self.calls]


async def _setup(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, **options: Any
) -> tuple[MockConfigEntry, Easee]:
    """The Tesla started and stopped by an Easee charger's switch, the charger's current set through Easee."""
    easee = Easee(hass)
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(CHARGER_SWITCH, "on")
    entry = entry_with(
        charger_sub(carport_data(switch_entity=CHARGER_SWITCH, current_entity=easee.entity)),
        vehicle_sub(TESLA, "Tesla", tesla_data(control="charger", control_entity=None, charger=CARPORT)),
        options=options or None,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    return entry, easee


async def _mode(hass: HomeAssistant, freezer: FrozenDateTimeFactory, entry: MockConfigEntry, mode: str) -> None:
    await entry.runtime_data.async_set_vehicle(TESLA, {"mode": mode})
    await settle(hass, freezer)


async def test_off_by_default_the_switch_pauses_as_before(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry, easee = await _setup(hass, now, freezer)
    household = entry.runtime_data
    charger = household.chargers[CARPORT]
    # An Easee charger with a current: the option is offered (the panel shows it), and it is off.
    assert household.pause_current_entity(charger) == easee.entity
    assert panel_state(hass, household)["chargers"][0]["easee_current"] is True
    assert household.settings["pause_by_current"] == []
    assert household.pauses_by_current(household.vehicles[TESLA]) is None
    assert switches.calls == [("turn_off", CHARGER_SWITCH)]
    await _mode(hass, freezer, entry, "charge_now")
    assert switches.calls[-1] == ("turn_on", CHARGER_SWITCH)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    await _mode(hass, freezer, entry, "pause")
    assert switches.calls[-1] == ("turn_off", CHARGER_SWITCH)
    assert easee.calls == []
    assert household.vehicles[TESLA].paused_by == "charger" and not charger.held


async def test_on_a_pause_sets_0_a_and_a_start_gives_the_current_back(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry, easee = await _setup(hass, now, freezer)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    charger = household.chargers[CARPORT]
    await household.async_update_settings({"pause_by_current": [CARPORT, "not_a_charger"]})
    assert household.settings["pause_by_current"] == [CARPORT]
    # Started (the switch paused it before the option was on, so the switch starts it).
    await _mode(hass, freezer, entry, "charge_now")
    assert switches.calls[-1] == ("turn_on", CHARGER_SWITCH)
    hass.states.async_set(CHARGING, "on")
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    switched = len(switches.calls)

    # A pause: 0 A through Easee's action, the switch left alone.
    await _mode(hass, freezer, entry, "pause")
    assert easee.calls[-1] == {"device_id": easee.device.id, "current": 0.0, "time_to_live": EASEE_TTL_MINUTES}
    assert len(switches.calls) == switched
    assert tesla.paused_by == "current" and charger.held and charger.held_before == 16
    # The car goes on saying it charges (a Škoda does), but it draws nothing: it is paused, and that is no problem.
    assert tesla.charging is False
    assert hass.states.get("sensor.tesla_status").state == "paused"
    paused_at = dt_util.now()
    await move(hass, freezer, paused_at + timedelta(minutes=10))
    held = easee.amps().count(0.0)
    assert held == 1
    # Sent again before Easee's time limit lets the charger go.
    await move(hass, freezer, paused_at + timedelta(minutes=17))
    assert easee.amps().count(0.0) == held + 1
    await move(hass, freezer, paused_at + timedelta(minutes=25))
    assert hass.states.get("binary_sensor.tesla_charging_problem").state == "off"
    assert len(switches.calls) == switched

    # A start: the current it had, and the switch (on) is not touched.
    await _mode(hass, freezer, entry, "charge_now")
    assert easee.amps()[-1] == 16
    assert len(switches.calls) == switched
    assert tesla.paused_by is None and not charger.held
    assert tesla.charging is True


async def test_a_charger_held_at_0_a_gets_its_current_back_when_the_car_goes(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry, easee = await _setup(hass, now, freezer)
    household = entry.runtime_data
    charger = household.chargers[CARPORT]
    await household.async_update_settings({"pause_by_current": [CARPORT]})
    await _mode(hass, freezer, entry, "charge_now")
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    await _mode(hass, freezer, entry, "pause")
    assert easee.amps()[-1] == 0 and charger.held
    # Unplugged: the next car is not left at 0 A.
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    assert easee.amps()[-1] == 16 and not charger.held
    # The option turned off while a car is held: its current back too.
    hass.states.async_set(CABLE, "on")
    await settle(hass, freezer)
    await _mode(hass, freezer, entry, "charge_now")
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    await _mode(hass, freezer, entry, "pause")
    assert easee.amps()[-1] == 0 and charger.held
    switched = len(switches.calls)
    await household.async_update_settings({"pause_by_current": []})
    await settle(hass, freezer)
    # ... and the car, still to be paused, is paused by the switch first, as without the option.
    assert switches.calls[switched:] == [("turn_off", CHARGER_SWITCH)]
    assert easee.amps()[-1] == 16 and not charger.held


async def test_with_the_supply_limit_the_start_keeps_the_current_the_supply_sets(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """The guard gives the car its share before a start: the start after a pause by current keeps that, and never
    puts back more than it."""
    hass.states.async_set(METER, "10", {"unit_of_measurement": "A"})
    entry, easee = await _setup(
        hass,
        now,
        freezer,
        supply_limit=23,
        supply_phases="3",
        supply_reserve=5,
        supply_margin=2,
        supply_meter=[METER],
        supply_guard=True,
    )
    household = entry.runtime_data
    charger = household.chargers[CARPORT]
    assert household.supply.active and household.supply.guard
    await household.async_update_settings({"pause_by_current": [CARPORT]})
    await _mode(hass, freezer, entry, "charge_now")
    first = easee.amps()[-1]
    assert 6 <= first <= 16
    hass.states.async_set(CHARGING, "on")
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    await _mode(hass, freezer, entry, "pause")
    assert easee.amps()[-1] == 0 and charger.held_before == first
    # The house draws more now: the guard's share for the start is less than the car had.
    hass.states.async_set(METER, "12", {"unit_of_measurement": "A"})
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    sent = len(easee.calls)
    await _mode(hass, freezer, entry, "charge_now")
    after = easee.amps()[sent:]
    assert after and after[0] < first
    assert all(amps <= after[0] for amps in after)
    assert not charger.held
    # Had the guard not set it first (no meter reading at the start), the current put back would still be no more
    # than the room there is: never the 16 A the charger had before.
    supply = household.supply
    supply._sent[easee.entity] = (0.0, dt_util.now())
    back = supply.resume_amps(household.vehicles[TESLA], easee.entity, 16.0, dt_util.now())
    assert back is not None and 6 <= back <= after[0]
