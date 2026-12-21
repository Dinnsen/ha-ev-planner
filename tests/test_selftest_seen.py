"""Test opsætning's findings from what the cars and chargers reported (PLAN.md §4.1; 2.5.2b33): lag_exceeded,
contradiction and no_zone, measured from the readings EV Planner has anyway. Findings only: nothing else changes, but
a sensor seen later than its table's lag is waited for longer by the new recognition (PLAN.md: "den er sat op")."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.ev_household_planner.selftest import async_run

from .conftest import CABLE, CARPORT, CHARGER_CAR, CHARGING, TESLA, SwitchCalls, move
from .test_identify_ha import CARPORT_POWER, TESLA_PLACE, TESLA_POWER, kw, setup


async def _minutes(hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: float) -> None:
    for _ in range(int(minutes)):
        await move(hass, freezer, dt_util.now() + timedelta(minutes=1))


def _rows(household: Any, key: str) -> list[dict[str, Any]]:
    return [row for row in household.recognition.checks(dt_util.now()) if row["key"] == key]


async def test_a_car_that_reports_its_plug_in_later_than_its_lag_is_said_and_waited_for(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer, mercedes=False)
    household = entry.runtime_data
    rec = household.recognition
    lag_before = rec.model.p.cars[TESLA].plug.lag
    # The carport shows the car at once; the car's own cable sensor says so 4 minutes later.
    hass.states.async_set(CHARGER_CAR, "on")
    await _minutes(hass, freezer, 4)
    hass.states.async_set(CABLE, "on")
    await _minutes(hass, freezer, 1)
    rows = _rows(household, "lag_exceeded")
    assert rows == [{"key": "lag_exceeded", "state": "warn", "name": "Tesla", "vars": {"minutes": 4}}]
    lag = rec.model.p.cars[TESLA].plug.lag
    assert 240.0 <= lag < 270.0 and lag > lag_before
    assert rec.to_store()["lags"] == {CABLE: lag}
    assert any(row["key"] == "lag_exceeded" for row in await async_run(household))
    # On time (within its lag and the margin): nothing more.
    hass.states.async_set(CABLE, "off")
    hass.states.async_set(CHARGER_CAR, "off")
    await _minutes(hass, freezer, 2)
    hass.states.async_set(CHARGER_CAR, "on")
    await move(hass, freezer, dt_util.now() + timedelta(seconds=20))
    hass.states.async_set(CABLE, "on")
    await _minutes(hass, freezer, 1)
    assert len(rec.late[CABLE]) == 1
    # A week later it is no longer said; the lag it was given is kept.
    await move(hass, freezer, dt_util.now() + timedelta(days=8))
    assert _rows(household, "lag_exceeded") == []
    assert rec.model.p.cars[TESLA].plug.lag == lag


async def test_two_sensors_of_a_car_or_charger_that_contradict_each_other_three_times_a_week(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer, mercedes=False)
    household = entry.runtime_data
    for n in (1, 2, 3):
        # The Tesla's cable sensor says "not plugged in" while its charging status says it charges; the carport's
        # plug says "no car" while it gives 11 kW.
        hass.states.async_set(CHARGING, "on")
        kw(hass, CARPORT_POWER, 11)
        await _minutes(hass, freezer, 4)
        hass.states.async_set(CHARGING, "off")
        kw(hass, CARPORT_POWER, 0)
        await _minutes(hass, freezer, 2)
        assert len(household.recognition.contra[TESLA]) == n
        assert len(household.recognition.contra[CARPORT]) == n
        if n < 3:
            assert _rows(household, "contradiction") == []
    rows = _rows(household, "contradiction")
    assert {row["name"] for row in rows} == {"Tesla", "Carport"}
    assert all(row["state"] == "warn" and row["vars"] == {"n": 3} for row in rows)
    # A moment's disagreement (the two report at different times) is none.
    hass.states.async_set(CHARGING, "on")
    await move(hass, freezer, dt_util.now() + timedelta(seconds=40))
    hass.states.async_set(CHARGING, "off")
    await _minutes(hass, freezer, 3)
    assert len(household.recognition.contra[TESLA]) == 3


async def test_a_car_that_charges_at_home_while_its_location_says_elsewhere_on_three_days(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await setup(hass, now, freezer, mercedes=False)
    household = entry.runtime_data
    rec = household.recognition
    for day in (0, 1, 2):
        await move(hass, freezer, now + timedelta(days=day, hours=3))
        # Plugged in at the carport and charging, while its location says "Grandma's" (a zone no place has).
        hass.states.async_set(TESLA_PLACE, "Grandma")
        hass.states.async_set(CHARGER_CAR, "on")
        hass.states.async_set(CABLE, "on")
        hass.states.async_set(CHARGING, "on")
        kw(hass, CARPORT_POWER, 11)
        kw(hass, TESLA_POWER, 11)
        await _minutes(hass, freezer, 3)
        assert len(rec.no_zone[TESLA]) == day + 1, rec.no_zone
        if day < 2:
            assert _rows(household, "no_zone") == []
        hass.states.async_set(CHARGING, "off")
        kw(hass, CARPORT_POWER, 0)
        kw(hass, TESLA_POWER, 0)
        hass.states.async_set(CABLE, "off")
        hass.states.async_set(CHARGER_CAR, "off")
        hass.states.async_set(TESLA_PLACE, "home")
        await _minutes(hass, freezer, 2)
    assert _rows(household, "no_zone") == [{"key": "no_zone", "state": "info", "name": "Tesla", "vars": {"days": 3}}]
    # Kept over a restart of the adapter's record.
    stored = rec.to_store()
    assert stored["seen"]["no_zone"][TESLA] == rec.no_zone[TESLA]
    rec.no_zone = {}
    rec.load(stored)
    assert len(rec.no_zone[TESLA]) == 3
    assert CARPORT not in rec.no_zone
