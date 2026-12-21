"""The new car recognition in Home Assistant (2.5.2b32): the adapter, the shadow and its score, and the steering.

identify.py (the frozen model, tests/test_identify.py) gets every reading of the cars and chargers. Off ("Ny
bil-genkendelse" not on, the default), it only looks on: today's way decides, and where it would have decided otherwise
it says so (``shadow_differs``) and scores itself against what happened after. On, it decides which car is where, with
which lever EV Planner acts, and nobody is asked.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import json
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentryDataWithId
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.selftest import async_run
from custom_components.ev_household_planner.websocket import vehicle_state

from .conftest import (
    CABLE,
    CARPORT,
    CHARGE_SWITCH,
    CHARGER_CAR,
    CHARGER_SWITCH,
    CHARGING,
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
from .test_freeze_without_insight import GOLDEN, SITUATIONS, snapshot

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
    stored: tuple[dict[str, Any], dict[str, Any]] | None = None,
    plugged: bool = False,
) -> MockConfigEntry:
    """A Tesla (cable, charging, power, its own place and switch) and a Mercedes (plug and place, no lever) sharing a
    carport with a plug sensor, power and a switch."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, cable=plugged)
    hass.states.async_set(TESLA_PLACE, "home")
    kw(hass, TESLA_POWER, 0)
    hass.states.async_set(MERC_PLUG, "off")
    hass.states.async_set(MERC_PLACE, "home")
    hass.states.async_set(CHARGER_CAR, "on" if plugged else "off")
    hass.states.async_set(CHARGER_SWITCH, "on")
    kw(hass, CARPORT_POWER, 0)
    subs = [
        charger_sub(
            carport_data(
                switch_entity=CHARGER_SWITCH,
                connected_entity=CHARGER_CAR,
                power_entity=CARPORT_POWER,
                **(charger or {}),
            )
        ),
        vehicle_sub(
            TESLA,
            "Tesla",
            tesla_data(home_entity=TESLA_PLACE, power_entity=TESLA_POWER, control="charger", **(tesla or {})),
        ),
    ]
    if mercedes:
        subs.append(
            vehicle_sub(MERCEDES, "Mercedes", mercedes_data(connected_entity=MERC_PLUG, home_entity=MERC_PLACE))
        )
    entry = entry_with(*subs)
    entry.add_to_hass(hass)
    if stored is not None:
        key = f"ev_household_planner.{entry.entry_id}"
        stored[0][key] = {"version": 1, "minor_version": 1, "key": key, "data": stored[1]}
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
    print(
        "  PLAN", m.plan, "SENT", {k: v for k, v in m.sent.items() if not (isinstance(k, tuple) and k[0] == "refrain")}
    )


async def later(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float) -> None:
    await move(hass, freezer, dt_util.now() + timedelta(seconds=seconds))


MONTA_CABLE = "binary_sensor.monta_cable_plugged_in"


async def monta_setup(hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, *, steer: bool) -> Any:
    """MTrab (GitHub #58): one Tesla (its own switch, its own place) and a Monta whose cable sensor reports late."""
    er.async_get(hass).async_get_or_create(
        "binary_sensor", "monta", "m1_cable_plugged_in", suggested_object_id="monta_cable_plugged_in"
    )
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


# ----------------------------------------------------------------------
# Red team 15's findings (PLAN.md §10), outside the frozen model: tests with the new recognition on.

TESLA_HOME = "binary_sensor.tesla_located_at_home"


async def test_own_lever_after_guest_at_a_blind_charger(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """R1 (OW09c, MT03b/c): a guest charges at the carport (it shows only its power), leaves, and the Tesla is plugged
    in 37 s later: the energy never stops. The Tesla says, live, that it is plugged in and at home: it follows its plan
    (pause) by its own switch, as D12 says, and the carport's switch is not used for it."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, cable=False, switch=True)
    hass.states.async_set(TESLA_HOME, "on")
    kw(hass, CARPORT_POWER, 0)
    hass.states.async_set(CHARGER_SWITCH, "on")
    entry = entry_with(
        charger_sub(carport_data(switch_entity=CHARGER_SWITCH, power_entity=CARPORT_POWER)),
        vehicle_sub(TESLA, "Tesla", tesla_data(home_entity=TESLA_HOME, control="car")),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    household = entry.runtime_data
    await household.async_update_settings({"recognition": True})
    await settle(hass, freezer)
    # The guest, for an hour.
    kw(hass, CARPORT_POWER, 7.4)
    for _ in range(12):
        await later(hass, freezer, 300)
    assert household.recognition.charger(CARPORT)["provisional"] == "foreign"
    switches.calls.clear()
    # Out, and the Tesla in 37 s after: the carport goes on drawing.
    await later(hass, freezer, 37)
    set_tesla(hass, cable=True, switch=True, charging=True)
    for _ in range(8):
        await later(hass, freezer, 15)
    tesla = household.vehicles[TESLA]
    assert tesla.decision.control == "pause"
    assert ("turn_off", CHARGE_SWITCH) in switches.calls
    assert ("turn_off", CHARGER_SWITCH) not in switches.calls
    assert tesla.hands_off is None


async def test_sleeping_tesla_does_not_block_the_silent_car(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """R8 (XH04a/b): a granny cable on a power-only socket shared by a car that reports nothing and a Tesla that has
    gone to sleep (its switch there, its cable unknown, its last cable report "unplugged"). The silent car is plugged
    in: it is the car on the socket, and its plan (pause) cuts the relay."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, cable=False)
    hass.states.async_set(TESLA_PLACE, "home")
    kw(hass, CARPORT_POWER, 0)
    hass.states.async_set(CHARGER_SWITCH, "on")
    entry = entry_with(
        charger_sub(carport_data(switch_entity=CHARGER_SWITCH, power_entity=CARPORT_POWER)),
        vehicle_sub(TESLA, "Tesla", tesla_data(home_entity=TESLA_PLACE, control="car")),
        vehicle_sub(MERCEDES, "Leaf", mercedes_data(control="charger")),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    household = entry.runtime_data
    await household.async_update_settings({"recognition": True})
    await settle(hass, freezer)
    await later(hass, freezer, 60)
    # The Tesla falls asleep: its streamed values unknown, its switch still there.
    for entity in (CABLE, CHARGING):
        hass.states.async_set(entity, "unknown")
    await later(hass, freezer, 600)
    switches.calls.clear()
    hass.states.async_set(CHARGER_SWITCH, "on")
    # The Leaf on the socket.
    kw(hass, CARPORT_POWER, 2.3)
    for _ in range(10):
        await later(hass, freezer, 30)
    assert household.chargers[CARPORT].occupant == MERCEDES
    assert household.recognition.route(MERCEDES)[0] == f"charger:{CARPORT}"
    assert ("turn_off", CHARGER_SWITCH) in switches.calls


async def test_no_exact_edge_while_a_polled_charger_is_silent(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """R11 (XH11b): two chargers at home, a live one and a polled Zaptec. The Tesla is plugged into the Zaptec and a
    guest into the live one 3 s later at the same power: the live one's plug-in coincides with the Tesla's. Until the
    Zaptec has reported, nothing is paused for the Tesla at the live charger (a guest would be controlled as it)."""
    registry = er.async_get(hass)
    zaptec = registry.async_get_or_create(
        "sensor", "zaptec", "z1_charger_mode", suggested_object_id="zaptec_mode"
    ).entity_id
    set_prices(hass, now, NIGHT)
    set_tesla(hass, cable=False)
    hass.states.async_set(TESLA_PLACE, "home")
    kw(hass, TESLA_POWER, 0)
    hass.states.async_set(CHARGER_CAR, "off")
    kw(hass, CARPORT_POWER, 0)
    hass.states.async_set(CHARGER_SWITCH, "on")
    hass.states.async_set(zaptec, "disconnected")
    zap = {
        "power": 11.0,
        "connected_entity": zaptec,
        "unplugged_states": ["disconnected"],
        "plugged_states": ["connected_charging", "connected_requesting"],
    }
    entry = entry_with(
        charger_sub(
            carport_data(switch_entity=CHARGER_SWITCH, connected_entity=CHARGER_CAR, power_entity=CARPORT_POWER)
        ),
        ConfigSubentryDataWithId(
            data=zap, subentry_id="zaptec_id", subentry_type="charger", title="Zaptec", unique_id=None
        ),
        vehicle_sub(TESLA, "Tesla", tesla_data(home_entity=TESLA_PLACE, power_entity=TESLA_POWER, charger="auto")),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    household = entry.runtime_data
    await household.async_update_settings({"recognition": True})
    await settle(hass, freezer)
    switches.calls.clear()
    start = dt_util.now()
    set_tesla(hass, cable=True, charging=True, switch=True)
    kw(hass, TESLA_POWER, 11)
    await hass.async_block_till_done()
    freezer.move_to(start + timedelta(seconds=3))
    hass.states.async_set(CHARGER_CAR, "on")
    kw(hass, CARPORT_POWER, 11)
    await hass.async_block_till_done()
    for _ in range(4):
        await later(hass, freezer, 15)
    # EV Planner stops the Tesla by its own switch while it is not sure (its plan is to wait): its power falls, the
    # live charger goes on drawing (the guest).
    assert ("turn_off", CHARGE_SWITCH) in switches.calls
    set_tesla(hass, cable=True, charging=False, switch=False)
    kw(hass, TESLA_POWER, 0)
    for _ in range(6):
        await later(hass, freezer, 15)
    # Two minutes on: the Zaptec has not reported; the live charger (the guest) is not paused for the Tesla.
    assert ("turn_off", CHARGER_SWITCH) not in switches.calls
    assert household.chargers[CARPORT].occupant != TESLA
    # The Zaptec reports the Tesla: it is there, and the guest stays a guest.
    hass.states.async_set(zaptec, "connected_requesting")
    for _ in range(6):
        await later(hass, freezer, 30)
    assert ("turn_off", CHARGER_SWITCH) not in switches.calls
    assert household.chargers[CARPORT].occupant != TESLA
    assert household.vehicles[TESLA].hands_off == "waiting_other_charger"


# ----------------------------------------------------------------------
# Rule 0 and R0-A/R0-B: a household with no sensors to tell by behaves as today, also with the new recognition on.


@pytest.mark.parametrize("name", list(SITUATIONS))
async def test_where_no_sensor_can_tell_the_setup_decides(
    hass: HomeAssistant,
    now: datetime,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    name: str,
) -> None:
    """The frozen household of rule 0 (a carport with nothing to read, a Tesla without a place of its own, a Mercedes
    with no sensors) with "Ny bil-genkendelse" on: the setup decides where no sensor can (R0-A: the Tesla is at home
    when it says it is plugged in; R0-B: the carport has its own car), and the plans, targets and commands are those
    of tests/golden/without_insight.json."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    household = mock_config_entry.runtime_data
    household.settings["recognition"] = True
    household.recognition.refresh_profile()
    for step in SITUATIONS[name]:
        await step(hass, household)
    await settle(hass, freezer)
    for _ in range(3):
        await later(hass, freezer, 20)
    found = {"evening": snapshot(household)}
    await move(hass, freezer, now + timedelta(hours=10, minutes=30))
    found["morning"] = snapshot(household)
    found["commands"] = [list(call) for call in switches.calls]
    golden = json.loads(GOLDEN.read_text())[name]
    if name == "charge_now":
        # The one difference: today's check that the car started sends the start again when the car does not say it
        # charges; with the new recognition the start is sent again only when the car was away (K4).
        assert golden["commands"] == [["turn_on", CHARGE_SWITCH]] * 2
        golden = {**golden, "commands": [["turn_on", CHARGE_SWITCH]]}
    assert found == golden


# ----------------------------------------------------------------------
# D16: the shadow scores itself, and Test opsætning recommends it; it never turns itself on.


async def test_after_14_days_right_the_selftest_recommends_it_and_it_never_turns_itself_on(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls, notify: Any
) -> None:
    entry = await setup(hass, now, freezer, mercedes=False)
    household = entry.runtime_data
    rec = household.recognition
    assert rec.since is not None and not rec.steers
    assert rec.recommend(dt_util.now()) is None  # not 14 days yet
    # Three cases settled by proof, the shadow right in each (as the late Monta, #58).
    for n in range(3):
        rec.cases.append(
            {
                "at": (dt_util.now() + timedelta(days=n)).isoformat(),
                "t": 0,
                "kind": "occupant",
                "subject": CARPORT,
                "today": None,
                "model": TESLA,
                "result": "model",
                "truth": TESLA,
            }
        )
    await move(hass, freezer, rec.since + timedelta(days=14, minutes=1))
    assert rec.recommend(dt_util.now()) == {"right": 3, "total": 3}
    rows = [row for row in await async_run(household) if row["key"] == "recognition_ready"]
    assert rows == [{"key": "recognition_ready", "state": "info", "name": None, "vars": {"right": 3, "total": 3}}]
    # It does not turn itself on, and nobody is told by a message.
    assert household.settings["recognition"] is False and not rec.steers
    assert not [call for call in notify.calls if "genkendelse" in str(call).casefold()]
    # One case where it was wrong and today right, within the 14 days: no recommendation.
    rec.cases.append(
        {
            "at": dt_util.now().isoformat(),
            "t": 0,
            "kind": "occupant",
            "subject": CARPORT,
            "today": TESLA,
            "model": "foreign",
            "result": "today",
            "truth": TESLA,
        }
    )
    assert rec.recommend(dt_util.now()) is None
    # The counts are in the support file.
    assert "score" in rec.support() and rec.support()["recommend"] is None


async def test_the_new_recognition_is_off_by_default_and_its_record_is_kept(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer, mercedes=False)
    household = entry.runtime_data
    assert household.settings["recognition"] is False
    stored = household.stored_data()["recognition"]
    assert stored["since"] and stored["memory"] == {"pairs": {}, "holds": []}
    household.recognition.load({**stored, "counts": {"cases": 4}})
    assert household.recognition.to_store()["counts"] == {"cases": 4}


async def test_stored_pairings_and_holds_become_the_models_memory_and_nothing_is_deleted(
    hass: HomeAssistant,
    now: datetime,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    hass_storage: dict[str, Any],
) -> None:
    """Migration (2.5.2b32): a household from before has today's pairing (the Tesla at the carport) and a held
    charger. The model starts with them as its memory; the stored pairing, the hold and every setting are kept."""
    data = {
        "settings": {"hold_unknown": [CARPORT], "language": "da"},
        "chargers": {CARPORT: {"occupant": TESLA, "found_by": "found", "hold_sent": True}},
        "vehicles": {TESLA: {"at_charger": CARPORT, "elsewhere": True}},
    }
    entry = await setup(hass, now, freezer, mercedes=False, stored=(hass_storage, data), plugged=True)
    household = entry.runtime_data
    model = household.recognition.model
    assert model.chs[CARPORT] is not None and model.chs[CARPORT].occupant == TESLA
    # The hold it was given is let go of: the car in it is the household's (known from the memory).
    assert [e for e in model.log if e["kind"] == "match" and e["by"] == "restored"]
    assert [e for e in model.log if e["kind"] == "release" and e["charger"] == CARPORT]
    # Nothing of the household's own is deleted: the settings, the pairing as stored.
    assert household.settings["hold_unknown"] == [CARPORT] and household.settings["language"] == "da"
    stored = household.stored_data()
    assert stored["chargers"][CARPORT]["occupant"] == TESLA
    assert stored["recognition"]["memory"]["pairs"] == {CARPORT: TESLA}


async def test_after_three_lost_commands_the_selftest_says_so(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer, steer=True, mercedes=False)
    household = entry.runtime_data
    # The carport takes the command and does not do it: its switch still shows "on" after it had its time.
    switches.mirror = False
    hass.states.async_set(CHARGER_CAR, "on")
    set_tesla(hass, cable=True)
    for _ in range(16):
        await later(hass, freezer, 30)
        hass.states.async_set(CHARGER_SWITCH, "on", {"n": dt_util.now().isoformat()})
    # Sent once, then again three times (K4), then Test opsætning says so.
    assert switches.calls.count(("turn_off", CHARGER_SWITCH)) == 4
    rows = [row for row in await async_run(household) if row["key"] == "command_lost"]
    assert rows and rows[0]["state"] == "warn" and rows[0]["name"] == "Carport"


async def test_while_it_runs_in_the_shadow_the_selftest_says_how_it_does_once_a_day(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """2.5.2b33: off, Test opsætning has an info line "Ny bil-genkendelse: N dage, X af Y rigtige", counted once a day;
    after 14 days right, the recommendation instead; turned on, neither."""
    entry = await setup(hass, now, freezer, mercedes=False)
    household = entry.runtime_data
    rec = household.recognition

    def rows() -> list[dict[str, Any]]:
        return [row for row in rec.checks(dt_util.now()) if row["key"].startswith("recognition_")]

    assert rows() == [
        {"key": "recognition_progress", "state": "info", "name": None, "vars": {"days": 0, "right": 0, "total": 0}}
    ]

    def case(result: str) -> dict[str, Any]:
        return {"at": dt_util.now().isoformat(), "t": 0, "kind": "occupant", "subject": CARPORT, "result": result}

    rec.cases += [case("model"), case("both"), case("today"), case("expired")]
    await move(hass, freezer, rec.since + timedelta(days=3, hours=1))
    assert rows()[0]["vars"] == {"days": 3, "right": 2, "total": 3}
    # Counted once a day: a case settled later the same day shows the next day.
    rec.cases.append(case("model"))
    assert rows()[0]["vars"] == {"days": 3, "right": 2, "total": 3}
    await move(hass, freezer, rec.since + timedelta(days=4, hours=1))
    assert rows()[0]["vars"] == {"days": 4, "right": 3, "total": 4}
    selftest = [row for row in await async_run(household) if row["key"] == "recognition_progress"]
    assert selftest and selftest[0]["state"] == "info"
    # After 14 days without "today" right in the window: the recommendation, not the progress line.
    rec.cases = [case("model") for _ in range(3)]
    await move(hass, freezer, rec.since + timedelta(days=30))
    assert [row["key"] for row in rows()] == ["recognition_ready"]
    # On: neither.
    await household.async_update_settings({"recognition": True})
    assert rows() == []
