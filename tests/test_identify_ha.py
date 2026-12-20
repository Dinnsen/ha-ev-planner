"""The new car recognition in Home Assistant (2.5.2b32): the adapter, the shadow and its score, and the steering.

identify.py (the frozen model, tests/test_identify.py) gets every reading of the cars and chargers. Off ("Ny
bil-genkendelse" not on, the default), it only looks on: today's way decides, and where it would have decided otherwise
it says so (``shadow_differs``) and scores itself against what happened after. On, it decides which car is where, with
which lever EV Planner acts, and nobody is asked.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.websocket import vehicle_state

from .conftest import (
    CARPORT,
    CHARGE_SWITCH,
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
    move,
    set_prices,
    set_tesla,
    settle,
    tesla_data,
    vehicle_sub,
)

TESLA_PLACE = "device_tracker.tesla"
TESLA_POWER = "sensor.tesla_power"
CARPORT_POWER = "sensor.carport_power"
MERC_PLUG = "binary_sensor.mercedes_plug"
MERC_PLACE = "device_tracker.mercedes"


def kw(hass: HomeAssistant, entity: str, value: float) -> None:
    hass.states.async_set(entity, str(value), {"unit_of_measurement": "kW"})


async def setup(
    hass: HomeAssistant,
    now: datetime,
    freezer: FrozenDateTimeFactory,
    *,
    steer: bool = False,
    mercedes: bool = True,
    charger: dict[str, Any] | None = None,
    tesla: dict[str, Any] | None = None,
) -> MockConfigEntry:
    """A Tesla (cable, charging, power, its own place and switch) and a Mercedes (plug and place, no lever) sharing a
    carport with a plug sensor, power and a switch."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, cable=False)
    hass.states.async_set(TESLA_PLACE, "home")
    kw(hass, TESLA_POWER, 0)
    hass.states.async_set(MERC_PLUG, "off")
    hass.states.async_set(MERC_PLACE, "home")
    hass.states.async_set(CHARGER_CAR, "off")
    hass.states.async_set(CHARGER_SWITCH, "on")
    kw(hass, CARPORT_POWER, 0)
    subs = [
        charger_sub(
            carport_data(
                switch_entity=CHARGER_SWITCH, connected_entity=CHARGER_CAR, power_entity=CARPORT_POWER, **(charger or {})
            )
        ),
        vehicle_sub(
            TESLA,
            "Tesla",
            tesla_data(home_entity=TESLA_PLACE, power_entity=TESLA_POWER, control="charger", **(tesla or {})),
        ),
    ]
    if mercedes:
        subs.append(vehicle_sub(MERCEDES, "Mercedes", mercedes_data(connected_entity=MERC_PLUG, home_entity=MERC_PLACE)))
    entry = entry_with(*subs)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    if steer:
        await entry.runtime_data.async_update_settings({"recognition": True})
    await settle(hass, freezer)
    return entry


def dump(household: Any) -> None:
    m = household.recognition.model
    for e in m.log:
        if e["kind"] in ("excluded", "place_pending"):
            continue
        print("  ", round(e["t"] - 1792432800), e["kind"], {k: v for k, v in e.items() if k not in ("t", "kind")})
    print("  PLAN", m.plan, "SENT", {k: v for k, v in m.sent.items() if not (isinstance(k, tuple) and k[0] == "refrain")})


async def later(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float) -> None:
    await move(hass, freezer, dt_util.now() + timedelta(seconds=seconds))


MONTA_CABLE = "binary_sensor.monta_cable_plugged_in"


async def monta_setup(hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, *, steer: bool) -> Any:
    """MTrab (GitHub #58): one Tesla (its own switch, its own place) and a Monta whose cable sensor reports late."""
    er.async_get(hass).async_get_or_create("binary_sensor", "monta", "m1_cable_plugged_in",
                                          suggested_object_id="monta_cable_plugged_in")
    set_prices(hass, now, NIGHT)
    set_tesla(hass, cable=False)
    hass.states.async_set(TESLA_PLACE, "home")
    kw(hass, TESLA_POWER, 0)
    hass.states.async_set(MONTA_CABLE, "off")
    entry = entry_with(
        charger_sub(carport_data(connected_entity=MONTA_CABLE)),
        vehicle_sub(TESLA, "Tesla", tesla_data(home_entity=TESLA_PLACE, power_entity=TESLA_POWER)),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    if steer:
        await entry.runtime_data.async_update_settings({"recognition": True})
    await settle(hass, freezer)
    # The Tesla is plugged in and starts; the Monta says nothing for ten minutes, then "car".
    set_tesla(hass, cable=True, charging=True, switch=True)
    kw(hass, TESLA_POWER, 11)
    for _ in range(20):
        await later(hass, freezer, 30)
    hass.states.async_set(MONTA_CABLE, "on")
    for _ in range(10):
        await later(hass, freezer, 30)
    return entry.runtime_data


async def test_off_a_late_monta_is_as_today_and_the_shadow_says_it_would_have_the_tesla(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    household = await monta_setup(hass, now, freezer, steer=False)
    tesla = household.vehicles[TESLA]
    # Today (off): "Anden lader" stays after the Monta reported the car (#58).
    assert tesla.elsewhere is True
    assert household.pairing.occupant(household.chargers[CARPORT]) is None
    # The shadow would have the Tesla in it, and says so once.
    assert household.recognition.charger(CARPORT)["occupant"] == TESLA
    differs = [e for e in household.events.since() if e["kind"] == "shadow_differs"]
    assert len(differs) == 1 and differs[0]["model"] == "Tesla" and differs[0]["what"] == "occupant"
    assert not [e for e in household.events.since() if e["kind"] == "recognition"]
    # The proof: the Tesla's cable and the Monta's go out together. The shadow was right, today was not.
    set_tesla(hass, cable=False)
    hass.states.async_set(MONTA_CABLE, "off")
    await later(hass, freezer, 30)
    case = household.recognition.cases[-1]
    assert case["result"] == "model" and case["truth"] == TESLA
    assert household.recognition.counts["right_model"] == 1
    assert household.recognition.support()["score"]["resolved"] == 1


async def test_on_a_late_monta_finds_the_car_that_was_plugged_in_before_it_and_the_plan_stays(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """D16, #58 (MTrab): with the new recognition the Tesla is never "elsewhere", it follows its plan by its own switch
    while the Monta is late, and is the car in the Monta once it reports."""
    household = await monta_setup(hass, now, freezer, steer=True)
    tesla = household.vehicles[TESLA]
    charger = household.chargers[CARPORT]
    assert tesla.elsewhere is False
    assert charger.occupant == TESLA and tesla.at_charger == CARPORT
    assert tesla.connected is True and tesla.at_home is True
    assert tesla.decision.reason not in ("away", "unplugged")
    # Its plan (wait for the night) by its own switch: paused, not "Styres ikke nu".
    assert ("turn_off", CHARGE_SWITCH) in switches.calls
    assert tesla.hands_off is None
    assert not [e for e in household.events.since() if e["kind"] == "shadow_differs"]


async def test_the_charger_alone_never_makes_the_households_car_plugged_in_or_home(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer, steer=True, mercedes=False)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    # A car in the carport, power flowing; the Tesla says itself it is not plugged in: a guest, not the Tesla.
    hass.states.async_set(CHARGER_CAR, "on")
    kw(hass, CARPORT_POWER, 11)
    for _ in range(4):
        await later(hass, freezer, 30)
    assert tesla.connected is False and not tesla.plugged_by_charger
    assert household.chargers[CARPORT].occupant is None
    # Shown as not one of the household's cars (N3), never controlled as the Tesla.
    assert household.recognition.charger(CARPORT)["provisional"] == "foreign"
    # It is not controlled as the Tesla (no pause for the Tesla's plan).
    assert ("turn_off", CHARGER_SWITCH) not in switches.calls


async def test_nothing_is_ever_asked(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls, notify: Any
) -> None:
    entry = await setup(hass, now, freezer, steer=True)
    await entry.runtime_data.async_update_settings({"phones": ["mobile_app_phone"], "hold_unknown": [CARPORT]})
    # Both cars could be the one: the carport shows a car, and neither has said anything yet.
    hass.states.async_set(CHARGER_CAR, "on")
    for _ in range(12):
        await later(hass, freezer, 30)
    assert not [m for m in notify.calls if "action" in str(m.get("data"))]
    assert not [e for e in entry.runtime_data.events.since() if e["kind"] in ("asked_household", "pair_ask")]


async def test_two_cars_that_fit_are_hands_off_with_the_reason(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer, steer=True, tesla={"control_entity": None})
    household = entry.runtime_data
    # Both cars say they are plugged in at home, at the same moment, and the one carport shows a car: which one
    # cannot be told, and their plans differ (no pause for every car that may be in it). Neither is controlled; each
    # says why ("Styres ikke nu", why behind "?").
    hass.states.async_set(CHARGER_CAR, "on")
    set_tesla(hass, cable=True)
    hass.states.async_set(MERC_PLUG, "on")
    await later(hass, freezer, 3)
    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    for _ in range(6):
        await later(hass, freezer, 30)
    assert household.recognition.charger(CARPORT)["hands_off"] is True
    assert household.chargers[CARPORT].hands_off is True
    for vid in (TESLA, MERCEDES):
        vehicle = household.vehicles[vid]
        assert vehicle.hands_off is not None, vid
    assert switches.calls == []
    state = vehicle_state(household, household.vehicles[TESLA])
    assert state["status"] == "hands_off" and state["hands_off"]


async def test_a_command_lost_while_the_charger_was_away_is_sent_again(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer, steer=True, mercedes=False)
    household = entry.runtime_data
    hass.states.async_set(CHARGER_CAR, "on")
    set_tesla(hass, cable=True)
    for _ in range(4):
        await later(hass, freezer, 30)
    assert switches.calls.count(("turn_off", CHARGER_SWITCH)) == 1
    assert household.chargers[CARPORT].occupant == TESLA
    # The carport drops off WiFi, and comes back on (it forgot EV Planner's pause): the pause is sent again.
    for entity in (CHARGER_CAR, CARPORT_POWER, CHARGER_SWITCH):
        hass.states.async_set(entity, "unavailable")
    await later(hass, freezer, 120)
    hass.states.async_set(CHARGER_SWITCH, "on")
    hass.states.async_set(CHARGER_CAR, "on")
    kw(hass, CARPORT_POWER, 11)
    for _ in range(4):
        await later(hass, freezer, 30)
    assert switches.calls.count(("turn_off", CHARGER_SWITCH)) >= 2


async def test_the_hold_starts_when_no_household_car_can_still_report(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer, steer=True)
    household = entry.runtime_data
    await household.async_update_settings({"hold_unknown": [CARPORT]})
    await settle(hass, freezer)
    switches.calls.clear()
    hass.states.async_set(CHARGER_SWITCH, "on")
    # A car nobody in the household is: both cars say they are not plugged in. Held as soon as neither can still
    # report (their lags and 30 s), not after two minutes.
    hass.states.async_set(CHARGER_CAR, "on")
    kw(hass, CARPORT_POWER, 11)
    for _ in range(6):
        await later(hass, freezer, 8)
    dump(household)
    assert ("turn_off", CHARGER_SWITCH) in switches.calls
    # Let go when it is unplugged: the charger is held again for no car, or given back, never stuck for a car.
    assert household.recognition.charger(CARPORT)["provisional"] == "foreign"


async def test_a_household_car_that_told_its_plug_in_is_never_held(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer, steer=True)
    household = entry.runtime_data
    await household.async_update_settings({"hold_unknown": [CARPORT]})
    await settle(hass, freezer)
    switches.calls.clear()
    hass.states.async_set(CHARGER_SWITCH, "on")
    hass.states.async_set(CHARGER_CAR, "on")
    set_tesla(hass, cable=True, charging=True, switch=True)
    kw(hass, CARPORT_POWER, 11)
    kw(hass, TESLA_POWER, 11)
    await later(hass, freezer, 3)
    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    for _ in range(8):
        await later(hass, freezer, 30)
    dump(household)
    assert household.chargers[CARPORT].occupant == TESLA
    assert ("turn_off", CHARGER_SWITCH) not in switches.calls


async def test_a_location_that_flickers_changes_nothing_while_the_car_is_in_its_charger(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer, steer=True, mercedes=False)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    hass.states.async_set(CHARGER_CAR, "on")
    set_tesla(hass, cable=True)
    for _ in range(4):
        await later(hass, freezer, 30)
    before = (tesla.decision, tesla.at_home, tesla.at_charger, list(switches.calls))
    hass.states.async_set(TESLA_PLACE, "not_home")
    await later(hass, freezer, 7)
    hass.states.async_set(TESLA_PLACE, "home")
    for _ in range(3):
        await later(hass, freezer, 30)
    assert (tesla.decision, tesla.at_home, tesla.at_charger, list(switches.calls)) == before


async def test_a_correction_on_the_chargers_side_is_the_car(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer, steer=True, tesla={"control_entity": None})
    household = entry.runtime_data
    hass.states.async_set(CHARGER_CAR, "on")
    set_tesla(hass, cable=True)
    hass.states.async_set(MERC_PLUG, "on")
    for _ in range(6):
        await later(hass, freezer, 30)
    assert household.chargers[CARPORT].hands_off
    # "Det er Mercedes'en" on the carport's page: it is, and its plan acts by the carport.
    await household.pairing.async_set(CARPORT, MERCEDES)
    for _ in range(2):
        await later(hass, freezer, 30)
    assert household.chargers[CARPORT].occupant == MERCEDES
    assert household.vehicles[MERCEDES].hands_off is None
    assert ("turn_off", CHARGER_SWITCH) in switches.calls
