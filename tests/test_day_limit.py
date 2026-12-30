"""The household's own target for a day above the car's limit raises the limit (PLANREGLER regel 11; 2.5.2b37).

A tester, EVP-S34N: Sunday at 90 % in the week plan, the car's own limit at 80 %. The plan bought hours for 90 %, the car
stopped at 80 %, and the page warned. The limit is raised for that departure, as for a trip, and put back after it.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.checks import find
from custom_components.ev_household_planner.const import WEEKDAYS

from .conftest import (
    NIGHT,
    TESLA,
    SwitchCalls,
    charger_sub,
    entry_with,
    move,
    set_prices,
    set_tesla,
    settle,
    tesla_data,
    vehicle_sub,
)

LIMIT = "input_number.tesla_charge_limit"


async def _tesla(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, sent: list[float]
) -> MockConfigEntry:
    async def record(call: ServiceCall) -> None:
        sent.append(call.data["value"])
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]), {"min": 50, "max": 100, "step": 10})

    hass.services.async_register("input_number", "set_value", record)
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=60)
    hass.states.async_set(LIMIT, "80", {"min": 50, "max": 100, "step": 10})
    entry = entry_with(charger_sub(), vehicle_sub(TESLA, "Tesla", tesla_data(target_entity=LIMIT)))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    return entry


def _days(deadline: datetime, high: float, *, also_next: bool = False) -> dict[str, float]:
    days = dict.fromkeys(WEEKDAYS, 80.0)
    day = dt_util.as_local(deadline)
    days[WEEKDAYS[day.weekday()]] = high
    if also_next:
        days[WEEKDAYS[(day + timedelta(days=1)).weekday()]] = high
    return days


async def test_a_day_target_above_the_cars_limit_raises_it_and_puts_it_back_after_the_departure(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    sent: list[float] = []
    entry = await _tesla(hass, now, freezer, sent)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    assert tesla.deadline is not None
    deadline = tesla.deadline
    await household.async_set_vehicle(TESLA, {"day_targets": _days(deadline, 90.0)})
    await settle(hass, freezer)
    assert tesla.target == 90
    assert sent == [90] and tesla.settings.get("trip_limit_from") == 80
    raised = [e for e in household.events.since(now) if e["kind"] == "car_limit"]
    assert raised[-1]["by"] == "day" and raised[-1]["before"] == 80
    # After the departure, the next day's target is 80 %: the limit goes back, once.
    await move(hass, freezer, deadline + timedelta(minutes=2))
    await move(hass, freezer, deadline + timedelta(minutes=3))
    assert sent == [90, 80]
    assert tesla.settings.get("trip_limit_from") is None


async def test_two_days_in_a_row_keep_it_raised(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    sent: list[float] = []
    entry = await _tesla(hass, now, freezer, sent)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    deadline = tesla.deadline
    assert deadline is not None
    await household.async_set_vehicle(TESLA, {"day_targets": _days(deadline, 90.0, also_next=True)})
    await settle(hass, freezer)
    await move(hass, freezer, deadline + timedelta(minutes=3))
    assert sent == [90], "not down and up again between the two days"


async def test_lowered_in_the_cars_app_while_raised_the_newest_counts(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    sent: list[float] = []
    entry = await _tesla(hass, now, freezer, sent)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    deadline = tesla.deadline
    assert deadline is not None
    await household.async_set_vehicle(TESLA, {"target_step": "10", "day_targets": _days(deadline, 90.0)})
    await settle(hass, freezer)
    assert sent == [90]
    # Set to 70 % in the car's app: that departure's target (rule 22), and nothing is set over it.
    hass.states.async_set(LIMIT, "70", {"min": 50, "max": 100, "step": 10})
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=5))
    assert tesla.target == 70
    assert sent == [90]
    assert hass.states.get(LIMIT).state == "70"


async def test_under_the_cars_limit_nothing_is_sent(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    sent: list[float] = []
    entry = await _tesla(hass, now, freezer, sent)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    assert tesla.deadline is not None
    await household.async_set_vehicle(TESLA, {"day_targets": _days(tesla.deadline, 70.0)})
    await settle(hass, freezer)
    assert sent == [] and tesla.target == 70


async def test_a_level_insight_works_out_itself_keeps_the_cars_limit_as_its_ceiling(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """Rule 11: when Insight steers an Auto day, its level is not the household's own target: nothing is raised.
    A Fast day is the household's own, and is raised."""
    sent: list[float] = []
    entry = await _tesla(hass, now, freezer, sent)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    deadline = tesla.deadline
    assert deadline is not None
    household.insight.steers = lambda _vehicle: True  # type: ignore[method-assign]
    await household.async_set_vehicle(TESLA, {"day_targets": _days(deadline, 90.0)})
    await household._async_trip_limit(tesla, dt_util.now())
    assert sent == []
    day = WEEKDAYS[dt_util.as_local(deadline).weekday()]
    await household.async_set_vehicle(TESLA, {"day_fixed": [day]})
    await household._async_trip_limit(tesla, dt_util.now())
    assert sent == [90]


async def test_a_restart_while_raised_writes_nothing(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """The independent review of 2.5.2b37: just after a restart the ready-by time is not read yet; the raise is kept,
    not put back and raised again (two writes to the car's cloud each restart)."""
    sent: list[float] = []
    entry = await _tesla(hass, now, freezer, sent)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    deadline = tesla.deadline
    assert deadline is not None
    await household.async_set_vehicle(TESLA, {"day_targets": _days(deadline, 90.0)})
    await settle(hass, freezer)
    assert sent == [90]
    await household._store.async_save(household._data_to_store())
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=5))
    assert sent == [90]
    await move(hass, freezer, deadline + timedelta(minutes=3))
    assert sent == [90, 80], "put back after the departure, as before"


async def test_lowered_in_the_cars_app_without_own_steps_is_not_raised_again(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """The newest counts without EV Planner's own steps as well: not raised again for that departure, and after it
    the app's value stays; the next day's target above it raises it again."""
    sent: list[float] = []
    entry = await _tesla(hass, now, freezer, sent)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    deadline = tesla.deadline
    assert deadline is not None
    days = dict.fromkeys(WEEKDAYS, 80.0)
    first = dt_util.as_local(deadline)
    days[WEEKDAYS[first.weekday()]] = 90.0
    days[WEEKDAYS[(first + timedelta(days=1)).weekday()]] = 100.0
    await household.async_set_vehicle(TESLA, {"day_targets": days})
    await settle(hass, freezer)
    assert sent == [90]
    hass.states.async_set(LIMIT, "70", {"min": 50, "max": 100, "step": 10})
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=15))
    assert sent == [90] and hass.states.get(LIMIT).state == "70"
    # The departure passes: the app's 70 stays (nothing set back over it), and the next day's 100 raises it.
    await move(hass, freezer, deadline + timedelta(minutes=3))
    assert sent == [90, 100]
    assert tesla.settings.get("trip_limit_from") == 70


async def test_no_ready_by_time_any_more_puts_it_back_once_the_departure_has_passed(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    sent: list[float] = []
    entry = await _tesla(hass, now, freezer, sent)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    deadline = tesla.deadline
    assert deadline is not None
    await household.async_set_vehicle(TESLA, {"day_targets": _days(deadline, 90.0)})
    await settle(hass, freezer)
    assert sent == [90]
    # Every ready-by time removed: kept while the departure it was raised for is ahead, put back once it has passed.
    await household.async_set_vehicle(TESLA, {"schedule": dict.fromkeys(WEEKDAYS, "none"), "ready_by": None})
    await settle(hass, freezer)
    assert tesla.deadline is None
    assert sent == [90]
    await move(hass, freezer, deadline + timedelta(minutes=3))
    await move(hass, freezer, deadline + timedelta(minutes=4))
    assert sent == [90, 80]
    assert tesla.settings.get("trip_limit_from") is None


async def test_after_a_trip_lowered_in_the_app_the_next_days_target_raises_from_the_apps_value(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    sent: list[float] = []
    entry = await _tesla(hass, now, freezer, sent)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    await household.async_set_trip(TESLA, "morning", target=100)
    await settle(hass, freezer)
    assert sent == [100]
    hass.states.async_set(LIMIT, "90", {"min": 50, "max": 100, "step": 10})
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=12))
    assert sent == [100], "the app's 90 counts for the trip"
    # The trip is cleared, and the next departure's own target is 100: raised again, from the app's 90.
    deadline = tesla.deadline
    assert deadline is not None
    await household.async_set_trip(TESLA, None)
    await household.async_set_vehicle(TESLA, {"day_targets": _days(deadline, 100.0)})
    await settle(hass, freezer)
    assert sent == [100, 100]
    assert tesla.settings.get("trip_limit_from") == 90


async def test_on_the_second_raised_day_a_change_in_the_app_counts_as_well(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    sent: list[float] = []
    entry = await _tesla(hass, now, freezer, sent)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    deadline = tesla.deadline
    assert deadline is not None
    await household.async_set_vehicle(TESLA, {"day_targets": _days(deadline, 90.0, also_next=True)})
    await settle(hass, freezer)
    await move(hass, freezer, deadline + timedelta(minutes=3))
    await move(hass, freezer, deadline + timedelta(hours=2))
    assert sent == [90]
    hass.states.async_set(LIMIT, "70", {"min": 50, "max": 100, "step": 10})
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=15))
    assert sent == [90] and hass.states.get(LIMIT).state == "70"


async def _stay(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Unplugged and plugged in again: a stay that began now (connected_since)."""
    hass.states.async_set("binary_sensor.tesla_cable", "off")
    await settle(hass, freezer)
    hass.states.async_set("binary_sensor.tesla_cable", "on")
    await settle(hass, freezer)


async def test_the_next_days_target_is_raised_in_its_own_stay(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """2.5.2b39 (the twin of a tester's household): Tuesday's departure at 80 %, Wednesday's at 90 %. At Tuesday's
    departure Wednesday's became the next, and the limit went to 90 at once, the car still plugged in from Monday: it
    drove all Tuesday with 90 in its own limit. It is raised when it is plugged in again for Wednesday, and no warning
    says the car stops at 80 meanwhile."""
    sent: list[float] = []
    entry = await _tesla(hass, now, freezer, sent)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    deadline = tesla.deadline
    assert deadline is not None
    days = dict.fromkeys(WEEKDAYS, 80.0)
    days[WEEKDAYS[(dt_util.as_local(deadline) + timedelta(days=1)).weekday()]] = 90.0
    await household.async_set_vehicle(TESLA, {"day_targets": days})
    await _stay(hass, freezer)  # plugged in Monday evening
    set_tesla(hass, soc=80)  # Tuesday's 80 % reached in the night
    await settle(hass, freezer)
    await move(hass, freezer, deadline + timedelta(minutes=3))
    await move(hass, freezer, deadline + timedelta(minutes=60))
    assert tesla.target == 90
    assert sent == [], "still plugged in from Monday: the limit stays the car's own on Tuesday"
    assert tesla.limit_pending
    assert not [f for f in find(household, dt_util.now()) if f["key"] == "limit_low"]
    # Off to work and home again in the evening: the stay for Wednesday, raised now.
    hass.states.async_set("binary_sensor.tesla_cable", "off")
    await move(hass, freezer, deadline + timedelta(hours=10))
    hass.states.async_set("binary_sensor.tesla_cable", "on")
    await settle(hass, freezer)
    assert sent == [90]
    assert not tesla.limit_pending


async def test_a_late_charge_for_the_last_departure_does_not_raise_for_the_next(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """The independent review of 2.5.2b39: Tuesday's 80 % not reached, the car charges on after 06.00 ("late"): that
    charge is for Tuesday, and Wednesday's 90 % is not raised by it."""
    sent: list[float] = []
    entry = await _tesla(hass, now, freezer, sent)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    deadline = tesla.deadline
    assert deadline is not None
    days = dict.fromkeys(WEEKDAYS, 80.0)
    days[WEEKDAYS[(dt_util.as_local(deadline) + timedelta(days=1)).weekday()]] = 90.0
    await household.async_set_vehicle(TESLA, {"day_targets": days})
    await _stay(hass, freezer)
    await move(hass, freezer, deadline + timedelta(minutes=3))
    await move(hass, freezer, deadline + timedelta(minutes=30))
    assert sent == [], f"raised by a late charge: {tesla.decision}"


async def test_a_restart_after_the_departure_does_not_raise_it(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """The second review of 2.5.2b39: plugged in since Monday, Tuesday's departure passed, then a restart (a new beta):
    since when the car is plugged in and the last departure are kept, and the limit is not raised for Wednesday."""
    sent: list[float] = []
    entry = await _tesla(hass, now, freezer, sent)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    deadline = tesla.deadline
    assert deadline is not None
    days = dict.fromkeys(WEEKDAYS, 80.0)
    days[WEEKDAYS[(dt_util.as_local(deadline) + timedelta(days=1)).weekday()]] = 90.0
    await household.async_set_vehicle(TESLA, {"day_targets": days})
    await _stay(hass, freezer)
    set_tesla(hass, soc=80)
    await settle(hass, freezer)
    await move(hass, freezer, deadline + timedelta(minutes=30))
    assert sent == []
    await household._store.async_save(household._data_to_store())
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=10))
    assert sent == [], "a restart while it stayed plugged in raised it"
