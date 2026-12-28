"""A car at its target around its departure (PLANREGLER.md, rule 30; GitHub #55, 2.5.2b29).

The tester's two mornings (17/12 and 18/12, support file EVP-LKDZ, 2.5.2b28): an 8 kWh car at 100 % since the night,
kept charging ("holdes i gang"); the departure at 06.00 passed ("allerede ved målet"); at 06.18 the warmth took it to
99 %, a new plan "04:00-04:15" came (the next night's quarter) and a stop was sent to the charger it warmed from.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest

from .conftest import (
    CABLE,
    CHARGER_SWITCH,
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

POWER = "sensor.carport_power"
CAR_POWER = "sensor.car_power"
# Monday 20:00 and three nights on: cheapest 02-03 the first night, 04 the nights after.
DAY = [2.0] * 13
NIGHT_AFTER = [1.9, 1.8, 1.7, 1.6, 1.5, 1.4, 1.3, 1.2, 0.6, 1.0, 1.5]
PRICES = [1.8, 1.5, 1.2, 1.0, 0.9, 0.4, 0.3, 0.35, 0.8, 1.1, 1.6, *DAY, *NIGHT_AFTER, *DAY, *NIGHT_AFTER]


def _at(now: datetime, days: int, hour: int, minute: int = 0) -> datetime:
    return (now + timedelta(days=days)).replace(hour=hour, minute=minute, second=0, microsecond=0)


def _soc(hass: HomeAssistant, soc: float) -> None:
    hass.states.async_set(SOC, str(soc), {"unit_of_measurement": "%"})


def _draws(hass: HomeAssistant, kw: float) -> None:
    hass.states.async_set(POWER, str(kw), {"unit_of_measurement": "kW"})


def _stops(switches: SwitchCalls) -> list[tuple[str, str]]:
    return [call for call in switches.calls if call == ("turn_off", CHARGER_SWITCH)]


async def _setup(hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, **settings: object):
    """The tester's car: 8 kWh at 3.6 kW, controlled by the charger, ready at 06.00, 100 %, kept on at the target."""
    set_prices(hass, now, PRICES)
    set_tesla(hass, soc=40, limit=100)
    hass.states.async_set(CHARGER_SWITCH, "off")
    _draws(hass, 0)
    entry = entry_with(
        charger_sub(carport_data(power=3.6, switch_entity=CHARGER_SWITCH, power_entity=POWER)),
        vehicle_sub(
            TESLA,
            "Bil 1",
            tesla_data(
                battery_capacity=8.0,
                charge_power=3.6,
                imported_speed=45.0,
                control="charger",
                control_entity=None,
                charging_entity=None,
            ),
        ),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    await household.async_set_vehicle(TESLA, {"ready_by": "06:00", "keep_charger_on": True, **settings})
    await settle(hass, freezer)
    return household, household.vehicles[TESLA]


async def _night(hass: HomeAssistant, freezer: FrozenDateTimeFactory, car, switches: SwitchCalls) -> None:
    """The night's plan charges the car to 100 %, and the charger is kept on at the target after it."""
    first = car.plan.segments[0]
    await move(hass, freezer, first["start"] + timedelta(minutes=1))
    assert car.decision.reason == "planned" and hass.states.get(CHARGER_SWITCH).state == "on"
    _draws(hass, 3.6)
    await settle(hass, freezer)
    _soc(hass, 100)
    _draws(hass, 0)
    await settle(hass, freezer)
    await move(hass, freezer, car.plan.end + timedelta(minutes=1) if car.plan else first["end"])
    assert car.decision.reason == "keep_on" and hass.states.get(CHARGER_SWITCH).state == "on"


async def test_a_car_at_its_target_that_draws_around_its_departure_is_not_stopped(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    _household, car = await _setup(hass, now, freezer)
    for day in (1, 2):
        await _night(hass, freezer, car, switches)
        await move(hass, freezer, _at(now, day, 6, 0) + timedelta(seconds=5))
        assert car.plan is None and car.plan_error == "limit_not_above_soc"
        assert car.deadline == _at(now, day + 1, 6, 0) and car.last_deadline == _at(now, day, 6, 0)
        # 06.18: the car warms from the charger, and is at 99 %. No climate EV Planner can read.
        await move(hass, freezer, _at(now, day, 6, 18))
        switches.calls.clear()
        _draws(hass, 2.5)
        _soc(hass, 99)
        await settle(hass, freezer)
        assert car.decision.control == "charge" and car.decision.reason == "preheat"
        assert _stops(switches) == [] and hass.states.get(CHARGER_SWITCH).state == "on"
        # Rule 30, 1: the 1 % is the next stay's: never in a quarter that has passed.
        assert car.plan is not None and all(seg["end"] > _at(now, day, 6, 18) for seg in car.plan.segments)
        assert all(seg["end"] <= car.deadline for seg in car.plan.segments)
        await move(hass, freezer, _at(now, day, 6, 25))
        assert _stops(switches) == [] and car.decision.reason == "preheat"
        # 06.32: the car leaves.
        await move(hass, freezer, _at(now, day, 6, 32))
        hass.states.async_set(CABLE, "off")
        _draws(hass, 0)
        await settle(hass, freezer)
        assert car.reached_for is None
        # Home again in the afternoon, at 40 %.
        await move(hass, freezer, _at(now, day, 15, 12))
        _soc(hass, 40)
        hass.states.async_set(CABLE, "on")
        await settle(hass, freezer)
        assert car.plan is not None and car.plan.segments[0]["start"] >= _at(now, day, 15, 12)
    assert car.deadline == _at(now, 3, 6, 0)


async def test_only_around_the_departure_and_only_a_charger_that_is_on(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    _household, car = await _setup(hass, now, freezer)
    await _night(hass, freezer, car, switches)
    # 08.30, long after the departure: the car's plan as before (the next night's quarter, the charger waits).
    await move(hass, freezer, _at(now, 1, 8, 30))
    switches.calls.clear()
    _draws(hass, 2.5)
    _soc(hass, 99)
    await settle(hass, freezer)
    assert car.decision.reason == "waiting" and _stops(switches) == [("turn_off", CHARGER_SWITCH)]
    # A charger that is off is not started for it, whatever its power still reads.
    switches.calls.clear()
    await move(hass, freezer, _at(now, 1, 8, 35))
    assert car.decision.control == "pause" and ("turn_on", CHARGER_SWITCH) not in switches.calls


async def test_a_drop_within_the_margin_after_the_target_starts_no_new_plan_before_the_next_stay(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    household, car = await _setup(hass, now, freezer, low_soc_charging=True, low_soc_level=20, low_soc_margin=2)
    assert car.restart_margin == 2
    await _night(hass, freezer, car, switches)
    # Before the departure: 2 % under the target is no new plan.
    await move(hass, freezer, _at(now, 1, 5, 0))
    _soc(hass, 98)
    await settle(hass, freezer)
    assert car.plan is None and car.plan_error == "limit_not_above_soc"
    assert car.decision.reason == "keep_on" and _stops(switches) == []
    # More than the margin is a plan again, for this stay.
    _soc(hass, 97)
    await settle(hass, freezer)
    assert car.plan is not None and all(seg["end"] <= _at(now, 1, 6, 0) for seg in car.plan.segments)
    _soc(hass, 100)
    await settle(hass, freezer)
    # After the departure, the car at its target is at it for the next stay too: 99 % is no new plan.
    await move(hass, freezer, _at(now, 1, 6, 18))
    _soc(hass, 99)
    await settle(hass, freezer)
    assert car.plan is None and car.reached_for == _at(now, 2, 6, 0)
    # Unplugged and back: a new stay, planned as always.
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    hass.states.async_set(CABLE, "on")
    await settle(hass, freezer)
    assert car.reached_for is None and car.plan is not None
    # Without "Lad ved lavt batteri" there is no margin: as before.
    await household.async_set_vehicle(TESLA, {"low_soc_charging": False})
    assert car.restart_margin == 0


@pytest.mark.parametrize("meter", ["charger", "car"])
@pytest.mark.parametrize("steer", [False, True])
async def test_a_battery_update_from_100_to_99_after_the_ready_by_time_while_the_car_draws_sends_no_stop(
    hass: HomeAssistant,
    now: datetime,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    meter: str,
    steer: bool,
) -> None:
    """A user (#55), 21/12 (2.5.2b33): "when it happens, the car has just sent an updated battery status from 100 % to
    99 %". Rule 30 (2.5.2b29) covers it: the car at 100 % since the night, the ready-by time passed, the car draws for
    its warmth, and the one update 100 -> 99 comes. No stop, no plan in a quarter that has passed, and the charger
    stays on; whether the draw is seen on the charger's meter or only on the car's own, and with the week plan steering
    or not."""
    household, car = await _setup(hass, now, freezer)
    if meter == "car":
        # The charger's meter stands still (the user: "måleren står stille"): only the car's own reading shows the draw.
        car.config["power_entity"] = CAR_POWER
        hass.states.async_set(CAR_POWER, "0", {"unit_of_measurement": "kW"})
    if steer:
        await household.async_update_settings({"insight": True, "insight_use": True})
        await household.insight._async_hold(dt_util.now())
        await settle(hass, freezer)
        assert household.insight.steers(car), "the week plan steers"
    await _night(hass, freezer, car, switches)
    await move(hass, freezer, _at(now, 1, 6, 0) + timedelta(seconds=5))
    assert car.plan is None
    await move(hass, freezer, _at(now, 1, 6, 17))
    switches.calls.clear()
    if meter == "car":
        hass.states.async_set(CAR_POWER, "2.5", {"unit_of_measurement": "kW"})
    else:
        _draws(hass, 2.5)
    await settle(hass, freezer)
    # The one battery update, 100 -> 99, while it draws.
    _soc(hass, 99)
    await settle(hass, freezer)
    for minute in (19, 22, 26):
        await move(hass, freezer, _at(now, 1, 6, minute))
        assert _stops(switches) == [], minute
        assert hass.states.get(CHARGER_SWITCH).state == "on"
        assert car.decision.control == "charge" and car.decision.reason == "preheat", car.decision.reason
        assert car.plan is None or all(seg["end"] > _at(now, 1, 6, 17) for seg in car.plan.segments)
