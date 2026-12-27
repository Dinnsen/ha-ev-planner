"""Tests for starting and stopping charging through the car or the charger."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.ev_household_planner.household import Household, guess_option

from .conftest import (
    CABLE,
    CARPORT,
    CHARGE_SWITCH,
    CHARGER_SWITCH,
    CHARGING,
    NIGHT,
    PRICE_ENTITY,
    SOC,
    TESLA,
    NotifyCalls,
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


async def _setup(hass: HomeAssistant, freezer: FrozenDateTimeFactory, entry: MockConfigEntry) -> MockConfigEntry:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    return entry


def _night(now: datetime, hour: int) -> datetime:
    return (now + timedelta(days=1)).replace(hour=hour, minute=0, second=0)


async def test_car_starts_and_stops_with_the_plan(
    hass: HomeAssistant, switches: SwitchCalls, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    now = dt_util.now()
    # Waiting: the switch is already off, so nothing is sent (and the car is not woken).
    assert switches.calls == []
    await move(hass, freezer, _night(now, 2))
    assert switches.calls == [("turn_on", CHARGE_SWITCH)]
    charge_now = hass.states.get("binary_sensor.tesla_charge_now")
    assert charge_now is not None and charge_now.state == "on"
    assert hass.states.get("sensor.tesla_status").state == "charging"
    # The attributes of EV Smart Charging's charging sensor.
    assert charge_now.attributes["current_price"] == 0.3
    assert charge_now.attributes["ev_soc"] == 50
    assert charge_now.attributes["ev_target_soc"] == 80
    assert charge_now.attributes["charging_number_of_hours"] > 0
    assert charge_now.attributes["opportunistic"] is False

    # Full: pause.
    hass.states.async_set(SOC, "80")
    await settle(hass, freezer)
    assert switches.calls[-1] == ("turn_off", CHARGE_SWITCH)
    assert hass.states.get("sensor.tesla_status").state == "completed"


async def test_nothing_is_sent_before_the_start_has_read_the_calendars_and_the_week_plan(
    hass: HomeAssistant,
    now: datetime,
    switches: SwitchCalls,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate = asyncio.Event()
    read = Household._async_refresh_calendars

    async def slow(self: Household) -> None:
        await gate.wait()
        await read(self)

    monkeypatch.setattr(Household, "_async_refresh_calendars", slow)
    set_prices(hass, now, NIGHT)
    # The car charges by itself as Home Assistant starts: the plan says wait, so it is paused, but only
    # once what the start reads is in.
    set_tesla(hass, switch=True)
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    for _ in range(3):
        freezer.tick(timedelta(seconds=2))
        async_fire_time_changed(hass, dt_util.now())
        hass.states.async_set(SOC, "51", {"unit_of_measurement": "%"})
        for _ in range(20):
            await asyncio.sleep(0)
    assert switches.calls == []

    gate.set()
    await hass.async_block_till_done()
    await settle(hass, freezer)
    assert switches.calls == [("turn_off", CHARGE_SWITCH)]
    await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()


async def test_plugging_in_pauses_a_car_that_starts_by_itself(
    hass: HomeAssistant, switches: SwitchCalls, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    assert hass.states.get("sensor.tesla_status").state == "unplugged"
    assert hass.states.get("sensor.tesla_charger_control").state == "released"

    hass.states.async_set(CABLE, "on")
    hass.states.async_set(CHARGE_SWITCH, "on")
    await settle(hass, freezer)
    assert switches.calls == [("turn_off", CHARGE_SWITCH)]


async def test_manual_start_is_respected(
    hass: HomeAssistant, switches: SwitchCalls, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    # Started by hand in the car's app: EV Planner waits for the next change of plan.
    hass.states.async_set(CHARGE_SWITCH, "on")
    await settle(hass, freezer)
    assert switches.calls == []


async def test_charge_now_mode(
    hass: HomeAssistant, switches: SwitchCalls, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    await hass.services.async_call(
        "select", "select_option", {ATTR_ENTITY_ID: "select.tesla_mode", "option": "charge_now"}, blocking=True
    )
    await settle(hass, freezer)
    assert switches.calls == [("turn_on", CHARGE_SWITCH)]
    assert hass.states.get("sensor.tesla_status").state == "charging_now"

    # Full: back to smart by itself.
    hass.states.async_set(SOC, "80")
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert hass.states.get("select.tesla_mode").state == "smart"

    await hass.services.async_call(
        "select", "select_option", {ATTR_ENTITY_ID: "select.tesla_mode", "option": "pause"}, blocking=True
    )
    await settle(hass, freezer)
    assert hass.states.get("sensor.tesla_status").state == "paused"


async def test_low_battery_charges_right_away(
    hass: HomeAssistant, switches: SwitchCalls, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    await hass.services.async_call(
        "switch", "turn_on", {ATTR_ENTITY_ID: "switch.tesla_charge_at_low_battery"}, blocking=True
    )
    hass.states.async_set(SOC, "10")
    await settle(hass, freezer)
    assert ("turn_on", CHARGE_SWITCH) in switches.calls
    assert hass.states.get("sensor.tesla_status").state == "charging_low_soc"


async def test_charging_that_does_not_start_is_retried_then_reported(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    notify = NotifyCalls(hass)
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    entry = entry_with(
        charger_sub(),
        vehicle_sub(TESLA, "Tesla", tesla_data()),
        options={"notify_services": ["notify.mobile_app_phone"]},
    )
    await _setup(hass, freezer, entry)

    start = _night(now, 2)
    await move(hass, freezer, start)
    assert switches.calls == [("turn_on", CHARGE_SWITCH)]
    # The car says it is not charging: try again after a few minutes, and again a little later ...
    await move(hass, freezer, start + timedelta(minutes=7))
    assert switches.calls == [("turn_on", CHARGE_SWITCH)] * 2
    await move(hass, freezer, start + timedelta(minutes=13))
    assert switches.calls == [("turn_on", CHARGE_SWITCH)] * 3
    assert hass.states.get("binary_sensor.tesla_charging_problem").state == "off"
    # ... then report it.
    await move(hass, freezer, start + timedelta(minutes=25))
    assert hass.states.get("binary_sensor.tesla_charging_problem").state == "on"
    problem = [call for call in notify.calls if call.get("data", {}).get("tag") == f"evp_problem_{TESLA}"]
    assert problem and problem[0]["data"]["notification_icon"] == "mdi:ev-plug-type2"
    assert problem[0]["message"].startswith("Tesla should be charging")
    # While it is reported, it is not sent again and again (2.5.2b38): only when something has changed, here its
    # level; once it charges, the report goes.
    await move(hass, freezer, start + timedelta(minutes=56))
    assert switches.calls == [("turn_on", CHARGE_SWITCH)] * 3
    hass.states.async_set(SOC, "31", {"unit_of_measurement": "%"})
    await move(hass, freezer, start + timedelta(minutes=57))
    await move(hass, freezer, start + timedelta(minutes=86))
    assert switches.calls == [("turn_on", CHARGE_SWITCH)] * 4
    hass.states.async_set(CHARGING, "on")
    await move(hass, freezer, start + timedelta(minutes=120))
    assert hass.states.get("binary_sensor.tesla_charging_problem").state == "off"


async def test_a_car_that_keeps_charging_on_pause_is_reported(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """The car starts by itself when plugged in, and the pause does not take."""
    notify = NotifyCalls(hass)
    set_prices(hass, now, NIGHT)
    set_tesla(hass, cable=False, charging=True)
    entry = entry_with(
        charger_sub(),
        vehicle_sub(TESLA, "Tesla", tesla_data()),
        options={"notify_services": ["notify.mobile_app_phone"]},
    )
    await _setup(hass, freezer, entry)
    hass.states.async_set(CABLE, "on")
    await settle(hass, freezer)
    # The switch already says off, so nothing is sent yet ...
    assert switches.calls == []
    # ... but the car still charges: pause it again (twice), then report it.
    await move(hass, freezer, now + timedelta(minutes=7))
    assert switches.calls == [("turn_off", CHARGE_SWITCH)]
    await move(hass, freezer, now + timedelta(minutes=13))
    assert switches.calls == [("turn_off", CHARGE_SWITCH)] * 2
    assert hass.states.get("binary_sensor.tesla_charging_problem").state == "off"
    await move(hass, freezer, now + timedelta(minutes=25))
    assert hass.states.get("binary_sensor.tesla_charging_problem").state == "on"
    problem = [call for call in notify.calls if call.get("data", {}).get("tag") == f"evp_problem_{TESLA}"]
    assert problem and "still charging" in problem[0]["message"]


async def test_a_full_car_that_does_not_charge_is_fine(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=79.5)
    entry = entry_with(charger_sub(), vehicle_sub(TESLA, "Tesla", tesla_data()))
    await _setup(hass, freezer, entry)
    await hass.services.async_call(
        "select", "select_option", {ATTR_ENTITY_ID: "select.tesla_mode", "option": "charge_now"}, blocking=True
    )
    await settle(hass, freezer)
    assert switches.calls == [("turn_on", CHARGE_SWITCH)]
    for minutes in (7, 13, 25):
        await move(hass, freezer, now + timedelta(minutes=minutes))
    assert switches.calls == [("turn_on", CHARGE_SWITCH)]
    assert hass.states.get("binary_sensor.tesla_charging_problem").state == "off"


async def test_charging_that_starts_is_not_reported(
    hass: HomeAssistant, switches: SwitchCalls, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    start = _night(dt_util.now(), 2)
    await move(hass, freezer, start)
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)
    await move(hass, freezer, start + timedelta(minutes=7))
    assert switches.calls == [("turn_on", CHARGE_SWITCH)]
    assert hass.states.get("binary_sensor.tesla_charging_problem").state == "off"


async def test_charger_control_and_errors(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """A car started and stopped by the charger's switch."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(CHARGER_SWITCH, "on")
    entry = entry_with(
        charger_sub(carport_data(switch_entity=CHARGER_SWITCH)),
        vehicle_sub(TESLA, "Tesla", tesla_data(control="charger", control_entity=None, charger=CARPORT)),
    )
    await _setup(hass, freezer, entry)
    # Waiting: the charger's switch is turned off.
    assert switches.calls == [("turn_off", CHARGER_SWITCH)]
    await move(hass, freezer, _night(now, 2))
    assert switches.calls[-1] == ("turn_on", CHARGER_SWITCH)


DROPDOWN = "input_select.goe_force_state"
FORCE = ["Neutral", "Off", "On"]


async def test_a_charger_started_and_stopped_with_a_dropdown(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """GitHub #51: go-e's "Force state" (Neutral/Off/On) is the charger's switch. Off pauses, On charges; Neutral (the
    charger decides itself) is neither."""
    chosen: list[str] = []

    async def record(call: ServiceCall) -> None:
        chosen.append(call.data["option"])
        hass.states.async_set(call.data["entity_id"], call.data["option"], {"options": FORCE})

    hass.services.async_register("input_select", "select_option", record)
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(DROPDOWN, "Neutral", {"options": FORCE})
    entry = entry_with(
        charger_sub(carport_data(switch_entity=DROPDOWN)),
        vehicle_sub(TESLA, "Tesla", tesla_data(control="charger", control_entity=None, charger=CARPORT)),
    )
    await _setup(hass, freezer, entry)
    household = entry.runtime_data
    assert household.select_options(DROPDOWN) == ("On", "Off")
    # Waiting: Off.
    assert chosen == ["Off"]
    assert household._state(DROPDOWN) == "off"
    await move(hass, freezer, _night(now, 2))
    assert chosen[-1] == "On"
    assert household._state(DROPDOWN) == "on"
    hass.states.async_set(DROPDOWN, "Neutral", {"options": FORCE})
    assert household._state(DROPDOWN) == "Neutral"


async def test_a_dropdowns_options_as_set_up_or_found() -> None:
    """GitHub #51: the option that charges and the one that does not, as the charger's integration calls them."""
    assert guess_option(["0", "1", "2"], ("off", "1")) == "1"
    assert guess_option(["0", "2"], ("on", "2")) == "2"
    assert guess_option(["Neutral", "Charge", "Don\u2019t charge"], ("off", "don't_charge")) == "Don\u2019t charge"
    assert guess_option(["Neutral", "Charge", "Don't charge"], ("on", "charge")) == "Charge"
    assert guess_option(["Auto", "Manual"], ("on", "charge")) is None


async def test_a_dropdowns_own_options_as_set_up(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """Options of its own, set up with the charger: those, whatever the dropdown calls the others."""
    chosen: list[str] = []

    async def record(call: ServiceCall) -> None:
        chosen.append(call.data["option"])
        hass.states.async_set(call.data["entity_id"], call.data["option"], {"options": ["Auto", "Lad", "Hold"]})

    hass.services.async_register("input_select", "select_option", record)
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(DROPDOWN, "Auto", {"options": ["Auto", "Lad", "Hold"]})
    entry = entry_with(
        charger_sub(carport_data(switch_entity=DROPDOWN, switch_on_option="Lad", switch_off_option="Hold")),
        vehicle_sub(TESLA, "Tesla", tesla_data(control="charger", control_entity=None, charger=CARPORT)),
    )
    await _setup(hass, freezer, entry)
    assert entry.runtime_data.select_options(DROPDOWN) == ("Lad", "Hold")
    assert chosen == ["Hold"]


async def test_switch_errors_are_kept(
    hass: HomeAssistant, switches: SwitchCalls, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    switches.error = "boom"
    hass.states.async_set(CHARGE_SWITCH, "on")
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    hass.states.async_set(CABLE, "on")
    await settle(hass, freezer)
    assert hass.states.get("sensor.tesla_status").attributes["control_error"] == "boom"


async def test_switching_reports_errors(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    household = init_integration.runtime_data
    calls: list[str] = []

    async def fail(call: ServiceCall) -> None:
        raise HomeAssistantError("no way")

    async def record(call: ServiceCall) -> None:
        calls.append(f"{call.domain}.{call.service}")

    hass.services.async_register("input_boolean", "turn_on", fail)
    hass.services.async_register("input_boolean", "turn_off", record)
    hass.services.async_register("homeassistant", "turn_on", record)
    assert await household._async_switch("input_boolean.x", True) == "no way"
    assert await household._async_switch("input_boolean.x", False) is None
    assert await household._async_switch("lock.x", True) is None
    assert calls == ["input_boolean.turn_off", "homeassistant.turn_on"]
    # A domain without the action.
    assert await household._async_switch("fan.x", True)


@pytest.mark.parametrize("control", ["car", "charger"])
async def test_missing_control_entity(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls, control: str
) -> None:
    set_prices(hass, now, NIGHT)
    set_tesla(hass, switch=True)
    entry = entry_with(vehicle_sub(TESLA, "Tesla", tesla_data(control=control, control_entity=None, charger=None)))
    await _setup(hass, freezer, entry)
    assert hass.states.get("sensor.tesla_status").attributes["control_error"] == "no_control_entity"
    assert switches.calls == []


async def test_battery_capacity_from_the_car(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """A capacity sensor replaces the number from the setup while it has a value.

    Before the car has shown its speed, the capacity and the power (less 10 % lost) estimate it:
    30 % of 75 kWh at 9 kW takes 2.5 hours, of 60 kWh 2 hours.
    """
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set("sensor.tesla_capacity", "75000", {"unit_of_measurement": "Wh"})
    entry = entry_with(
        vehicle_sub(
            TESLA, "Tesla", tesla_data(capacity_entity="sensor.tesla_capacity", charger=None, imported_speed=None)
        )
    )
    await _setup(hass, freezer, entry)
    tesla = entry.runtime_data.vehicles[TESLA]
    assert tesla.capacity == 75
    assert tesla.plan is not None and tesla.plan.energy == pytest.approx(25)

    hass.states.async_set("sensor.tesla_capacity", "unavailable")
    await settle(hass, freezer)
    assert tesla.capacity == 60
    assert tesla.plan is not None and tesla.plan.energy == pytest.approx(20)


async def test_unknown_location_counts_as_away(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """Charging on the road is left alone, also when the car's location is unknown."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, switch=True, charging=True)
    hass.states.async_set("binary_sensor.tesla_home", "unavailable")
    entry = entry_with(vehicle_sub(TESLA, "Tesla", tesla_data(home_entity="binary_sensor.tesla_home", charger=None)))
    await _setup(hass, freezer, entry)
    assert switches.calls == []
    hass.states.async_set("binary_sensor.tesla_home", "off")
    await settle(hass, freezer)
    assert switches.calls == []
    # Home again: the plan says wait.
    hass.states.async_set("binary_sensor.tesla_home", "on")
    await settle(hass, freezer)
    assert switches.calls == [("turn_off", CHARGE_SWITCH)]


async def test_a_plan_on_forecast_prices_says_so_and_can_be_made_from_the_known_prices(
    hass: HomeAssistant, switches: SwitchCalls, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Ready by in three days: the cheap hours are a forecast, until the car is told to use what is known."""
    household = init_integration.runtime_data
    tesla = household.vehicles[TESLA]
    start = dt_util.now().replace(minute=0, second=0, microsecond=0)
    hours = lambda first, prices: [  # noqa: E731
        {"hour": (start + timedelta(hours=first + i)).isoformat(), "price": price} for i, price in enumerate(prices)
    ]
    published = [2.0, 1.9, 1.8, 1.7, 1.9, 2.0, 2.1, 2.2]
    # The forecast goes on for four days, and is at its cheapest two days from now.
    forecast = [0.2 if 40 <= i < 46 else 1.6 for i in range(96)]
    hass.states.async_set(
        PRICE_ENTITY,
        "2.0",
        {"raw_today": hours(0, published), "raw_tomorrow": [], "forecast": hours(len(published), forecast)},
    )
    days = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    off = {days[(start + timedelta(days=d)).weekday()]: "none" for d in range(3)}
    await household.async_set_vehicle(TESLA, {"ready_by": "07:00", "use_ready_by": True, "schedule": off})
    await settle(hass, freezer)
    now = dt_util.now()
    known_end = start + timedelta(hours=len(published))
    assert tesla.plan is not None and tesla.plan.segments
    assert tesla.plan.start >= known_end, "the cheapest hours are the forecast's"
    assert household.plan_on_forecast(tesla, now)
    # The same charge on the published prices alone costs more, and the panel is told what.
    assert tesla.other_cost is not None and tesla.other_cost > tesla.plan.cost

    await household.async_set_vehicle(TESLA, {"known_prices": True})
    await settle(hass, freezer)
    assert tesla.plan is not None and tesla.plan.segments
    assert tesla.plan.end <= known_end, "only hours with a published price"
    assert not household.plan_on_forecast(tesla, dt_util.now())
    assert tesla.other_cost is not None and tesla.other_cost < tesla.plan.cost
    # The ready-by time is the household's own, as before.
    assert tesla.deadline is not None and tesla.deadline > known_end


# ----------------------------------------------------------------------
# A pause that can be taken up again (2.5.2b32, PLANREGLER regel 32): a stop that ends the session is never a pause.


def _amps(household: Household) -> list[tuple[str, float]]:
    """The currents EV Planner set, by its own timeline."""
    return [(e["entity"], float(e["amps"])) for e in household.events.since() if e["kind"] == "current"]


def _input_numbers(hass: HomeAssistant) -> None:
    """``input_number.set_value`` mirrored in the state (a charger's current, as a helper: no integration needed)."""

    async def record(call: ServiceCall) -> None:
        hass.states.async_set(call.data[ATTR_ENTITY_ID], str(call.data["value"]), {"min": 0, "max": 16})

    hass.services.async_register("input_number", "set_value", record)


def _registered(hass: HomeAssistant, domain: str, platform: str, key: str, object_id: str) -> str:
    return er.async_get(hass).async_get_or_create(domain, platform, key, suggested_object_id=object_id).entity_id


async def _ocpp_setup(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, now: datetime, *, current: bool, own_switch: bool
) -> tuple[MockConfigEntry, str, str | None]:
    """The Tesla controlled by an OCPP charger's switch (its "off" ends the transaction)."""
    switch = _registered(hass, "switch", "ocpp", "cp1_charge_control", "carport_charge_control")
    number = "input_number.carport_maximum_current" if current else None
    _input_numbers(hass)
    hass.states.async_set(switch, "on")
    if number:
        hass.states.async_set(number, "16", {"min": 0, "max": 16})
    set_prices(hass, now, NIGHT)
    set_tesla(hass, switch=True)
    data = carport_data(switch_entity=switch, **({"current_entity": number} if number else {}))
    car = tesla_data(control="charger", **({} if own_switch else {"control_entity": None}))
    entry = entry_with(charger_sub(data), vehicle_sub(TESLA, "Tesla", car))
    await _setup(hass, freezer, entry)
    return entry, switch, number


async def test_a_stop_that_ends_the_session_is_never_used_as_a_pause(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    # With a current: the pause is 0 A, the switch is left alone, and the start gives the current back.
    entry, switch, number = await _ocpp_setup(hass, freezer, now, current=True, own_switch=False)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    assert (switch_off := ("turn_off", switch)) not in switches.calls
    assert _amps(household) == [(number, 0.0)]
    assert tesla.paused_by == "current"
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    await settle(hass, freezer)
    assert _amps(household)[-1][0] == number and _amps(household)[-1][1] >= 6
    assert switch_off not in switches.calls
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_a_stop_that_ends_the_session_pauses_by_the_car_or_not_at_all(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    # No current, the car has its own switch: the car pauses, and the car starts again.
    entry, switch, _ = await _ocpp_setup(hass, freezer, now, current=False, own_switch=True)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    assert ("turn_off", switch) not in switches.calls
    assert ("turn_off", CHARGE_SWITCH) in switches.calls
    assert tesla.paused_by == "car"
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    await settle(hass, freezer)
    assert switches.calls[-1] == ("turn_on", CHARGE_SWITCH)
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_a_stop_that_ends_the_session_with_nothing_else_is_no_pause(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry, _switch, _ = await _ocpp_setup(hass, freezer, now, current=False, own_switch=False)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    # Nothing can pause it and let it start again: no stop at all, and the timeline says why once.
    assert switches.calls == []
    assert tesla.refrained and tesla.paused_by is None
    refrains = [e for e in household.events.since() if e.get("kind") == "refrain"]
    assert len(refrains) == 1 and refrains[0]["why"] == "no_resumable_lever"


async def test_over_the_chargers_pause_budget_the_car_pauses(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    # A Zaptec: its current changes at most once in 15 minutes; its switch ends the session.
    switch = _registered(hass, "switch", "zaptec", "z1_charger_operation_mode", "carport_charging")
    number = "input_number.carport_max_current"
    _input_numbers(hass)
    hass.states.async_set(switch, "on")
    hass.states.async_set(number, "16", {"min": 0, "max": 16})
    set_prices(hass, now, NIGHT)
    set_tesla(hass, switch=True)
    entry = entry_with(
        charger_sub(carport_data(switch_entity=switch, current_entity=number)),
        vehicle_sub(TESLA, "Tesla", tesla_data(control="charger")),
    )
    await _setup(hass, freezer, entry)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    assert _amps(household) == [(number, 0.0)] and tesla.paused_by == "current"
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    await settle(hass, freezer)
    assert _amps(household)[-1][1] >= 6
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    await household.async_set_vehicle(TESLA, {"mode": "smart"})
    await settle(hass, freezer)
    # The second pause within 15 minutes: the car's own switch, not the charger's current.
    assert tesla.paused_by == "car"
    assert switches.calls[-1] == ("turn_off", CHARGE_SWITCH)
    assert [value for _entity, value in _amps(household)].count(0.0) == 1
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_what_ev_planner_changed_is_given_back_when_the_car_leaves(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry, _switch, number = await _ocpp_setup(hass, freezer, now, current=True, own_switch=False)
    household = entry.runtime_data
    assert _amps(household) == [(number, 0.0)]
    # The cable out: the charger gets its current back (it was at 0 A for this car).
    set_tesla(hass, cable=False, switch=True)
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert _amps(household)[-1][0] == number and _amps(household)[-1][1] >= 6
    assert not household.chargers[CARPORT].held
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_a_car_paused_by_its_own_limit_gets_it_back_when_it_leaves(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    # A Mercedes pauses by lowering its limit (its switch; maxSocLowerLimit): the limit goes back with the cable out.
    set_prices(hass, now, NIGHT)
    set_tesla(hass, switch=True)
    hass.states.async_set(SOC, "50", {"unit_of_measurement": "%", "maxSocLowerLimit": 50})
    entry = entry_with(charger_sub(), vehicle_sub(TESLA, "Tesla", tesla_data()))
    await _setup(hass, freezer, entry)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    assert switches.calls[-1] == ("turn_off", CHARGE_SWITCH) and tesla.paused_by == "car"
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    assert switches.calls[-1] == ("turn_on", CHARGE_SWITCH)
    assert any(e.get("kind") == "give_back" for e in household.events.since())
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
