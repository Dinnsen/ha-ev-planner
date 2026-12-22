"""The level estimated between late readings (GitHub #52, osos; rule 40, 2.5.2b33).

An ID.4 (77 kWh) read through VW Group's EU Data Act: its level can only be read, and comes an hour late (each reading
is the level of an hour before), every half hour. The go-e charger has an energy meter. Without the estimate the car
charged an hour past its target before a reading showed it; with it, it stops at the target within 2 %.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.selftest import async_run
from custom_components.ev_household_planner.soc_estimate import SocEstimate
from custom_components.ev_household_planner.websocket import vehicle_state

from .conftest import (
    CHARGER_SWITCH,
    NIGHT,
    SOC,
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

METER = "sensor.goe_energy"
POWER = "sensor.goe_power"
KW = 11.0
CAPACITY = 77.0
TRUE_EFFICIENCY = 0.88  # a little less than EV Planner's 0.9: the estimate is still within 2 %


async def _setup(hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory) -> tuple[Any, MockConfigEntry]:
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=50, limit=100)
    hass.states.async_set(CHARGER_SWITCH, "off")
    hass.states.async_set(METER, "1000.0", {"unit_of_measurement": "kWh"})
    hass.states.async_set(POWER, "0", {"unit_of_measurement": "kW"})
    entry = entry_with(
        charger_sub(carport_data(power=KW, switch_entity=CHARGER_SWITCH, energy_entity=METER, power_entity=POWER)),
        vehicle_sub(
            TESLA,
            "ID.4",
            tesla_data(
                battery_capacity=CAPACITY,
                charge_power=KW,
                imported_speed=None,
                control="charger",
                control_entity=None,
                charging_entity=None,
                target_entity=None,
            ),
        ),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    await household.async_set_vehicle(TESLA, {"ready_by": "07:00", "target_soc": 80, "mode": "smart"})
    await settle(hass, freezer)
    return household, entry


async def _night(hass: HomeAssistant, freezer: FrozenDateTimeFactory, household: Any) -> tuple[float, list[float]]:
    """The night, minute by minute: the battery takes what the charger gives; a reading every 30 min, an hour old."""
    true_soc, meter = 50.0, 1000.0
    history: list[float] = []
    shown: list[float] = []
    estimated: list[int] = []
    start = dt_util.now()
    for minute in range(11 * 60):
        on = hass.states.get(CHARGER_SWITCH).state == "on" and true_soc < 100
        if on:
            true_soc = min(100.0, true_soc + KW / 60 * TRUE_EFFICIENCY / CAPACITY * 100)
            meter += KW / 60
        history.append(true_soc)
        hass.states.async_set(METER, f"{meter:.3f}", {"unit_of_measurement": "kWh"})
        hass.states.async_set(POWER, str(KW if on else 0.0), {"unit_of_measurement": "kW"})
        if minute % 30 == 29 and minute >= 60:
            hass.states.async_set(SOC, str(round(history[minute - 60])), {"unit_of_measurement": "%"})
        await move(hass, freezer, start + timedelta(minutes=minute + 1))
        car = household.vehicles[TESLA]
        shown.append(car.current_soc)
        if vehicle_state(household, car)["soc_estimated"]:
            estimated.append(minute)
    household.test_estimated = estimated
    return true_soc, shown


async def test_a_charge_whose_level_comes_an_hour_late_stops_at_the_target(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    household, _entry = await _setup(hass, now, freezer)
    car = household.vehicles[TESLA]
    true_soc, shown = await _night(hass, freezer, household)
    assert abs(true_soc - 80) <= 2, true_soc
    # The level shown while it charged was the estimate (never the hour-old reading alone), shown as "ca.".
    assert max(shown) <= 82
    assert len(household.test_estimated) > 60
    # The delay was learned from the readings (an hour, give or take a step of the level).
    assert car.soc_guess.lag is not None and 50 * 60 <= car.soc_guess.lag <= 75 * 60, car.soc_guess.lag
    # It is kept over a restart.
    assert SocEstimate.from_dict(car.to_store()["soc_guess"]).lags == pytest.approx(car.soc_guess.lags, abs=0.1)


async def test_without_the_estimate_it_charged_far_past_the_target(
    hass: HomeAssistant,
    now: datetime,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(SocEstimate, "estimate", lambda self, *args, **kwargs: None)
    household, _entry = await _setup(hass, now, freezer)
    true_soc, _shown = await _night(hass, freezer, household)
    assert true_soc > 80 + 5, true_soc


def test_a_reading_with_its_own_time_and_an_old_reading_that_comes_again() -> None:
    """Its own time is its moment; an old level that comes again moves nothing back; after the charger stopped, a
    reading from after the last of it is the level as it is."""
    guess = SocEstimate()
    t0 = 1_000_000.0
    guess.reading(50, t0, None, 5.0, 77.0, 0.9)
    for minute in range(1, 61):
        guess.add(t0 + minute * 60, 11 / 60, since=t0 + (minute - 1) * 60)
    now = t0 + 3600
    assert guess.estimate(now, 77.0, 0.9, 5.0) == pytest.approx(50 + 11 * 0.9 / 77 * 100, abs=0.01)
    # The same old 50 again: nothing moves back.
    guess.reading(50, now, None, 5.0, 77.0, 0.9)
    assert guess.estimate(now, 77.0, 0.9, 5.0) == pytest.approx(62.86, abs=0.05)
    # A reading of 56 % with its own time half an hour ago: from then.
    guess.reading(56, now, now - 1800, 5.0, 77.0, 0.9)
    assert guess.estimate(now + 1, 77.0, 0.9, 5.0) == pytest.approx(56 + 5.5 * 0.9 / 77 * 100, abs=0.05)
    # The charger stopped; a reading after the last of it is the level: 61 %, though the estimate said 62.4.
    later = now + 2 * 3600
    guess.reading(61, later, None, 5.0, 77.0, 0.9)
    assert guess.estimate(later + 600, 77.0, 0.9, 5.0) is None
    assert guess.ref is not None and guess.ref[0] == 61
    # Never over the car's own limit.
    guess.add(later + 660, 20.0, since=later + 600)
    assert guess.estimate(later + 3600, 77.0, 0.9, 5.0, limit=70) == 70


async def test_the_selftest_says_a_late_level_needs_a_meter_on_the_charger(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """A level from VW Group's EU Data Act (or one learned to come 10 minutes late or more) is estimated from what the
    charger gives: without an energy or power sensor on the charger (or the car), Test opsætning says so."""
    er.async_get(hass).async_get_or_create("sensor", "cupra_eu_data_act", "id4_soc", suggested_object_id="id4_soc")
    set_prices(hass, now, NIGHT)
    hass.states.async_set("sensor.id4_soc", "50", {"unit_of_measurement": "%"})
    set_tesla(hass, soc=50)
    for meter in (False, True):
        extra = {"energy_entity": METER} if meter else {}
        entry = entry_with(
            charger_sub(carport_data(power=KW, switch_entity=CHARGER_SWITCH, **extra)),
            vehicle_sub(
                TESLA,
                "ID.4",
                tesla_data(soc_entity="sensor.id4_soc", control="charger", control_entity=None, power_entity=None),
            ),
        )
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        rows = [row for row in await async_run(entry.runtime_data) if row["key"] == "soc_no_meter"]
        assert bool(rows) is not meter, meter
        if rows:
            assert rows[0]["state"] == "info" and rows[0]["name"] == "ID.4"
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()
