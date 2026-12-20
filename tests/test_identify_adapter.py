"""The new car recognition's adapter, piece by piece (2.5.2b32): readings into signals, the shadow's cases and their
proof, the support file's block and the timeline's lines."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, State
from homeassistant.util import dt as dt_util

from custom_components.ev_household_planner import timeline
from custom_components.ev_household_planner.pairing import Recognition, _plain_json, number_of, power_kw
from custom_components.ev_household_planner.support import async_bundle

from .conftest import CARPORT, CHARGER_CAR, MERCEDES, TESLA, SwitchCalls, settle
from .test_identify_ha import CARPORT_POWER, MERC_PLUG, kw, later, setup


def test_values_as_the_model_reads_them() -> None:
    assert power_kw(State("sensor.p", "2300", {"unit_of_measurement": "W"})) == 2.3
    assert power_kw(State("sensor.p", "0.011", {"unit_of_measurement": "MW"})) == 11.0
    assert power_kw(State("sensor.p", "unavailable")) is None
    assert number_of(State("sensor.p", "abc")) is None
    assert _plain_json({"a": {1, 2}, "b": float("inf"), "c": -float("inf"), "d": float("nan"), "e": (1.23456,)}) == {
        "a": [1, 2],
        "b": "inf",
        "c": "-inf",
        "d": None,
        "e": [1.235],
    }


async def test_a_recognition_that_has_not_started_says_so(hass: HomeAssistant, init_integration: Any) -> None:
    household = init_integration.runtime_data
    idle = Recognition(household)
    assert idle.support() == {"running": False}
    assert idle.checks(dt_util.now()) == []
    assert idle.route(TESLA) == (None, "not_known")
    idle.plan(TESLA, "charge")
    idle.correct(CARPORT, TESLA)
    idle.tick(dt_util.now())
    idle.refresh_profile()
    idle.load(
        {
            "since": "2026-12-01T00:00:00+00:00",
            "cases": [{"x": 1}, "no"],
            "counts": {"cases": 2, "x": "y"},
            "memory": {"pairs": {}},
            "hands_off": {CARPORT: 90},
        }
    )
    assert idle.cases == [{"x": 1}] and idle.counts == {"cases": 2} and idle.to_store()["hands_off"] == {CARPORT: 90}


async def test_readings_into_signals(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer)
    rec = entry.runtime_data.recognition
    vehicle = entry.runtime_data.vehicles[TESLA]
    sig = rec._signal("car", TESLA, "charging", vehicle.charging_entity, State(vehicle.charging_entity, "on"))
    assert sig == {"k": "car", "id": TESLA, "s": "charging", "v": "charging"}
    sig = rec._signal("car", TESLA, "charging", vehicle.charging_entity, State(vehicle.charging_entity, "unknown"))
    assert sig["v"] is None
    sig = rec._signal("car", TESLA, "lever", "switch.x", State("switch.x", "unavailable"))
    assert sig["v"] is None
    assert rec._signal("charger", CARPORT, "lever", "switch.y", State("switch.y", "unknown")) is None
    assert rec._signal("car", TESLA, "nothing", "x.y", None) is None
    assert rec._signal("charger", CARPORT, "nothing", "x.y", None) is None
    assert rec._place("device_tracker.t", "Somewhere else") == "away"
    assert rec._place("binary_sensor.t", "off") == "away"
    assert rec._place("device_tracker.t", None) is None
    support = rec.support()
    assert support["running"] and support["profile"]["cars"][TESLA]["lever"] is not None
    assert support["inputs"] and support["routes"][TESLA]["why"] == "not_plugged"


async def test_the_shadow_scores_a_case_by_the_battery_and_by_a_correction(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer)
    household = entry.runtime_data
    rec = household.recognition
    t = dt_util.now().timestamp()
    soc0 = rec._last_soc(TESLA)
    # A case: today says the Mercedes is in the carport, the shadow says the Tesla. The carport delivers, and the
    # Tesla's battery rises: the Tesla it was.
    rec._open_case(f"occupant:{CARPORT}", MERCEDES, TESLA, t)
    hass.states.async_set(CHARGER_CAR, "on")
    kw(hass, CARPORT_POWER, 11)
    await later(hass, freezer, 60)
    hass.states.async_set("sensor.tesla_battery", str((soc0 or 50) + 3), {"unit_of_measurement": "%"})
    await later(hass, freezer, 60)
    assert rec.cases[-1]["result"] == "model" and rec.cases[-1]["truth"] == TESLA
    # Another: the carport delivers for long and no car of the household rises: a guest (every car has a battery here?
    # The Mercedes has none, so this is not proof), then a correction on the carport's side settles it.
    rec._open_case(f"occupant:{CARPORT}", TESLA, "foreign", dt_util.now().timestamp())
    rec.correct(CARPORT, "guest")
    assert rec.cases[-1]["result"] == "model" and rec.cases[-1]["truth"] == "guest"
    # A case nothing settles expires after a day.
    rec._open_case(f"plugged:{MERCEDES}", True, False, dt_util.now().timestamp())
    case = rec.cases[-1]
    await later(hass, freezer, 25 * 3600)
    assert case["result"] == "expired"
    assert rec.counts["resolved"] == 2
    lines = timeline.lines(household.events.since(), lang="da", tz=dt_util.get_default_time_zone())
    assert any("Ny genkendelse ville sige" in line for line in lines)


async def test_the_support_file_has_the_identify_block(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer, steer=True)
    household = entry.runtime_data
    hass.states.async_set(MERC_PLUG, "on")
    hass.states.async_set(CHARGER_CAR, "on")
    for _ in range(4):
        await later(hass, freezer, 30)
    bundle = await async_bundle(hass, household, hours=1)
    block = bundle["identify"]
    assert block["running"] and block["steers"] and block["snapshot"]["chargers"][CARPORT]["occupant"] == MERCEDES
    assert block["log"] and block["inputs"]
    text = timeline.lines(household.events.since(), lang="en", tz=dt_util.get_default_time_zone())
    assert any(line.split(" ", 1)[1].startswith("Recognition: match") for line in text)
    await settle(hass, freezer)
    assert household.vehicles[MERCEDES].connected is True


async def test_a_charger_out_of_sight_meanwhile_does_not_stop_the_shadow(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer)
    rec = entry.runtime_data.recognition
    # A broken reading never takes EV Planner down.
    rec._feed(dt_util.now().timestamp(), {"k": "car", "id": "no_such_car", "s": "plug", "v": True})
    await later(hass, freezer, 30)
    assert rec.model is not None
    rec.stop()
    assert rec._timer is None


def test_an_unknown_timeline_word_stays_plain() -> None:
    now = dt_util.now()
    items = [
        {"at": (now - timedelta(minutes=1)).isoformat(), "kind": "refrain", "vehicle": "Tesla"},
        {"at": now.isoformat(), "kind": "give_back", "vehicle": "Tesla"},
    ]
    lines = timeline.lines(items, lang="da", tz=dt_util.get_default_time_zone(), now=now)
    assert any("pauses ikke" in line for line in lines) and any("grænse tilbage" in line for line in lines)
