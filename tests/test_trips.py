"""Tests for presets (a one-off ready-by time), what a calendar event says, and the car's climate."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.household import climate_temperature, read_trip
from custom_components.ev_household_planner.insight import SET_INSIGHT, SET_INSIGHT_USE
from custom_components.ev_household_planner.prices import PriceSlot
from custom_components.ev_household_planner.rules import cheap_ceiling, trip_deadline

from .conftest import TESLA, move, settle

CPH = ZoneInfo("Europe/Copenhagen")
MORNING = time(6)
AFTERNOON = time(15)


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 10, day, hour, minute, tzinfo=CPH)


# ----------------------------------------------------------------------
# Presets


def test_presets_are_the_next_morning_afternoon_monday_or_the_day_home() -> None:
    evening = _at(19, 20)  # a Monday evening
    assert trip_deadline("morning", evening, morning=MORNING, afternoon=AFTERNOON) == _at(20, 6)
    assert trip_deadline("afternoon", evening, morning=MORNING, afternoon=AFTERNOON) == _at(20, 15)
    assert trip_deadline("tomorrow_afternoon", evening, morning=MORNING, afternoon=AFTERNOON) == _at(20, 15)
    assert trip_deadline("weekend", evening, morning=MORNING, afternoon=AFTERNOON) == _at(26, 6)
    holiday = trip_deadline("holiday", evening, morning=MORNING, afternoon=AFTERNOON, day=date(2026, 10, 30))
    assert holiday == _at(30, 6)
    # In the night, "tomorrow morning" is this morning; in the morning, "this afternoon" is today's.
    night = _at(20, 2)
    assert trip_deadline("morning", night, morning=MORNING, afternoon=AFTERNOON) == _at(20, 6)
    assert trip_deadline("afternoon", _at(20, 9), morning=MORNING, afternoon=AFTERNOON) == _at(20, 15)
    assert trip_deadline("tomorrow_afternoon", night, morning=MORNING, afternoon=AFTERNOON) == _at(21, 15)
    # A holiday needs its day, and one that has passed is no trip.
    assert trip_deadline("holiday", evening, morning=MORNING, afternoon=AFTERNOON) is None
    assert trip_deadline("holiday", evening, morning=MORNING, afternoon=AFTERNOON, day=date(2026, 10, 1)) is None


def _slots(prices: list[float], forecast_from: int | None = None) -> list[PriceSlot]:
    start = _at(19, 20)
    return [
        PriceSlot(
            start + timedelta(hours=i),
            start + timedelta(hours=i + 1),
            price,
            forecast=forecast_from is not None and i >= forecast_from,
        )
        for i, price in enumerate(prices)
    ]


def test_the_weekend_and_a_holiday_charge_only_at_the_cheapest_prices() -> None:
    slots = _slots([1.0, 0.5, 0.6, 2.0, 0.4, 0.3], forecast_from=4)
    # The weekend: the lowest published price (0.5) and 10 % above it; the forecast's are not known.
    assert cheap_ceiling("weekend", slots, None) == pytest.approx(0.55)
    # A holiday: the cheapest tenth of the hours (here one of six).
    assert cheap_ceiling("holiday", slots, None) == pytest.approx(0.3)
    assert cheap_ceiling("morning", slots, None) is None


# ----------------------------------------------------------------------
# Calendar events


def test_a_calendar_event_gives_departure_target_and_climate() -> None:
    start = _at(20, 9)
    assert read_trip("Bil 80 %", start) == (start, 80.0, None)
    assert read_trip("Aarhus fuld opladet", start) == (start, 100.0, None)
    assert read_trip("Møde i Odense, afgang 7:30, 90%, klima 22°", start) == (_at(20, 7, 30), 90.0, 22.0)
    assert read_trip("Kører kl. 6.45, forvarm", start) == (_at(20, 6, 45), None, True)
    assert read_trip("Leave 07:15 preheat 21.5C full", start) == (_at(20, 7, 15), 100.0, 21.5)
    # The short form: a time, a level and the climate with its temperature.
    assert read_trip("Elroq 7:15 80% klima 21,5", start) == (_at(20, 7, 15), 80.0, 21.5)
    assert read_trip("Elroq 6.30 klima 20", start) == (_at(20, 6, 30), None, 20.0)
    # A temperature without the word for the climate is not a climate.
    assert read_trip("Strand 25 grader", start) == (start, None, None)


def test_the_climate_temperature_fits_the_car() -> None:
    skoda = {"min_temp": 16, "max_temp": 29.5, "target_temp_step": 0.5}
    assert climate_temperature(21.3, skoda) == 21.5
    assert climate_temperature(12, skoda) == 16
    assert climate_temperature(31, skoda) == 29.5
    assert climate_temperature(20.2, {"target_temp_step": 1}) == 20


# ----------------------------------------------------------------------
# In Home Assistant


async def test_a_preset_is_the_ready_by_time_once_then_the_week_plan(
    hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    household = init_integration.runtime_data
    tesla = household.vehicles[TESLA]
    week = tesla.deadline
    at = await household.async_set_trip(TESLA, "afternoon")
    await settle(hass, freezer)
    assert at is not None and at.hour == 15
    assert tesla.deadline == at
    assert tesla.trip is not None and tesla.trip["kind"] == "afternoon"
    kinds = [event["kind"] for event in household.events.items]
    assert "trip" in kinds
    # One departure moved from the week plan's editor: that day only, at its own time.
    day = (tesla.deadline or dt_util.now()).date()
    at = await household.async_set_trip(TESLA, "once", day=day + timedelta(days=1), at_time="09:30", target=90)
    await settle(hass, freezer)
    assert at is not None and (at.hour, at.minute) == (9, 30) and tesla.trip["kind"] == "once"
    assert tesla.target == 90
    with pytest.raises(ServiceValidationError):
        await household.async_set_trip(TESLA, "once", day=day - timedelta(days=3), at_time="09:30")
    # Back to the week plan by hand ...
    await household.async_set_trip(TESLA, None)
    await settle(hass, freezer)
    assert tesla.trip is None and tesla.deadline == week
    # ... or by itself once the trip has passed.
    at = await household.async_set_trip(TESLA, "morning")
    assert at is not None
    await move(hass, freezer, at + timedelta(minutes=2))
    await settle(hass, freezer)
    assert tesla.trip is None
    assert tesla.settings.get("trip") is None


async def test_the_battery_handle_sets_the_target_of_the_preset_that_is_set(
    hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """A tester: with Morning set at 80 %, the handle moved the car's own limit and sprang back to 80 %.
    It sets the preset's target, and the preset keeps its time; the car's own target is left alone."""
    household = init_integration.runtime_data
    tesla = household.vehicles[TESLA]
    own = tesla.settings.get("target_soc")
    with pytest.raises(ServiceValidationError):
        await household.async_trip_target(TESLA, 90)  # no trip set
    at = await household.async_set_trip(TESLA, "afternoon", target=80)
    await settle(hass, freezer)
    assert tesla.target == 80
    assert await household.async_trip_target(TESLA, 90) == at
    await settle(hass, freezer)
    assert tesla.trip is not None and tesla.trip["at"] == at and tesla.trip["kind"] == "afternoon"
    assert tesla.trip["target"] == 90 and tesla.target == 90
    assert tesla.settings.get("target_soc") == own


async def test_the_climate_is_started_by_hand_and_before_a_calendar_trip(
    hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    household = init_integration.runtime_data
    tesla = household.vehicles[TESLA]
    calls: list[tuple[str, dict[str, Any]]] = []

    async def record(call: ServiceCall) -> None:
        calls.append((call.service, dict(call.data)))
        if call.service == "set_hvac_mode":
            hass.states.async_set("climate.tesla", call.data["hvac_mode"], dict(state.attributes))

    for service in ("set_hvac_mode", "set_temperature", "turn_on"):
        hass.services.async_register("climate", service, record)
    hass.states.async_set(
        "climate.tesla",
        "off",
        {
            "hvac_modes": ["off", "heat_cool"],
            "temperature": 20,
            "min_temp": 16,
            "max_temp": 29.5,
            "target_temp_step": 0.5,
        },
    )
    state = hass.states.get("climate.tesla")
    assert state is not None
    tesla.config["climate_entity"] = "climate.tesla"

    await household.async_climate(TESLA, True)
    assert calls[0] == ("set_hvac_mode", {"entity_id": "climate.tesla", "hvac_mode": "heat_cool"})
    assert calls[1] == ("set_temperature", {"entity_id": "climate.tesla", "temperature": 21.0})
    assert household.climate_running(tesla) is True
    calls.clear()
    await household.async_climate(TESLA, False)
    assert calls == [("set_hvac_mode", {"entity_id": "climate.tesla", "hvac_mode": "off"})]

    # A calendar trip that asks for the climate: started once, the set minutes before leaving.
    calls.clear()
    departure = (tesla.deadline or dt_now(hass)) - timedelta(hours=2)
    tesla.calendar_event, tesla.calendar_climate = departure, 22.5
    tesla.deadline = departure
    await household._async_auto_climate(tesla, departure - timedelta(minutes=30))
    assert not calls
    await household._async_auto_climate(tesla, departure - timedelta(minutes=10))
    assert ("set_temperature", {"entity_id": "climate.tesla", "temperature": 22.5}) in calls
    calls.clear()
    await household._async_auto_climate(tesla, departure - timedelta(minutes=5))
    assert not calls


def dt_now(hass: HomeAssistant) -> datetime:
    from homeassistant.util import dt as dt_util

    return dt_util.now()


async def test_the_actions_set_a_trip_and_go_back_to_the_week_plan(
    hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    from homeassistant.helpers import device_registry as dr

    household = init_integration.runtime_data
    tesla = household.vehicles[TESLA]
    device = next(
        device
        for device in dr.async_entries_for_config_entry(dr.async_get(hass), init_integration.entry_id)
        if ("ev_household_planner", TESLA) in device.identifiers
    )
    await hass.services.async_call(
        "ev_household_planner", "set_trip", {"vehicle": device.id, "trip": "weekend"}, blocking=True
    )
    await settle(hass, freezer)
    assert tesla.trip is not None and tesla.trip["kind"] == "weekend"
    assert tesla.deadline is not None and tesla.deadline.weekday() == 0 and tesla.deadline.hour == 6
    await hass.services.async_call(
        "ev_household_planner", "set_trip", {"vehicle": device.id, "trip": "week"}, blocking=True
    )
    await settle(hass, freezer)
    assert tesla.trip is None


async def test_a_week_day_with_climate_starts_it_and_a_start_button_has_its_stop(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    from custom_components.ev_household_planner.household import climate_sibling

    household = init_integration.runtime_data
    tesla = household.vehicles[TESLA]
    pressed: list[str] = []

    async def press(call: ServiceCall) -> None:
        pressed.append(str(call.data["entity_id"]))

    hass.services.async_register("button", "press", press)
    for entity in ("button.car_preclimate_start", "button.car_preclimate_stop"):
        hass.states.async_set(entity, "unknown")
    hass.states.async_set("binary_sensor.car_preclimate_status", "on")
    assert climate_sibling(hass, "button.car_preclimate_start", "stop") == "button.car_preclimate_stop"
    tesla.config["climate_entity"] = "button.car_preclimate_start"
    assert household.climate_running(tesla) is True

    departure = tesla.deadline
    assert departure is not None
    weekday = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")[departure.weekday()]
    tesla.settings["day_climate"] = {weekday: 20.5}
    await household._async_auto_climate(tesla, departure - timedelta(minutes=10))
    assert pressed == ["button.car_preclimate_start"]
    await household.async_climate(TESLA, False)
    assert pressed[-1] == "button.car_preclimate_stop"


# ----------------------------------------------------------------------
# The household's departures (2.5)


def test_departures_are_the_defaults_with_the_holiday_always_there() -> None:
    from custom_components.ev_household_planner.departures import departures, from_cars, with_afternoon

    ids = [item["id"] for item in departures(None)]
    assert ids == ["morning", "midday", "afternoon", "evening", "tomorrow_afternoon", "weekend", "holiday"]
    times = {item["id"]: item["time"] for item in departures(None)}
    assert (times["morning"], times["midday"], times["afternoon"], times["evening"]) == (
        "06:00",
        "12:00",
        "15:00",
        "18:00",
    )
    # A household's own list from before gets the afternoon after midday, and only one.
    old = [{"id": "morning", "time": "07:00"}, {"id": "midday", "time": "12:00"}, {"id": "evening", "time": "17:00"}]
    assert [item["id"] for item in with_afternoon(old)] == ["morning", "midday", "afternoon", "evening"]
    assert with_afternoon(with_afternoon(old)) == with_afternoon(old)
    assert with_afternoon(None) is None
    # Your own list, and the holiday comes back if it was left out.
    own = departures([{"id": "x", "name": "Fodbold", "day": "sat", "time": "9:30"}])
    assert [item["id"] for item in own] == ["x", "holiday"]
    assert own[0]["time"] == "09:30" and own[0]["name"] == "Fodbold"
    # A car's own times from before become the household's.
    moved = from_cars([{"morning_time": "06:00"}, {"morning_time": "05:30", "evening_time": "18:00"}])
    times = {item["id"]: item["time"] for item in moved}
    assert times["morning"] == "05:30" and times["evening"] == "18:00" and times["weekend"] == "05:30"


def test_a_departure_is_ready_on_its_day_and_charges_as_cheap_as_it_says() -> None:
    from custom_components.ev_household_planner.departures import ceiling, deadline

    evening = _at(19, 20)  # a Monday evening
    assert deadline({"day": "next", "time": "17:00"}, evening) == _at(20, 17)
    assert deadline({"day": "tomorrow", "time": "17:00"}, _at(20, 1)) == _at(21, 17)
    assert deadline({"day": "today", "time": "17:00"}, evening) is None
    assert deadline({"day": "sat", "time": "09:30"}, evening) == _at(24, 9, 30)
    assert deadline({"day": "mon", "time": "06:00"}, evening) == _at(26, 6)
    assert deadline({"day": "date", "time": "06:00"}, evening, date(2026, 10, 30)) == _at(30, 6)
    slots = _slots([1.0, 0.5, 0.6, 2.0, 0.4, 0.3], forecast_from=4)
    assert ceiling({"price": "lowest", "pct": 20}, slots, None) == pytest.approx(0.6)
    assert ceiling({"price": "cheapest", "pct": 50}, slots, None) == pytest.approx(0.5)
    assert ceiling({"price": "normal"}, slots, None) is None


async def test_your_own_departure_is_set_with_its_target(
    hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    household = init_integration.runtime_data
    tesla = household.vehicles[TESLA]
    await household.async_update_settings(
        {
            "departures": [
                {"id": "away", "name": "Sommerhus", "day": "tomorrow", "time": "17:00", "target": 90},
                {"id": "holiday", "day": "date", "time": "06:00", "price": "cheapest", "pct": 10},
            ]
        }
    )
    at = await household.async_set_trip(TESLA, "away")
    await settle(hass, freezer)
    assert at is not None and at.hour == 17 and at.date() == (dt_now(hass) + timedelta(days=1)).date()
    assert tesla.trip is not None and tesla.trip["target"] == 90
    assert tesla.deadline == at


async def test_a_trip_makes_the_week_plan_again_at_once(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    household = init_integration.runtime_data
    household.settings[SET_INSIGHT] = True
    household.settings[SET_INSIGHT_USE] = True
    made: list[datetime] = []

    async def week(now: datetime, vehicle_id: str | None = None) -> None:
        made.append(now)

    monkeypatch.setattr(household.insight, "async_week", week)
    await household.async_set_trip(TESLA, "morning", target=100)
    await household.async_set_trip(TESLA, None)
    await settle(hass, freezer)
    assert len(made) == 2


async def test_a_one_off_departure_can_ask_for_the_climate(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    household = init_integration.runtime_data
    tesla = household.vehicles[TESLA]
    started: list[tuple[bool, float | None]] = []

    async def climate(vehicle: Any, on: bool, temperature: float | None = None) -> None:
        started.append((on, temperature))

    household._async_climate = climate
    tesla.config["climate_entity"] = "switch.tesla_climate"
    tomorrow = dt_util.now().date() + timedelta(days=1)
    at = await household.async_set_trip(TESLA, "once", day=tomorrow, at_time="09:30", climate=20.5)
    assert at is not None and tesla.trip["climate"] == 20.5
    assert household._climate_wanted(tesla, at) == (True, 20.5)
    tesla.deadline = at
    await household._async_auto_climate(tesla, at - timedelta(minutes=10))
    assert started == [(True, 20.5)]
    # Without it, a one-off departure keeps the climate as before (off unless the automatic climate asks).
    at = await household.async_set_trip(TESLA, "once", day=tomorrow, at_time="10:30")
    assert tesla.trip["climate"] is None
    assert household._climate_wanted(tesla, at) == (False, None)


async def test_each_date_has_its_own_change_of_the_week_plan(
    hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Two dates changed "only this day" both stand, and the week plan's other days are as they were."""
    household = init_integration.runtime_data
    tesla = household.vehicles[TESLA]
    await household.async_set_trip(TESLA, None)
    await settle(hass, freezer)
    usual = tesla.deadline
    assert usual is not None
    today = dt_util.now().date()
    first, second = today + timedelta(days=3), today + timedelta(days=1)
    await household.async_set_vehicle(TESLA, {"day_once": {first.isoformat(): {"time": "09:15", "target": 100}}})
    once = dict(tesla.settings["day_once"])
    once[second.isoformat()] = {"time": "05:45", "target": None}
    await household.async_set_vehicle(TESLA, {"day_once": once})
    await settle(hass, freezer)
    assert set(tesla.settings["day_once"]) == {first.isoformat(), second.isoformat()}
    schedule, targets, fixed = tesla.week_days()
    days = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    assert schedule[days[first.weekday()]] == "09:15" and schedule[days[second.weekday()]] == "05:45"
    assert targets[days[first.weekday()]] == 100 and days[first.weekday()] in fixed
    assert days[second.weekday()] not in fixed
    # The week plan's own days are not written to, and a date gone by is dropped when the settings are saved.
    assert (tesla.settings.get("schedule") or {}).get(days[first.weekday()], "default") != "09:15"
    await household.async_set_vehicle(
        TESLA, {"day_once": {**once, (today - timedelta(days=2)).isoformat(): {"time": "08:00"}}}
    )
    assert (today - timedelta(days=2)).isoformat() not in tesla.settings["day_once"]


# ----------------------------------------------------------------------
# The trip as a select on each car (2.5.0b108)


async def test_each_car_has_its_trip_as_a_select_both_ways(
    hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """The dropdown under Charging as a select: it shows the trip set in the panel, and setting it does the same."""
    household = init_integration.runtime_data
    tesla = household.vehicles[TESLA]
    state = hass.states.get("select.tesla_trip")
    assert state is not None and state.state == "none"
    assert state.attributes["options"] == [
        "none",
        "morning",
        "midday",
        "afternoon",
        "evening",
        "tomorrow_afternoon",
        "weekend",
        "holiday",
    ]
    assert hass.states.get("select.mercedes_trip") is not None
    # Chosen from an automation: as the panel's dropdown does it.
    await hass.services.async_call(
        "select", "select_option", {"entity_id": "select.tesla_trip", "option": "weekend"}, blocking=True
    )
    await settle(hass, freezer)
    assert tesla.trip is not None and tesla.trip["kind"] == "weekend"
    assert tesla.deadline is not None and tesla.deadline.weekday() == 0 and tesla.deadline.hour == 6
    assert hass.states.get("select.tesla_trip").state == "weekend"
    # Chosen in the panel (its vehicle_trip command calls the same): the select follows.
    await household.async_set_trip(TESLA, "afternoon")
    await settle(hass, freezer)
    assert hass.states.get("select.tesla_trip").state == "afternoon"
    # Back to the week plan.
    await hass.services.async_call(
        "select", "select_option", {"entity_id": "select.tesla_trip", "option": "none"}, blocking=True
    )
    await settle(hass, freezer)
    assert tesla.trip is None and hass.states.get("select.tesla_trip").state == "none"
    # A one-off departure moved in the week plan is not one of the list: the week plan, as in the panel.
    tomorrow = dt_util.now().date() + timedelta(days=1)
    await household.async_set_trip(TESLA, "once", day=tomorrow, at_time="09:30")
    await settle(hass, freezer)
    assert hass.states.get("select.tesla_trip").state == "none"


async def test_the_trip_select_has_your_own_departures_and_the_holiday_needs_its_day(
    hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    household = init_integration.runtime_data
    tesla = household.vehicles[TESLA]
    await household.async_update_settings(
        {
            "departures": [
                {"id": "away", "name": "Sommerhus", "day": "tomorrow", "time": "17:00", "target": 90},
                {"id": "holiday", "day": "date", "time": "06:00", "price": "cheapest", "pct": 10},
            ]
        }
    )
    await settle(hass, freezer)
    assert hass.states.get("select.tesla_trip").attributes["options"] == ["none", "Sommerhus", "holiday"]
    await hass.services.async_call(
        "select", "select_option", {"entity_id": "select.tesla_trip", "option": "Sommerhus"}, blocking=True
    )
    await settle(hass, freezer)
    assert tesla.trip is not None and tesla.trip["kind"] == "away" and tesla.trip["target"] == 90
    assert hass.states.get("select.tesla_trip").state == "Sommerhus"
    # The holiday without its day home: nothing is set, as in the panel, and the action says what it needs.
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "select", "select_option", {"entity_id": "select.tesla_trip", "option": "holiday"}, blocking=True
        )
    assert tesla.trip is not None and tesla.trip["kind"] == "away"
    # With its day (the set_trip action, or the panel's date): shown, and chosen again it keeps its day.
    home = dt_util.now().date() + timedelta(days=5)
    await household.async_set_trip(TESLA, "holiday", day=home)
    await settle(hass, freezer)
    assert hass.states.get("select.tesla_trip").state == "holiday"
    await hass.services.async_call(
        "select", "select_option", {"entity_id": "select.tesla_trip", "option": "holiday"}, blocking=True
    )
    assert tesla.trip is not None and tesla.trip["day"] == home.isoformat()
    # A trip whose departure is no longer in the list is still shown.
    await household.async_update_settings({"departures": [{"id": "holiday", "day": "date", "time": "06:00"}]})
    await household.async_set_trip(TESLA, "morning")
    await settle(hass, freezer)
    state = hass.states.get("select.tesla_trip")
    assert state.state == "morning" and "morning" in state.attributes["options"]
