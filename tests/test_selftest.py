"""Test your setup: the checks, the live start and stop, and the result that is kept."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.const import CONF_CURRENT_ENTITY, DOMAIN
from custom_components.ev_household_planner.selftest import (
    FAIL,
    OK,
    WARN,
    _async_one,
    async_run,
    async_start_stop,
    check,
    summary,
)
from custom_components.ev_household_planner.websocket import panel_state

from .conftest import CABLE, CARPORT, CHARGE_SWITCH, CHARGING, LIMIT, PRICE_ENTITY, SOC, SwitchCalls, move


def rows(result: list[dict], key: str) -> dict[str | None, str]:
    return {row["name"]: row["state"] for row in result if row["key"] == key}


async def test_the_checks_say_what_works(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    result = await async_run(init_integration.runtime_data)
    assert rows(result, "soc") == {"Tesla": OK, "Mercedes": WARN}  # the Mercedes has no battery sensor
    assert rows(result, "limit") == {"Tesla": OK}
    assert rows(result, "prices") == {None: OK}
    assert rows(result, "charger") == {"Carport": WARN}  # set up with nothing to read
    assert not [row for row in result if row["key"] == "startstop"]  # only when asked for


async def test_an_old_battery_reading_warns_and_a_missing_one_fails(
    hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    household = init_integration.runtime_data
    await move(hass, freezer, hass.states.get(SOC).last_updated + timedelta(hours=13))
    hass.states.async_set(PRICE_ENTITY, "1.0", hass.states.get(PRICE_ENTITY).attributes)
    assert rows(await async_run(household), "soc")["Tesla"] == WARN
    hass.states.async_set(SOC, "unavailable")
    assert rows(await async_run(household), "soc")["Tesla"] == FAIL
    hass.states.async_set(LIMIT, "80")
    hass.states.async_remove(LIMIT)
    assert rows(await async_run(household), "limit")["Tesla"] == FAIL


async def test_no_prices_fail(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    hass.states.async_remove(PRICE_ENTITY)
    assert rows(await async_run(init_integration.runtime_data), "prices") == {None: FAIL}


async def test_a_check_that_hangs_is_a_fail_and_the_others_go_on() -> None:
    async def hangs() -> list[dict]:
        await asyncio.sleep(10)
        return []

    assert await _async_one(hangs, "soc", 0.01) == [check("soc", FAIL, why="timeout")]

    async def breaks() -> list[dict]:
        raise ValueError("no")

    assert (await _async_one(breaks, "house", 1))[0]["vars"] == {"why": "error", "error": "ValueError"}
    assert summary([check("a", OK), check("b", WARN)]) == WARN
    assert summary([check("a", OK), check("b", FAIL)]) == FAIL


async def test_start_and_stop_puts_the_car_back(
    hass: HomeAssistant, init_integration: MockConfigEntry, switches: SwitchCalls
) -> None:
    household = init_integration.runtime_data
    hass.states.async_set(CABLE, "on")
    hass.states.async_set(CHARGING, "off")
    await hass.async_block_till_done()
    switches.calls.clear()

    async def starts(_seconds: float) -> None:
        hass.states.async_set(CHARGING, "on")
        await hass.async_block_till_done()

    result = await async_start_stop(household, dt_util.now(), wait=5, sleep=starts)
    assert result[0]["key"] == "startstop" and result[0]["state"] == OK
    assert ("turn_on", CHARGE_SWITCH) in switches.calls
    assert ("turn_off", CHARGE_SWITCH) in switches.calls


async def test_start_and_stop_that_does_not_charge_fails_and_still_stops(
    hass: HomeAssistant, init_integration: MockConfigEntry, switches: SwitchCalls
) -> None:
    household = init_integration.runtime_data
    hass.states.async_set(CHARGING, "off")
    await hass.async_block_till_done()
    switches.calls.clear()

    async def nothing(_seconds: float) -> None:
        return None

    result = await async_start_stop(household, dt_util.now(), wait=3, sleep=nothing)
    assert result[0]["state"] == FAIL and result[0]["vars"]["why"] == "no_charge"
    assert switches.calls[0] == ("turn_on", CHARGE_SWITCH)
    assert ("turn_off", CHARGE_SWITCH) in switches.calls


async def test_the_result_is_kept_shown_and_a_fail_is_a_repair_issue(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    household = init_integration.runtime_data
    hass.states.async_remove(PRICE_ENTITY)
    result = await household.selftest.async_run()
    assert result["state"] == FAIL
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"selftest_failed_{init_integration.entry_id}")
    assert issue is not None and "prices" in issue.translation_placeholders["checks"]
    state = panel_state(hass, household)
    assert state["selftest"]["state"] == FAIL and state["selftest"]["running"] is False
    assert any(item["kind"] == "selftest" for item in household.events.since())


async def test_the_test_from_the_panel_and_by_itself_after_an_update(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    hass_ws_client: Any,
    freezer: FrozenDateTimeFactory,
) -> None:
    household = init_integration.runtime_data
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/selftest", "live": False})
    msg = await client.receive_json()
    assert msg["success"] and msg["result"]["state"] in (OK, WARN, FAIL)
    assert household.selftest.version is not None
    # The same version again: nothing runs by itself.
    household.selftest.last = None
    household.selftest.version = "0.0.0"
    household.selftest.async_schedule_auto()
    await hass.async_block_till_done()
    assert household.selftest._timer is not None
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    await hass.async_block_till_done()
    assert household.selftest.last is not None and household.selftest.last["auto"] is True
    household.selftest.async_schedule_auto()
    await hass.async_block_till_done()
    assert household.selftest._timer is None  # this version is tested
    # A fixed problem clears the issue.
    issue_id = f"selftest_failed_{init_integration.entry_id}"
    hass.states.async_remove(PRICE_ENTITY)
    await household.selftest.async_run()
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None
    household.selftest.async_stop()


async def test_the_fuse_and_the_house_meter(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    from custom_components.ev_household_planner.selftest import check_fuse, check_house

    household = init_integration.runtime_data
    site = household.supply.site
    assert site is not None
    site.data["supply_meter"] = ["sensor.house_amps"]
    site.data["supply_limit"] = 25
    hass.states.async_set("sensor.house_amps", "12")
    assert check_house(household, dt_util.now())[0]["state"] == OK
    hass.states.async_set("sensor.house_amps", "unavailable")
    assert check_house(household, dt_util.now())[0]["state"] == FAIL
    rows = check_fuse(household, dt_util.now())
    assert rows and rows[0]["key"] == "fuse" and rows[0]["vars"]["fuse"] == 25


async def test_a_charger_entity_that_does_not_answer_is_named_and_its_new_one_used(
    hass: HomeAssistant, init_integration: MockConfigEntry, hass_ws_client: Any
) -> None:
    """2.5.0b84 (a tester): "1 svarer ikke" said not which; now the entity, and the one that took its place on the device."""
    other = MockConfigEntry(domain="test")
    other.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(config_entry_id=other.entry_id, identifiers={("test", "box")})
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "number", "test", "old", device_id=device.id, suggested_object_id="box_max_current"
    )
    new = registry.async_get_or_create(
        "number", "test", "new", device_id=device.id, suggested_object_id="box_charger_max_current"
    )
    hass.states.async_set(old.entity_id, "unavailable")
    hass.states.async_set(new.entity_id, "16", {"friendly_name": "Box charger max current"})
    hass.states.async_set("sensor.box_power", "0")
    entry = init_integration
    subentry = entry.subentries[CARPORT]
    hass.config_entries.async_update_subentry(
        entry, subentry, data={**subentry.data, CONF_CURRENT_ENTITY: old.entity_id}
    )
    await hass.async_block_till_done()

    result = await async_run(entry.runtime_data)
    row = next(row for row in result if row["key"] == "charger")
    assert row["state"] == FAIL and row["vars"]["silent"] == 1 and row["vars"]["charger"] == CARPORT
    bad = row["vars"]["bad"]
    assert [(b["role"], b["entity"], b["state"]) for b in bad] == [("current", old.entity_id, "unavailable")]
    assert bad[0]["choices"] == [{"entity": new.entity_id, "name": "Box charger max current"}]

    client = await hass_ws_client(hass)
    base = {"type": f"{DOMAIN}/charger_entity", "entry_id": entry.entry_id, "charger": CARPORT}
    # Not another kind of entity, and not a role the charger has no entity for.
    await client.send_json({"id": 1, **base, "role": "current", "entity_id": "sensor.box_power"})
    assert not (await client.receive_json())["success"]
    await client.send_json({"id": 2, **base, "role": "switch", "entity_id": "switch.tesla_charge"})
    assert not (await client.receive_json())["success"]
    await client.send_json({"id": 3, **base, "role": "current", "entity_id": new.entity_id})
    assert (await client.receive_json())["success"]
    await hass.async_block_till_done()
    assert entry.subentries[CARPORT].data[CONF_CURRENT_ENTITY] == new.entity_id
    assert entry.subentries[CARPORT].data["power"] == 11.0


async def test_zaptec_without_a_car_answers_once_one_is_plugged_in_and_another_charger_at_home_is_said(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """2.5.0b89 (a tester): Zaptec 0.8 makes its "Charging" switch unavailable while no car is in the charger, and
    a car charged at a Clever box at home that EV Planner does not have."""
    entry = init_integration
    household = entry.runtime_data
    subentry = entry.subentries[CARPORT]
    hass.states.async_set("switch.box_charging", "unavailable")
    hass.states.async_set("sensor.box_mode", "disconnected")
    hass.config_entries.async_update_subentry(
        entry,
        subentry,
        data={
            **subentry.data,
            "switch_entity": "switch.box_charging",
            "connected_entity": "sensor.box_mode",
            "unplugged_states": ["disconnected"],
        },
    )
    await hass.async_block_till_done()
    household = entry.runtime_data
    row = next(row for row in await async_run(household) if row["key"] == "charger")
    assert (row["state"], row["vars"].get("why")) == (WARN, "no_car")
    # A car in the charger and the switch still silent: that is a fault.
    hass.states.async_set("sensor.box_mode", "connected_requesting")
    await hass.async_block_till_done()
    row = next(row for row in await async_run(household) if row["key"] == "charger")
    assert row["state"] == FAIL and row["vars"]["silent"] == 1

    # Another charger at home this week: said, by the car's name.
    car = next(iter(household.vehicles.values()))
    car.other_charger_at = dt_util.now() - timedelta(days=2)
    rows = [row for row in await async_run(household) if row["key"] == "other_charger"]
    assert [(row["state"], row["name"]) for row in rows] == [(OK, car.name)]
    car.other_charger_at = dt_util.now() - timedelta(days=8)
    assert not [row for row in await async_run(household) if row["key"] == "other_charger"]


# ----------------------------------------------------------------------
# What the cars and chargers report (2.5.2b32, the plan's §4.1): what is missing, and what is recommended.


def keyed(result: list[dict]) -> dict[tuple[str, str | None], str]:
    return {(row["key"], row["name"]): row["state"] for row in result}


async def test_the_sensors_each_car_and_charger_lacks_are_said(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    household = init_integration.runtime_data
    found = keyed(await async_run(household))
    # The Tesla: a cable and a charging state, no location of its own, no power.
    assert found[("car_no_location", "Tesla")] == WARN
    assert found[("car_no_power", "Tesla")] == "info"
    assert ("car_no_plug", "Tesla") not in found
    # The Mercedes says nothing of itself: no plug, no location; the carport cannot see it either.
    assert found[("car_no_plug", "Mercedes")] == WARN
    assert found[("car_no_location", "Mercedes")] == WARN
    assert ("car_no_power", "Mercedes") not in found
    assert found[("charger_no_plug", "Carport")] == "info"
    assert found[("charger_no_power", "Carport")] == "info"
    assert found[("relay_manual_car", "Carport")] == "info"
    # Recommendations never make the result a warning by themselves.
    assert summary([check("car_no_power", "info")]) == OK


async def test_a_location_a_lag_and_a_stop_that_ends_the_session_are_said(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    household = init_integration.runtime_data
    registry = er.async_get(hass)
    plug = registry.async_get_or_create("binary_sensor", "mbapi2020", "eqb_coupler", suggested_object_id="eqb_plug")
    slow = registry.async_get_or_create("binary_sensor", "tesla_fleet", "m3_cable", suggested_object_id="m3_cable")
    switch = registry.async_get_or_create("switch", "ocpp", "cp1_charge_control", suggested_object_id="cp_control")
    tesla, mercedes = household.vehicles["tesla_id"], household.vehicles["mercedes_id"]
    tesla.config.update({"connected_entity": slow.entity_id, "home_entity": "binary_sensor.tesla_home"})
    mercedes.config.update({"connected_entity": plug.entity_id, "home_entity": "person.someone"})
    household.chargers[CARPORT].config["switch_entity"] = switch.entity_id
    household.settings["hold_unknown"] = [CARPORT]
    found = keyed(await async_run(household))
    assert found[("car_location_home_only", "Tesla")] == "info"
    assert found[("car_slow", "Tesla")] == "info"
    assert found[("car_location_proxy", "Mercedes")] == WARN
    assert found[("car_lag_modes", "Mercedes")] == WARN
    assert found[("charger_stop_ends", "Carport")] == WARN
    assert found[("hold_without_lever", "Carport")] == WARN
    # With a current to pause it by 0 A, neither.
    household.chargers[CARPORT].config[CONF_CURRENT_ENTITY] = "number.carport_current"
    found = keyed(await async_run(household))
    assert ("charger_stop_ends", "Carport") not in found and ("hold_without_lever", "Carport") not in found


async def test_a_car_plugged_in_at_home_that_no_charger_showed_is_said_until_the_place_says_so(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    household = init_integration.runtime_data
    now = dt_util.now()
    household.vehicles["tesla_id"].other_charger_log = [(now - timedelta(days=1)).isoformat(), now.isoformat()]
    rows_ = [row for row in await async_run(household) if row["key"] == "other_charge_point"]
    assert rows_ == [{"key": "other_charge_point", "state": WARN, "name": "Tesla", "vars": {"n": 2}}]
    # "Vi lader også her på et ladepunkt, EV Planner ikke ser": then it is no finding.
    await household.async_update_settings({"places": {"home": {"other_charge_points": True}}})
    assert household.other_points("home")
    assert not [row for row in await async_run(household) if row["key"] == "other_charge_point"]
    assert panel_state(hass, household)["sites"][0]["other_points"] is True
