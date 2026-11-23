"""Test your setup: the checks, the live start and stop, and the result that is kept."""

from __future__ import annotations

import asyncio
from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.const import DOMAIN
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

from .conftest import CABLE, CHARGE_SWITCH, CHARGING, LIMIT, PRICE_ENTITY, SOC, SwitchCalls, move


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
