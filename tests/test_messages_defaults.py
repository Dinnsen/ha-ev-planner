"""Fewer messages for a new household, and learning on for everyone (2.5.0b112, the owner's decisions of 28/11).

A new household starts with "plugged in", the receipt, the messages while the car is away and the evening status
off, and Insight learning (not steering). A household from before keeps exactly the messages it had: the old defaults
are written into its settings once, at the first start of this version. A car added later gets the new defaults.
Learning is switched on once; a household that turns it off keeps it off. Steering is never switched on by it.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.const import STORAGE_KEY

from .conftest import MERCEDES, NIGHT, TESLA, SwitchCalls, set_prices, set_tesla, settle

MESSAGES = ("notify_plug", "notify_receipt", "notify_away")
# As 2.5.0b110 stored a household: settings of its own, and each car's settings without the message switches (they
# were the defaults, on), no message centre choice for the evening status (the default, on) and learning off.
SETTINGS_110 = {
    "language": "da",
    "calendars": [],
    "weekplan_on": True,
    "afternoon_added": True,
    "insight_steps": 11,
    "insight": False,
    "insight_use": True,
    "insight_notify": True,
    "messages_by": "insight",
    "messages": {"short": {"through": False}},
}
CAR_110 = {"settings": {"mode": "smart", "target_soc": 80.0, "ready_by": "07:00"}, "history": [], "late_target": None}


def _file(key: str, data: dict[str, Any]) -> dict[str, Any]:
    return {"version": 1, "minor_version": 1, "key": key, "data": data}


async def _start(hass: HomeAssistant, now: datetime, entry: MockConfigEntry, freezer: FrozenDateTimeFactory) -> Any:
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    return entry.runtime_data


async def _saved(hass: HomeAssistant, household: Any, hass_storage: dict[str, Any], key: str) -> dict[str, Any]:
    # Written now: the household's own save waits a second, and the test clock does not move by itself.
    await household._store.async_save(household._data_to_store())
    await hass.async_block_till_done()
    data: dict[str, Any] = hass_storage[key]["data"]
    return data


async def test_a_new_household_has_fewer_messages_and_learns(
    hass: HomeAssistant,
    now: datetime,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    hass_storage: dict[str, Any],
) -> None:
    household = await _start(hass, now, mock_config_entry, freezer)
    for car in (TESLA, MERCEDES):
        assert {key: household.vehicles[car].settings[key] for key in MESSAGES} == dict.fromkeys(MESSAGES, False)
        # Off as before: "charged", the live message and the reminder.
        settings = household.vehicles[car].settings
        assert not settings["notify_done"] and not settings["live_notification"] and not settings["reminder"]
    assert household.evening_rule()["on"] is False
    # The household's switch for all messages stays on: problems still come.
    assert household.settings["notify_enabled"] is True
    assert household.settings["insight_notify"] is False
    # Learning, not steering.
    assert household.settings["insight"] is True and household.insight.enabled
    assert household.settings["insight_use"] is False
    assert all(vehicle.week_target is None for vehicle in household.vehicles.values())
    key = STORAGE_KEY.format(entry_id=mock_config_entry.entry_id)
    stored = await _saved(hass, household, hass_storage, key)
    assert stored["settings"]["learning_on"] is True and stored["settings"]["messages_defaults_kept"] is True


async def test_a_household_from_before_keeps_its_messages_and_a_car_added_later_gets_the_new_defaults(
    hass: HomeAssistant,
    now: datetime,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    hass_storage: dict[str, Any],
) -> None:
    key = STORAGE_KEY.format(entry_id=mock_config_entry.entry_id)
    # The Mercedes is in the setup but has nothing stored: it was added after the household's last start.
    hass_storage[key] = _file(key, {"settings": SETTINGS_110, "vehicles": {TESLA: CAR_110}, "curator": {}})
    household = await _start(hass, now, mock_config_entry, freezer)
    tesla, mercedes = household.vehicles[TESLA].settings, household.vehicles[MERCEDES].settings
    assert {key: tesla[key] for key in MESSAGES} == dict.fromkeys(MESSAGES, True), "kept as it had them"
    assert {key: mercedes[key] for key in MESSAGES} == dict.fromkeys(MESSAGES, False), "a car added later"
    assert household.evening_rule()["on"] is True
    # The message centre's other choices are kept.
    assert household.settings["messages"]["short"] == {"through": False}
    # Learning is on; nothing it did not do before: no steering, no evening message, the household's own messages.
    assert household.settings["insight"] is True
    assert household.settings["insight_use"] is False
    assert household.settings["insight_notify"] is False
    assert household.settings["messages_by"] == "self"
    assert not household.curator.active
    assert all(vehicle.week_target is None for vehicle in household.vehicles.values())
    stored = await _saved(hass, household, hass_storage, key)
    assert {key: stored["vehicles"][TESLA]["settings"][key] for key in MESSAGES} == dict.fromkeys(MESSAGES, True)
    assert stored["settings"]["messages"]["evening"] == {"on": True}
    assert stored["settings"]["messages_defaults_kept"] is True and stored["settings"]["learning_on"] is True

    # Once only: a car's own choice and learning turned off stay as the household set them after a restart.
    await household.async_set_vehicle(TESLA, {"notify_receipt": False})
    await household.async_update_settings({"insight": False, "messages": {"evening": {"on": False}}})
    # Written now: the household's own save waits a second, and the test clock does not move by itself.
    await household._store.async_save(household._data_to_store())
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    again = mock_config_entry.runtime_data
    assert again.vehicles[TESLA].settings["notify_receipt"] is False
    assert again.vehicles[TESLA].settings["notify_plug"] is True
    assert again.vehicles[MERCEDES].settings["notify_plug"] is False
    assert again.evening_rule()["on"] is False
    assert again.settings["insight"] is False


async def test_a_household_with_learning_and_steering_keeps_them(
    hass: HomeAssistant,
    now: datetime,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    hass_storage: dict[str, Any],
) -> None:
    key = STORAGE_KEY.format(entry_id=mock_config_entry.entry_id)
    settings = {**SETTINGS_110, "insight": True, "insight_use": True}
    hass_storage[key] = _file(key, {"settings": settings, "vehicles": {TESLA: CAR_110, MERCEDES: CAR_110}})
    household = await _start(hass, now, mock_config_entry, freezer)
    assert household.settings["insight"] is True
    assert household.settings["insight_use"] is True
    assert household.settings["insight_notify"] is True
    assert household.settings["messages_by"] == "insight"
