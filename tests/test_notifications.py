"""Tests for reminders, live notifications, messages, notification actions and widgets."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, PropertyMock, patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.notifications import (
    COLOR_WARN,
    battery_icon,
    icon_data,
    is_mobile_app,
    service_name,
    tag_for,
)

from .conftest import (
    CABLE,
    CHARGING,
    NIGHT,
    SOC,
    TESLA,
    NotifyCalls,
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

PHONE = "notify.mobile_app_phone"


@pytest.fixture
async def household(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> MockConfigEntry:
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    entry = entry_with(
        charger_sub(),
        vehicle_sub(TESLA, "Tesla", tesla_data()),
        options={"notify_services": [PHONE, "notify.family_email"], "update_widgets": True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    return entry


async def _switch(hass: HomeAssistant, entity_id: str, on: bool = True) -> None:
    await hass.services.async_call(
        "switch", "turn_on" if on else "turn_off", {ATTR_ENTITY_ID: entity_id}, blocking=True
    )


def test_helpers() -> None:
    assert service_name("notify.mobile_app_x") == "mobile_app_x"
    assert service_name("mobile_app_x") == "mobile_app_x"
    assert is_mobile_app("notify.mobile_app_x")
    assert not is_mobile_app("notify.email")
    assert tag_for("live", "a b/c") == "evp_live_a_b_c"
    assert len(tag_for("live", "x" * 100)) == 64


async def test_plug_in_reminder(
    hass: HomeAssistant, notify: NotifyCalls, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    email = NotifyCalls(hass, "family_email")
    hass.states.async_set(CABLE, "off")
    hass.states.async_set(SOC, "40")
    await _switch(hass, "switch.tesla_plug_in_reminder")
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))

    reminders = [call for call in notify.calls if call.get("data", {}).get("tag") == f"evp_reminder_{TESLA}"]
    assert len(reminders) == 1
    assert "Tesla" in reminders[0]["title"]
    # The battery at the car's level (2.5.2b42), the glyph in the message's colour and not put in a group: an
    # iPhone shows it as the message's icon (with "group" it showed Home Assistant's; the owner's iPhone, 28/12).
    assert reminders[0]["data"]["notification_icon"].startswith("mdi:battery")
    assert reminders[0]["data"]["notification_icon_color"] == "#E9B949"
    assert "group" not in reminders[0]["data"] and "color" not in reminders[0]["data"]
    actions = [action["action"] for action in reminders[0]["data"]["actions"]]
    assert actions == [f"EV_PLANNER_CHARGE_NOW_{TESLA}", f"EV_PLANNER_FOLLOW_PLAN_{TESLA}"]
    # When it charges and about what it costs; not the cheapest quarter apart, which may lie
    # outside those hours and read as a contradiction (2.5.2b43).
    assert reminders[0]["message"] == (
        "Tesla is at 40 % and not plugged in. Charges tonight 01:15-04:00, about 9.50 DKK."
    )
    assert "Cheapest price" not in reminders[0]["message"]
    # A plain notify action gets the text only.
    assert email.calls and "data" not in email.calls[0]

    # Only once a day.
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert len([c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_reminder_{TESLA}"]) == 1

    # Plugging in clears it.
    hass.states.async_set(CABLE, "on")
    await settle(hass, freezer)
    assert {"message": "clear_notification", "data": {"tag": f"evp_reminder_{TESLA}"}} in notify.calls


async def test_notifications_in_the_chosen_language(
    hass: HomeAssistant, notify: NotifyCalls, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    assert hass.config.language == "en"
    await household.runtime_data.async_update_settings({"language": "da"})
    hass.states.async_set(CABLE, "off")
    hass.states.async_set(SOC, "40")
    await _switch(hass, "switch.tesla_plug_in_reminder")
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    reminders = [call for call in notify.calls if call.get("data", {}).get("tag") == f"evp_reminder_{TESLA}"]
    assert (
        reminders
        and reminders[0]["message"] == "Tesla er på 40 % og ikke tilsluttet. Lader i nat 01.15-04.00, ca. 9,50 kr."
    )
    # The line widgets show follows the same language.
    assert household.runtime_data.status_text("unplugged") == "Ikke tilsluttet"
    await household.runtime_data.async_update_settings({"language": "en"})
    assert household.runtime_data.status_text("unplugged") == "Not plugged in"
    assert household.runtime_data.status_text("10.00-11.00") == "10.00-11.00"


async def test_plan_periods_in_words(
    hass: HomeAssistant, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    zone = dt_util.get_default_time_zone()
    freezer.move_to(datetime(2026, 10, 21, 16, 0, tzinfo=zone))
    day = datetime(2026, 10, 22, tzinfo=zone)
    plan = SimpleNamespace(
        segments=[
            {"start": day.replace(hour=4), "end": day.replace(hour=4, minute=41)},
            {"start": day.replace(hour=12), "end": day.replace(hour=14)},
        ]
    )
    runtime = household.runtime_data
    assert runtime._plan_windows(plan) == "tonight 04:00-04:41 and tomorrow 12:00-14:00"
    await runtime.async_update_settings({"language": "da"})
    assert runtime._plan_windows(plan) == "i nat 04.00-04.41 og i morgen 12.00-14.00"
    later = SimpleNamespace(
        segments=[
            {"start": day.replace(day=24, hour=h), "end": day.replace(day=24, hour=h + 1)} for h in range(1, 9, 2)
        ]
    )
    assert runtime._plan_windows(later) == "24/10 01.00-02.00, 03.00-04.00 og 05.00-06.00 …"
    assert runtime._plan_windows(SimpleNamespace(segments=[])) == "-"
    assert (
        runtime._window(datetime(2026, 10, 21, 18, 0, tzinfo=zone), datetime(2026, 10, 21, 19, 0, tzinfo=zone))
        == "18.00-19.00"
    )


async def test_reminder_without_a_plan_and_not_when_charged_enough(
    hass: HomeAssistant, notify: NotifyCalls, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    hass.states.async_set(CABLE, "off")
    await _switch(hass, "switch.tesla_plug_in_reminder")
    hass.states.async_set(SOC, "70")  # above the 60 % threshold
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert not [c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_reminder_{TESLA}"]

    hass.states.async_set(SOC, "20")
    hass.states.async_set("sensor.energi_data_service", "unavailable")
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    reminder = [c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_reminder_{TESLA}"]
    assert reminder and "20" in reminder[0]["message"]


async def test_reminder_only_at_a_low_price(
    hass: HomeAssistant, notify: NotifyCalls, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    planner = household.runtime_data
    hass.states.async_set(CABLE, "off")
    hass.states.async_set(SOC, "40")
    await planner.async_set_vehicle(TESLA, {"reminder": True, "reminder_price_enabled": True, "reminder_price": 0.2})
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    # The cheapest price (0.3) is not below 0.2: no reminder today.
    assert not [c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_reminder_{TESLA}"]
    assert planner.vehicles[TESLA].reminded_on == dt_util.now().date().isoformat()

    planner.vehicles[TESLA].reminded_on = None
    await planner.async_set_vehicle(TESLA, {"reminder_price": 0.35})
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert [c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_reminder_{TESLA}"]
    assert hass.states.get("number.tesla_remind_below_price").state == "0.35"
    assert hass.states.get("switch.tesla_remind_only_at_a_low_price").state == "on"


async def test_reminder_days_repeats_and_phones(
    hass: HomeAssistant, notify: NotifyCalls, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    planner = household.runtime_data
    email = NotifyCalls(hass, "family_email")
    hass.states.async_set(CABLE, "off")
    hass.states.async_set(SOC, "40")

    def reminders() -> int:
        return len([c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_reminder_{TESLA}"])

    # Monday is not one of the days.
    await planner.async_set_vehicle(TESLA, {"reminder": True, "reminder_days": ["tue"]})
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert reminders() == 0

    await planner.async_set_vehicle(TESLA, {"reminder_days": ["mon"], "reminder_repeat": 30, "notify_targets": [PHONE]})
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert reminders() == 1
    await move(hass, freezer, dt_util.now() + timedelta(minutes=10))
    assert reminders() == 1
    for expected in (2, 3, 4, 4):
        await move(hass, freezer, dt_util.now() + timedelta(minutes=31))
        assert reminders() == expected
    # Only the chosen phone.
    assert email.calls == []
    assert float(hass.states.get("number.tesla_repeat_reminder_every").state) == 30
    assert float(hass.states.get("number.tesla_low_price_within").state) == 24


async def test_live_notification_while_charging_and_message_when_done(
    hass: HomeAssistant, notify: NotifyCalls, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    await _switch(hass, "switch.tesla_live_notification")
    await _switch(hass, "switch.tesla_notify_when_charged")
    await hass.services.async_call(
        "select", "select_option", {ATTR_ENTITY_ID: "select.tesla_mode", "option": "charge_now"}, blocking=True
    )
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)

    live = [c for c in notify.calls if c.get("data", {}).get("live_update")]
    assert live
    first = live[0]
    assert first["title"] == "Tesla"
    assert first["data"]["tag"] == f"evp_live_{TESLA}"
    assert first["data"]["notification_icon"] == "mdi:battery-charging-50"
    assert first["data"]["progress"] == 50 and first["data"]["progress_max"] == 80
    assert first["data"]["critical_text"] == "50 %"
    assert "silent" not in first["data"]

    # The level rises: an update, quietly, at most every few minutes.
    hass.states.async_set(SOC, "55")
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=6))
    updates = [c for c in notify.calls if c.get("data", {}).get("live_update")]
    assert len(updates) == 2
    assert updates[-1]["data"]["silent"] is True
    assert updates[-1]["data"]["progress"] == 55
    # A small change right after is not sent.
    hass.states.async_set(SOC, "56")
    await settle(hass, freezer)
    assert len([c for c in notify.calls if c.get("data", {}).get("live_update")]) == 2

    # Stops: the live notification ends, and a message says what was charged.
    hass.states.async_set(CHARGING, "off")
    await settle(hass, freezer)
    assert {"message": "clear_notification", "data": {"tag": f"evp_live_{TESLA}"}} in notify.calls
    done = [c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_done_{TESLA}"]
    assert done and done[0]["data"]["notification_icon"].startswith("mdi:battery")
    assert "kWh" in done[0]["message"]
    # Stopped short of the target, so it does not say "charged".
    assert done[0]["message"].startswith("Paused at 56 % of 80 %")
    assert hass.states.get("sensor.tesla_energy_this_month").state != "0.0"
    # The charge goes to the history when the car is unplugged, not when it pauses.
    tesla = household.runtime_data.vehicles[TESLA]
    assert tesla.history == []
    assert tesla.session is not None and not tesla.session.charging
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    assert tesla.history == []
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    history = tesla.history
    assert history and history[0]["energy"] > 0
    assert history[0]["plugged"] is True
    assert len(history[0]["periods"]) == 1
    # Only one message for the stop: unplugging does not send another.
    assert len([c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_done_{TESLA}"]) == 1
    # The last charge as sensors, for use elsewhere in Home Assistant.
    await settle(hass, freezer)
    assert float(hass.states.get("sensor.tesla_last_charge_energy").state) == history[0]["energy"]
    assert float(hass.states.get("sensor.tesla_last_charge_cost").state) == history[0]["cost"]
    per_kwh = hass.states.get("sensor.tesla_last_charge_price_per_kwh")
    assert per_kwh.attributes["unit_of_measurement"].endswith("/kWh")
    if history[0]["energy"] > 0.05:
        assert float(per_kwh.state) == pytest.approx(history[0]["cost"] / history[0]["energy"], abs=0.001)


async def test_the_live_message_at_a_low_price_names_the_price_and_the_step(
    hass: HomeAssistant, notify: NotifyCalls, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """PLANREGLER.md, rules 5 and 18 (2.5.0b110): as the car's page and Forside say it."""
    planner = household.runtime_data
    steps = {"low_price_charging": True, "low_price_level": 2.0, "low_price_steps": [[1.9, 0]]}
    await planner.async_set_vehicle(TESLA, {"live_notification": True, **steps})
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)
    tesla = planner.vehicles[TESLA]
    assert tesla.decision.reason == "low_price" and tesla.low_step == (1.9, 80.0, 1.8)
    live = [c for c in notify.calls if c.get("data", {}).get("live_update")]
    assert live and live[-1]["message"] == "Low price: 1.80 DKK (limit 1.90 DKK). Charging to 80 %"
    assert live[-1]["data"]["progress_max"] == 80


async def test_a_level_reported_after_the_stop_is_not_a_second_done_message(
    hass: HomeAssistant, notify: NotifyCalls, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    await _switch(hass, "switch.tesla_notify_when_charged")
    await hass.services.async_call(
        "select", "select_option", {ATTR_ENTITY_ID: "select.tesla_mode", "option": "charge_now"}, blocking=True
    )
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)
    hass.states.async_set(SOC, "60")
    await settle(hass, freezer)
    hass.states.async_set(CHARGING, "off")
    await settle(hass, freezer)
    tesla = household.runtime_data.vehicles[TESLA]
    energy = tesla.session.energy

    # The car's cloud reports the last rise a minute after its charging sensor said it stopped.
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    hass.states.async_set(SOC, "61")
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))

    done = [c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_done_{TESLA}"]
    assert len(done) == 1
    assert not tesla.session.charging
    assert len(tesla.session.periods) == 1
    # The late rise is still counted.
    assert tesla.session.energy > energy


async def test_notification_actions_set_the_mode(
    hass: HomeAssistant, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    hass.bus.async_fire("mobile_app_notification_action", {"action": f"EV_PLANNER_CHARGE_NOW_{TESLA}"})
    await settle(hass, freezer)
    assert hass.states.get("select.tesla_mode").state == "charge_now"
    hass.bus.async_fire("mobile_app_notification_action", {"action": f"EV_PLANNER_FOLLOW_PLAN_{TESLA}"})
    await settle(hass, freezer)
    assert hass.states.get("select.tesla_mode").state == "smart"
    hass.bus.async_fire("mobile_app_notification_action", {"action": "SOMETHING_ELSE"})
    await settle(hass, freezer)
    assert hass.states.get("select.tesla_mode").state == "smart"


async def test_widgets_are_refreshed_when_a_status_changes(
    hass: HomeAssistant, notify: NotifyCalls, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    assert {"message": "update_widgets"} in notify.calls
    count = notify.calls.count({"message": "update_widgets"})

    # Another change soon after waits for the quiet period.
    hass.states.async_set(CABLE, "on")
    await settle(hass, freezer)
    assert notify.calls.count({"message": "update_widgets"}) == count
    await move(hass, freezer, dt_util.now() + timedelta(minutes=16))
    assert notify.calls.count({"message": "update_widgets"}) == count + 1


async def test_the_pause_message_goes_when_the_car_charges_again(
    hass: HomeAssistant, notify: NotifyCalls, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    tesla = household.runtime_data.vehicles[TESLA]
    clear = {"message": "clear_notification", "data": {"tag": f"evp_done_{TESLA}"}}
    await _switch(hass, "switch.tesla_notify_when_charged")
    await hass.services.async_call(
        "select", "select_option", {ATTR_ENTITY_ID: "select.tesla_mode", "option": "charge_now"}, blocking=True
    )
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)
    hass.states.async_set(SOC, "55")
    await settle(hass, freezer)

    # The car stops by itself: the message says so.
    hass.states.async_set(CHARGING, "off")
    await settle(hass, freezer)
    done = [c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_done_{TESLA}"]
    assert done and done[0]["message"].startswith("Paused at 55 % of 80 %")
    assert tesla.pause_notice is True
    assert clear not in notify.calls

    # Charging again: the message is no longer true, so it is removed.
    await hass.services.async_call(
        "select", "select_option", {ATTR_ENTITY_ID: "select.tesla_mode", "option": "charge_now"}, blocking=True
    )
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)
    assert clear in notify.calls
    assert tesla.pause_notice is False


async def test_quiet_hours_and_the_switch_hold_notifications_back(
    hass: HomeAssistant, household: MockConfigEntry, notify: NotifyCalls
) -> None:
    planner = household.runtime_data
    at = dt_util.now().replace(hour=23, minute=0)
    assert not planner.notifications_held(at)
    await planner.async_update_settings({"quiet_enabled": True, "quiet_from": "22:00", "quiet_to": "06:00"})
    assert planner.notifications_held(at)
    assert planner.notifications_held(at.replace(hour=5, minute=59))
    assert not planner.notifications_held(at.replace(hour=6, minute=0))
    assert not planner.notifications_held(at.replace(hour=21, minute=59))
    # The switch turns them all off, whatever the time.
    await planner.async_update_settings({"quiet_enabled": False})
    switch = next(
        state.entity_id for state in hass.states.async_all("switch") if state.entity_id.endswith("_notifications")
    )
    await _switch(hass, switch, on=False)
    assert planner.settings["notify_enabled"] is False
    notify.calls.clear()
    await planner.notifier.send(title="Test", message="Nothing", tag="t", icon="mdi:car")
    assert not notify.calls
    kinds = [event["kind"] for event in planner.events.items]
    assert "notification_held" in kinds
    await _switch(hass, switch, on=True)
    await planner.notifier.send(title="Test", message="Now", tag="t", icon="mdi:car")
    assert notify.calls


async def test_no_messages_about_a_car_that_is_away_when_that_is_turned_off(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    notify = NotifyCalls(hass)
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set("binary_sensor.tesla_home", "on")
    entry = entry_with(
        vehicle_sub(TESLA, "Tesla", tesla_data(home_entity="binary_sensor.tesla_home", charger=None)),
        options={"notify_services": ["notify.mobile_app_phone"]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    await household.async_set_vehicle(TESLA, {"live_notification": True, "notify_done": True})
    # At home: never muted, whatever the setting.
    assert household.notify_muted(tesla) is False
    await household.async_set_vehicle(TESLA, {"notify_away": False})
    assert household.notify_muted(tesla) is False

    # Away, charging on the road: nothing is sent.
    hass.states.async_set("binary_sensor.tesla_home", "off")
    await settle(hass, freezer)
    assert household.notify_muted(tesla) is True
    before = len(notify.calls)
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)
    hass.states.async_set(CHARGING, "off")
    await settle(hass, freezer)
    assert [c for c in notify.calls[before:] if c.get("message") != "clear_notification"] == []

    # Turned on again (as a car a household had before 2.5.0b112 keeps it): away is not muted.
    await household.async_set_vehicle(TESLA, {"notify_away": True})
    assert household.notify_muted(tesla) is False

    # A tester, 2/12 (2.5.1b5): it charges at home with the live notification, then is out on the road while it charges.
    # The live notification is taken away, not left at the level it had when it left.
    await household.async_set_vehicle(TESLA, {"notify_away": False})
    hass.states.async_set("binary_sensor.tesla_home", "on")
    await settle(hass, freezer)
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)
    assert tesla.live_active is True
    before = len(notify.calls)
    hass.states.async_set("binary_sensor.tesla_home", "off")
    await settle(hass, freezer)
    assert household.notify_muted(tesla) is True
    assert {"message": "clear_notification", "data": {"tag": f"evp_live_{TESLA}"}} in notify.calls[before:]
    assert tesla.live_active is False
    # Its level rises on the road: nothing more is sent.
    hass.states.async_set(SOC, "70")
    await move(hass, freezer, dt_util.now() + timedelta(minutes=10))
    assert [c for c in notify.calls[before:] if c.get("data", {}).get("live_update")] == []


async def test_the_live_message_only_at_home_when_the_live_card_says_so(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """The owner, 12/12: live while it charges at home, not on the road; the other messages away still come."""
    notify = NotifyCalls(hass)
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set("binary_sensor.tesla_home", "off")
    entry = entry_with(
        vehicle_sub(TESLA, "Tesla", tesla_data(home_entity="binary_sensor.tesla_home", charger=None)),
        options={"notify_services": ["notify.mobile_app_phone"]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    await household.async_set_vehicle(TESLA, {"live_notification": True, "notify_done": True, "notify_away": True})
    await household.async_update_settings({"messages": {"live": {"away": False}}})
    await settle(hass, freezer)

    # Away, charging on the road: no live message; the other messages away are not muted.
    assert household.notify_muted(tesla) is False
    before = len(notify.calls)
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)
    assert tesla.live_active is False
    assert [c for c in notify.calls[before:] if c.get("data", {}).get("live_update")] == []
    hass.states.async_set(CHARGING, "off")
    await settle(hass, freezer)

    # At home: the live message as before.
    hass.states.async_set("binary_sensor.tesla_home", "on")
    await settle(hass, freezer)
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)
    assert tesla.live_active is True

    # The Live card's "also away" on (as it is unless turned off): away, the live message comes again.
    hass.states.async_set(CHARGING, "off")
    await settle(hass, freezer)
    await household.async_update_settings({"messages": {"live": {"away": True}}})
    hass.states.async_set("binary_sensor.tesla_home", "off")
    await settle(hass, freezer)
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)
    assert tesla.live_active is True


async def test_a_message_says_where_the_car_is_plugged_in_and_when_it_charges(
    hass: HomeAssistant, notify: NotifyCalls, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """A tester: plugged in, the phone says which charger, when it is to be ready and when it charges."""
    planner = household.runtime_data
    # Off for a new car since 2.5.0b112: turned on, as a household that had it keeps it.
    planner.vehicles[TESLA].settings["notify_plug"] = True
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    notify.calls.clear()
    hass.states.async_set(CABLE, "on")
    await settle(hass, freezer)
    tag = f"evp_plug_{TESLA}"
    # Not at once: the car and the charger find each other, and the plan is made, first.
    assert not [c for c in notify.calls if c.get("data", {}).get("tag") == tag]
    await move(hass, freezer, dt_util.now() + timedelta(minutes=2))
    sent = [c for c in notify.calls if c.get("data", {}).get("tag") == tag]
    assert len(sent) == 1
    assert sent[0]["title"] == "Tesla · Carport"
    assert sent[0]["message"].startswith("Week plan \u2013 ") and "80 %" in sent[0]["message"]
    assert "Charges" in sent[0]["message"] or "prices come" in sent[0]["message"]
    # Once a plug-in.
    await move(hass, freezer, dt_util.now() + timedelta(minutes=5))
    assert len([c for c in notify.calls if c.get("data", {}).get("tag") == tag]) == 1
    # Turned off for the car: no message the next time.
    await planner.async_set_vehicle(TESLA, {"notify_plug": False})
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    hass.states.async_set(CABLE, "on")
    await move(hass, freezer, dt_util.now() + timedelta(minutes=2))
    assert len([c for c in notify.calls if c.get("data", {}).get("tag") == tag]) == 1


def test_an_amount_in_kroner_ends_a_sentence_with_one_full_stop() -> None:
    """«3,26 kr.» at the end of a sentence: «kr.», not «kr..»."""
    from custom_components.ev_household_planner.household import Household

    danish = SimpleNamespace(_danish=True)
    text = Household._text(danish, "done", soc="80", energy="1,5", cost="3,26 kr.")
    assert text == "Ladet til 80 %: 1,5 kWh for 3,26 kr."


async def test_no_pause_message_when_the_household_paused_the_car_itself(
    hass: HomeAssistant, notify: NotifyCalls, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Paused with the mode (the panel, the entity): they know, so «Paused at …» is not sent."""
    await _switch(hass, "switch.tesla_notify_when_charged")
    await hass.services.async_call(
        "select", "select_option", {ATTR_ENTITY_ID: "select.tesla_mode", "option": "charge_now"}, blocking=True
    )
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)
    hass.states.async_set(SOC, "55")
    await settle(hass, freezer)
    await hass.services.async_call(
        "select", "select_option", {ATTR_ENTITY_ID: "select.tesla_mode", "option": "pause"}, blocking=True
    )
    hass.states.async_set(CHARGING, "off")
    await settle(hass, freezer)
    assert not [c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_done_{TESLA}"]


async def test_the_message_centre_holds_a_kind_back_or_lets_it_through_and_sums_up_the_night(
    hass: HomeAssistant, household: MockConfigEntry, notify: NotifyCalls
) -> None:
    """A kind can be off, go through the quiet hours, or wait for them to end in one message."""
    planner = household.runtime_data
    await planner.async_update_settings(
        {
            "quiet_enabled": True,
            "quiet_from": "00:00",
            "quiet_to": "23:59",
            "messages": {"short": {"through": False}, "receipt": {"on": False}, "plug": {"through": True}},
        }
    )
    notify.calls.clear()
    await planner.notifier.send(title="Tesla", message="Not quite", tag=f"evp_short_{TESLA}", icon="mdi:car")
    await planner.notifier.send(title="Tesla", message="Ready", tag=f"evp_receipt_{TESLA}", icon="mdi:car")
    await planner.notifier.send(title="Tesla", message="Plugged in", tag=f"evp_plug_{TESLA}", icon="mdi:car")
    # Only the one that goes through the quiet hours is sent; the held one waits, the one that is off is gone.
    assert [call["message"] for call in notify.calls] == ["Plugged in"]
    assert planner.notifier.waiting == [("Tesla", "Not quite")]
    # The quiet hours end: one message with what was held back.
    await planner.async_update_settings({"quiet_enabled": False})
    await planner.notifier.async_flush("EV Planner", "While you slept:")
    assert notify.calls[-1]["message"] == "While you slept:\nTesla: Not quite"
    assert planner.notifier.waiting == []


async def test_what_is_for_tonight_is_not_kept_for_the_morning(
    hass: HomeAssistant, household: MockConfigEntry, notify: NotifyCalls
) -> None:
    """2.5.2b42 (PLANREGLER, rule 0): "Sæt bilen i laderen i aften" held in the quiet hours is old news by the
    morning: dropped, not put in "Mens du sov". What happened in the night is still told."""
    planner = household.runtime_data
    await planner.async_update_settings({"quiet_enabled": True, "quiet_from": "00:00", "quiet_to": "23:59"})
    notify.calls.clear()
    for tag in (f"evp_reminder_{TESLA}", f"evp_evening_{TESLA}", "evp_summary_evening", "ev_household_planner_insight"):
        await planner.notifier.send(title="Tesla", message="Plug in tonight", tag=tag, icon="mdi:car")
    await planner.notifier.send(title="Tesla", message="Charged", tag=f"evp_done_{TESLA}", icon="mdi:car")
    assert not notify.calls
    assert planner.notifier.waiting == [("Tesla", "Charged")]


async def test_only_a_car_to_put_in_the_charger_tonight(
    hass: HomeAssistant, household: MockConfigEntry, notify: NotifyCalls
) -> None:
    """2.5.2b42 (PLANREGLER, rules 0 and 7): one answer for the reminder, the evening and "I aften". Below
    "remind below" (with the reminder on), or the week plan cannot reach its target before the car next leaves
    without tonight. Not a car with what it aims for (the owner's evening, 28/12: "bør i laderen" at 100 %), not one
    plugged in, not one whose charger a guest has tonight; nothing to do, no lines."""
    planner = household.runtime_data
    tesla = planner.vehicles[TESLA]
    now = dt_util.now()
    set_tesla(hass, soc=100, cable=False)
    await hass.async_block_till_done()
    tesla.week_target, tesla.week_deadline = 100.0, now + timedelta(hours=9)
    assert not planner.plug_needed(tesla, now)
    assert planner.curated_evening_lines(now) == []
    set_tesla(hass, soc=81, cable=False)
    await hass.async_block_till_done()
    assert planner.plug_needed(tesla, now)
    assert planner.curated_evening_lines(now) == [f"Tesla: {planner._evening_text(tesla)}"]
    # Its departure is further off than tomorrow, and the week plan charges it another night: another evening will do.
    tesla.week_deadline = now + timedelta(hours=40)
    later = now + timedelta(hours=30)
    planner.insight.week = {
        "cars": {TESLA: {"charges": [{"start": later.isoformat(), "end": (later + timedelta(hours=3)).isoformat()}]}}
    }
    assert not planner.plug_needed(tesla, now)
    # The week plan lays its charge tonight (the review of 2.5.2b42): the night is lost if it is not plugged in, so
    # the evening asks, as the morning's "remember tonight" does.
    tonight = now + timedelta(hours=5)
    planner.insight.week = {
        "cars": {
            TESLA: {"charges": [{"start": tonight.isoformat(), "end": (tonight + timedelta(hours=3)).isoformat()}]}
        }
    }
    assert planner.plug_needed(tesla, now)
    assert planner.curated_tomorrow_lines(now) and planner.curated_evening_lines(now)
    planner.insight.week = {}
    # Below "remind below", with the reminder on: always.
    tesla.settings.update({"reminder": True, "reminder_soc": 90})
    assert planner.plug_needed(tesla, now)
    tesla.settings["reminder"] = False
    assert not planner.plug_needed(tesla, now)
    # A guest charges at its charger tonight: it is not asked to go in there, and the evening names the guest.
    tesla.week_deadline = now + timedelta(hours=9)
    charger = planner.chargers[tesla.charger_id]
    guest = type(planner.guest)
    with (
        patch.object(guest, "charger", new_callable=PropertyMock, return_value=charger),
        patch.object(guest, "plan_start", new_callable=PropertyMock, return_value=now + timedelta(hours=3)),
        patch.object(guest, "plan_end", new_callable=PropertyMock, return_value=now + timedelta(hours=5)),
        patch.object(planner.guest, "status", return_value="planned"),
    ):
        assert not planner.plug_needed(tesla, now)
        assert planner._guest_tonight(now) is not None and charger.name in planner._guest_tonight(now)
    # Plugged in: nothing to ask.
    set_tesla(hass, soc=81, cable=True)
    await hass.async_block_till_done()
    assert not planner.plug_needed(tesla, now)


async def test_the_evening_status_goes_at_its_time_also_when_the_car_is_plugged_in(
    hass: HomeAssistant, household: MockConfigEntry, notify: NotifyCalls
) -> None:
    planner = household.runtime_data
    # Off for a new household since 2.5.0b112: turned on.
    tesla = planner.vehicles[TESLA]
    set_tesla(hass, soc=54, cable=True)
    await hass.async_block_till_done()
    evening = dt_util.now().replace(hour=21, minute=35, second=0, microsecond=0)
    # Plugged in, nothing to do for it tonight: no message (2.5.2b42).
    await planner.async_update_settings({"messages": {"evening": {"on": True, "at": "21:30", "live": True}}})
    notify.calls.clear()
    await planner._async_evening(evening)
    assert not [c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_evening_{TESLA}"]
    # Asked for the cars that are plugged in: it comes, as before.
    planner._evening_sent = None
    await planner.async_update_settings(
        {"messages": {"evening": {"on": True, "at": "21:30", "live": True, "plugged": "in"}}}
    )
    await planner._async_evening(evening)
    sent = [c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_evening_{TESLA}"]
    assert sent and sent[0]["message"].startswith("54 % · plugged in")
    assert sent[0]["data"]["progress"] == 54
    # Once an evening.
    await planner._async_evening(evening.replace(minute=40))
    assert len([c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_evening_{TESLA}"]) == 1
    assert tesla.connected is True
    # A restart soon after: the day it went out is kept, so it does not go out again.
    stored = planner.stored_data()
    assert stored["evening_sent"] == evening.date().isoformat()
    planner._evening_sent = None
    with patch.object(planner._store, "async_load", AsyncMock(return_value=stored)):
        await planner._async_load()
    await planner._async_evening(evening.replace(minute=50))
    assert len([c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_evening_{TESLA}"]) == 1


async def test_the_evening_status_follows_the_week_plan(
    hass: HomeAssistant, household: MockConfigEntry, notify: NotifyCalls
) -> None:
    planner = household.runtime_data
    tesla = planner.vehicles[TESLA]
    set_tesla(hass, soc=54, cable=False)
    await hass.async_block_till_done()
    # Steered by the week plan and charged before it next leaves: it should be plugged in tonight.
    tesla.week_target, tesla.week_deadline = 80.0, dt_util.now() + timedelta(hours=9)
    assert planner._evening_text(tesla).endswith("should be plugged in tonight")
    # Not charged before it leaves: when its next charge is, or that it needs none this week.
    tesla.week_deadline = None
    start = dt_util.now().replace(minute=0, second=0, microsecond=0) + timedelta(days=2)
    planner.insight.week = {
        "cars": {TESLA: {"charges": [{"start": start.isoformat(), "end": (start + timedelta(hours=3)).isoformat()}]}}
    }
    assert "next charge" in planner._evening_text(tesla) and planner._time(start) in planner._evening_text(tesla)
    planner.insight.week = {
        "cars": {TESLA: {"charges": [{"start": "odd", "end": (start + timedelta(hours=3)).isoformat()}]}}
    }
    assert planner._evening_text(tesla).endswith("next charge ")
    planner.insight.week = {}
    assert planner._evening_text(tesla).endswith("no charge needed this week")


async def test_a_car_with_enough_is_said_to_have_enough_not_to_be_ready(
    hass: HomeAssistant, household: MockConfigEntry, notify: NotifyCalls
) -> None:
    """The owner, 29/11: "20 % · sidder i · fuld · klar kl. 07.00" read as a charge by 07.00, and none came. Plugged in
    with what it aims for, the evening says "enough for" its departure, and the plug message "has enough" (2.5.0b115)."""
    planner = household.runtime_data
    tesla = planner.vehicles[TESLA]
    set_tesla(hass, soc=100, cable=True)
    await hass.async_block_till_done()
    tesla.deadline = dt_util.now() + timedelta(hours=11)
    assert tesla.current_soc is not None and tesla.current_soc >= tesla.target - 0.5
    text = planner._evening_text(tesla)
    assert text.endswith(f" · enough for {planner._time(tesla.deadline)}"), text
    assert "ready" not in text and "full" not in text
    assert planner._text("plug_full") == "Has enough, no charge before then."


async def test_a_stop_between_two_of_the_week_plans_periods_sends_nothing(household: MockConfigEntry) -> None:
    """PLANREGLER.md, rule 7 (2.5.0b100): Insight steers: one message when plugged in, one when charged."""
    notice = household.runtime_data.stop_notice
    # The plan goes on later: said without Insight (as before), not when Insight steers.
    assert notice(False, True, False, False) == "paused_until"
    assert notice(False, True, False, True) is None
    # Charged, and a stop the plan does not go on after: said, with or without Insight.
    assert notice(True, True, False, True) == "done"
    assert notice(False, False, False, True) == "paused"
    assert notice(False, False, False, False) == "paused"
    # Paused by someone in the panel: they know.
    assert notice(False, True, True, False) is None


async def test_a_charge_away_asks_its_price_and_takes_it_from_the_answer(
    hass: HomeAssistant, notify: NotifyCalls, household: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Kontering (2.5.2b8): after a charge away the message asks what it cost, with a field to write it in (iPhone)
    and "Free". The answer is the charge's price; Android's "REPLY" goes to the one car waiting for one."""
    home = household.runtime_data
    tesla = home.vehicles[TESLA]
    start = dt_util.now() - timedelta(hours=2)

    def away(entry_id: str) -> dict:
        entry = {
            "id": entry_id,
            "start": start.isoformat(),
            "end": (start + timedelta(minutes=40)).isoformat(),
            "energy": 32.0,
            "cost": None,
            "start_soc": 27,
            "end_soc": 70,
            "elsewhere": True,
            "place": "Clever Kolding",
            "kind": None,
        }
        tesla.history.insert(0, entry)
        return entry

    first = away("a")
    await home._async_notify_outside(tesla, first)
    sent = [c for c in notify.calls if c.get("data", {}).get("tag") == f"evp_outside_{TESLA}"]
    assert len(sent) == 1
    assert "+32 kWh (27 → 70 %) · Clever Kolding" in sent[0]["message"]
    actions = sent[0]["data"]["actions"]
    assert actions[0]["action"] == f"EV_PLANNER_OUTSIDE_{TESLA}" and actions[0]["behavior"] == "textInput"
    assert actions[1]["action"] == f"EV_PLANNER_OUTFREE_{TESLA}"

    hass.bus.async_fire(
        "mobile_app_notification_action", {"action": f"EV_PLANNER_OUTSIDE_{TESLA}", "reply_text": "189,50 kr"}
    )
    await hass.async_block_till_done()
    assert first["cost"] == 189.5 and first["kind"] == "paid"
    assert tesla.month(start)["out_cost"] == pytest.approx(189.5)

    second = away("b")
    hass.bus.async_fire("mobile_app_notification_action", {"action": f"EV_PLANNER_OUTFREE_{TESLA}"})
    await hass.async_block_till_done()
    assert second["cost"] == 0 and second["kind"] == "free"

    third = away("c")
    hass.bus.async_fire("mobile_app_notification_action", {"action": "REPLY", "reply_text": "120"})
    await hass.async_block_till_done()
    assert third["cost"] == 120.0
    assert first["cost"] == 189.5  # the newest without a price, not an earlier one


async def test_the_icon_as_each_phone_shows_it(hass: HomeAssistant) -> None:
    """2.5.2b42: an iPhone shows the glyph in the message's colour as its icon only without "group"; Android keeps
    the glyph in the bar, the colour and the group. A phone not known is sent as an iPhone."""
    MockConfigEntry(domain="mobile_app", data={"device_name": "Pixel 9", "os_name": "Android"}).add_to_hass(hass)
    MockConfigEntry(domain="mobile_app", data={"device_name": "Dinner iPhone 17", "os_name": "iOS"}).add_to_hass(hass)
    ios = icon_data(hass, "mobile_app_dinner_iphone_17", "mdi:battery-40", COLOR_WARN)
    assert ios == {"notification_icon": "mdi:battery-40", "notification_icon_color": COLOR_WARN}
    android = icon_data(hass, "notify.mobile_app_pixel_9", "mdi:battery-40", COLOR_WARN)
    assert android["group"] == "ev-planner" and android["color"] == COLOR_WARN
    assert icon_data(hass, "mobile_app_someone", "mdi:x", COLOR_WARN) == ios | {"notification_icon": "mdi:x"}
    assert battery_icon(54) == "mdi:battery-50" and battery_icon(54, charging=True) == "mdi:battery-charging-50"
    assert battery_icon(4) == "mdi:battery-alert-variant-outline" and battery_icon(80, full=True) == "mdi:battery-check"
