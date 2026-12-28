"""What the car says for itself: a limit changed in its app, and a plug at a charger EV Planner does not know."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util

from .conftest import (
    CABLE,
    CHARGER_CAR,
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

# An input_number: the number domain's own set_value belongs to EV Planner's number entities.
LIMIT = "input_number.tesla_limit"


async def test_with_own_steps_a_limit_changed_in_the_car_becomes_the_target(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    sent: list[float] = []

    async def record(call: ServiceCall) -> None:
        sent.append(call.data["value"])
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]), {"min": 50, "max": 100, "step": 10})

    hass.services.async_register("input_number", "set_value", record)
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(LIMIT, "80", {"min": 50, "max": 100, "step": 10})
    entry = entry_with(charger_sub(), vehicle_sub(TESLA, "Tesla", tesla_data(target_entity=LIMIT)))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    await household.async_set_vehicle(TESLA, {"target_step": "10", "target_soc": 90})
    await settle(hass, freezer)
    assert sent == [90] and tesla.target == 90
    # The car's own report of what EV Planner set is not a change.
    hass.states.async_set(LIMIT, "90", {"min": 50, "max": 100, "step": 10})
    await settle(hass, freezer)
    assert tesla.target == 90
    # Set to 80 % in the car's app on the way home: EV Planner follows.
    hass.states.async_set(LIMIT, "80", {"min": 50, "max": 100, "step": 10})
    await settle(hass, freezer)
    assert tesla.settings["target_soc"] == 80 and tesla.target == 80
    assert sent == [90], "nothing is sent back to the car"
    # Offline for a while, then a new limit: still followed.
    hass.states.async_set(LIMIT, "unavailable")
    await settle(hass, freezer)
    hass.states.async_set(LIMIT, "70", {"min": 50, "max": 100, "step": 10})
    await settle(hass, freezer)
    assert tesla.target == 70


async def test_a_late_report_of_the_old_limit_is_not_a_change(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    async def keep(call: ServiceCall) -> None:
        """The car's cloud takes its time: the entity still says the old limit."""

    hass.services.async_register("input_number", "set_value", keep)
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(LIMIT, "80")
    entry = entry_with(charger_sub(), vehicle_sub(TESLA, "Tesla", tesla_data(target_entity=LIMIT)))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    await household.async_set_vehicle(TESLA, {"target_step": "5", "target_soc": 90})
    hass.states.async_set(LIMIT, "80.0")
    await settle(hass, freezer)
    assert tesla.target == 90


async def test_a_car_plugged_in_at_another_charger_is_left_alone(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """The car's cable says plugged in, its own charger says no car: it is at a charger EV Planner does not know."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, cable=False)
    hass.states.async_set(CHARGER_CAR, "off")
    entry = entry_with(
        charger_sub(carport_data(connected_entity=CHARGER_CAR)),
        vehicle_sub(TESLA, "Tesla", tesla_data(target_entity=LIMIT)),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    hass.states.async_set(CABLE, "on")
    await settle(hass, freezer)
    # Not at once: the charger may report a moment after the car.
    assert tesla.connected is True and tesla.elsewhere is False
    for _minute in range(6):
        await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert tesla.elsewhere is True and tesla.at_home is False
    assert tesla.plan is None and tesla.decision.reason == "away"
    assert "elsewhere" in [event["kind"] for event in household.events.items]
    # A car plugged in at its charger now is another car: the cable has not been out.
    hass.states.async_set(CHARGER_CAR, "on")
    await settle(hass, freezer)
    assert tesla.elsewhere is True
    # Unplugged there, and plugged in at its own charger at home: it is planned again.
    hass.states.async_set(CHARGER_CAR, "off")
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    assert tesla.elsewhere is False
    hass.states.async_set(CABLE, "on")
    hass.states.async_set(CHARGER_CAR, "on")
    await settle(hass, freezer)
    assert tesla.elsewhere is False and tesla.plan is not None


async def test_a_limit_changed_in_the_car_is_the_next_departures_and_goes_back_after_it(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """PLANREGLER.md, rule 22 (Frank, support #9; the owner 12/12): the next departure has a target of its own (80 %),
    and the car is set to 100 % in its app. That departure's target is 100 % (a change for that date only), and after
    it the car's limit is set back to what the plan says (80 %)."""
    sent: list[float] = []

    async def record(call: ServiceCall) -> None:
        sent.append(call.data["value"])
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]), {"min": 50, "max": 100, "step": 10})

    hass.services.async_register("input_number", "set_value", record)
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(LIMIT, "80", {"min": 50, "max": 100, "step": 10})
    entry = entry_with(charger_sub(), vehicle_sub(TESLA, "Tesla", tesla_data(target_entity=LIMIT)))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    days = dict.fromkeys(("mon", "tue", "wed", "thu", "fri", "sat", "sun"), 80.0)
    await household.async_set_vehicle(TESLA, {"target_step": "10", "target_soc": 70, "day_targets": days})
    await settle(hass, freezer)
    assert tesla.target == 80
    deadline = tesla.deadline
    assert deadline is not None

    # Set to 100 % in the car's app: the next departure's target, for that date only; the car's target is kept.
    hass.states.async_set(LIMIT, "100", {"min": 50, "max": 100, "step": 10})
    await settle(hass, freezer)
    day = dt_util.as_local(deadline).date().isoformat()
    assert tesla.settings["day_once"][day]["target"] == 100
    assert tesla.target == 100
    assert tesla.settings["target_soc"] == 70
    assert tesla.limit_back is not None

    # After that departure: the car's limit is set back to what the plan says now.
    before = len(sent)
    await move(hass, freezer, deadline + timedelta(minutes=2))
    await move(hass, freezer, deadline + timedelta(minutes=3))
    assert tesla.limit_back is None
    assert sent[before:] == [80]
    assert tesla.target == 80


async def test_the_newest_limit_changed_in_the_car_counts(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """Rule 22: changed in the car again before the departure has passed, the newer one counts; nothing is set back
    over it."""
    sent: list[float] = []

    async def record(call: ServiceCall) -> None:
        sent.append(call.data["value"])
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]), {"min": 50, "max": 100, "step": 10})

    hass.services.async_register("input_number", "set_value", record)
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(LIMIT, "80", {"min": 50, "max": 100, "step": 10})
    entry = entry_with(charger_sub(), vehicle_sub(TESLA, "Tesla", tesla_data(target_entity=LIMIT)))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    days = dict.fromkeys(("mon", "tue", "wed", "thu", "fri", "sat", "sun"), 80.0)
    await household.async_set_vehicle(TESLA, {"target_step": "10", "target_soc": 70, "day_targets": days})
    await settle(hass, freezer)
    deadline = tesla.deadline
    assert deadline is not None
    hass.states.async_set(LIMIT, "100", {"min": 50, "max": 100, "step": 10})
    await settle(hass, freezer)
    hass.states.async_set(LIMIT, "90", {"min": 50, "max": 100, "step": 10})
    await settle(hass, freezer)
    day = dt_util.as_local(deadline).date().isoformat()
    assert tesla.settings["day_once"][day]["target"] == 90
    before = len(sent)
    await move(hass, freezer, deadline + timedelta(minutes=2))
    await move(hass, freezer, deadline + timedelta(minutes=3))
    # The 90 % was the last set for that departure: set back to the plan's after it.
    assert sent[before:] == [80]


async def test_with_own_steps_a_limit_the_car_had_already_is_followed(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """Frank: set to 80 % in the app before EV Planner started; EV Planner still said 90 %."""

    async def keep(call: ServiceCall) -> None:
        """The car does not take it."""

    hass.services.async_register("input_number", "set_value", keep)
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(LIMIT, "80")
    entry = entry_with(charger_sub(), vehicle_sub(TESLA, "Tesla", tesla_data(target_entity=LIMIT)))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    await household.async_set_vehicle(TESLA, {"target_step": "10", "target_soc": 90})
    assert tesla.target == 90
    # The car never took 90 %: once the moment for its report has passed, the car's 80 % is the target.
    await move(hass, freezer, dt_util.now() + timedelta(minutes=16))
    hass.states.async_set(LIMIT, "80", {"min": 50, "max": 100, "step": 10})
    await settle(hass, freezer)
    assert tesla.settings["target_soc"] == 80 and tesla.target == 80


async def test_a_trips_target_above_the_cars_limit_raises_it_until_the_trip_is_over(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """Frank (2.5.0b65): Morgen at 100 % and the car's own limit at 80 %: the car stopped at 80 %. The limit is
    raised for the trip, and put back once the trip is cleared."""
    sent: list[float] = []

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
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    # The car charges (the limit is raised when the charge for the trip starts, 2.5.2b39).
    hass.states.async_set("binary_sensor.tesla_charging", "on")
    await settle(hass, freezer)
    await household.async_set_trip(TESLA, "morning", target=100)
    await settle(hass, freezer)
    assert sent == [100] and tesla.target == 100
    assert tesla.settings.get("trip_limit_from") == 80
    # A lower target for the trip, at or under the limit it had: the limit goes back.
    await household.async_trip_target(TESLA, 70)
    await settle(hass, freezer)
    assert sent == [100, 80]
    assert tesla.settings.get("trip_limit_from") is None
    # Raised again, then the trip is cleared: back to 80 %.
    await household.async_trip_target(TESLA, 90)
    await settle(hass, freezer)
    await household.async_set_trip(TESLA, None)
    await settle(hass, freezer)
    assert sent == [100, 80, 90, 80]


async def test_a_calendar_trips_target_above_the_cars_limit_raises_it_when_insight_steers(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """PLANREGLER.md, rule 11 (2.5.0b105): the week plan plans a calendar's 100 % over the car's 80 %; the limit is
    raised for it as for a trip, and put back when it is over. Without Insight steering, as before (rule 0)."""
    sent: list[float] = []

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
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    event = dt_util.now() + timedelta(hours=10)
    tesla.calendar_event, tesla.calendar_target, tesla.deadline = event, 100.0, event
    await household._async_trip_limit(tesla, dt_util.now())
    assert sent == []
    with patch.object(household.insight, "steers", return_value=True):
        await household._async_trip_limit(tesla, dt_util.now())
        assert sent == [], "raised when the charge for it starts (2.5.2b39)"
        tesla.connected, tesla.charging = True, True
        await household._async_trip_limit(tesla, dt_util.now())
        await hass.async_block_till_done()
        assert sent == [100] and tesla.settings.get("trip_limit_from") == 80
        tesla.calendar_event = tesla.calendar_target = None
        await household._async_trip_limit(tesla, dt_util.now())
    assert sent == [100, 80] and tesla.settings.get("trip_limit_from") is None


async def test_a_low_price_step_above_the_cars_limit_raises_it_while_it_charges(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """PLANREGLER.md, rules 11 and 18 (2.5.0b110, the owner 28/11): a step over the car's own limit raises the limit
    while it charges, as for a trip, and puts it back afterwards; never over a Fast target at its ready-by time.
    The household's limit stays the car's target meanwhile. With Insight steering, the week plan's step level."""
    sent: list[float] = []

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
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]

    async def step(changes: dict[str, object]) -> None:
        await household.async_set_vehicle(TESLA, changes)
        await settle(hass, freezer)
        await move(hass, freezer, dt_util.now() + timedelta(minutes=1))

    # No step: nothing raised.
    await step({"low_price_charging": False, "low_price_steps": [[2.0, 100]]})
    assert sent == []
    # 1.80 kr. now is under the step at 2.00, but Tuesday's Fast 90 % at 07.00 is the ceiling.
    await step({"low_price_charging": True, "low_price_level": 0.2, "day_targets": {"tue": 90.0}, "day_fixed": ["tue"]})
    assert tesla.decision.reason == "low_price" and tesla.low_step is not None and tesla.low_step[1] == 90
    assert sent == [90] and tesla.settings.get("trip_limit_from") == 80
    # Without the Fast day: on to the step's 100 %; the household's 80 % is still the car's target.
    await step({"day_targets": {}, "day_fixed": []})
    assert sent == [90, 100] and tesla.step_raised and tesla.car_limit == 80 and tesla.target == 80
    assert tesla.decision.reason == "low_price" and tesla.low_step is not None and tesla.low_step[1] == 100
    # The price over every step: the limit goes back.
    await step({"low_price_steps": [[1.0, 100]]})
    assert sent == [90, 100, 80] and tesla.settings.get("trip_limit_from") is None and not tesla.step_raised
    assert tesla.target == 80
    # With Insight steering: the highest level the week plan's low-price hours reach in this stay.
    await step({"low_price_charging": False})
    with patch.object(household.insight, "steers", return_value=True):
        household.insight.week = {"cars": {TESLA: {"low_level": 100.0}}}
        await household._async_trip_limit(tesla, dt_util.now())
        assert sent == [90, 100, 80, 100] and tesla.car_limit == 80
        household.insight.week = {"cars": {TESLA: {"low_level": None}}}
        await household._async_trip_limit(tesla, dt_util.now())
    assert sent == [90, 100, 80, 100, 80] and tesla.settings.get("trip_limit_from") is None
