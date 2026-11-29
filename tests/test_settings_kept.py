"""No user's settings or plans are lost (PLANREGLER.md, rule 0; 2.5.0b82).

A household's stored settings, as a real one had them in 2.5.0b81 (every household and car setting, with the
week's targets, fixed days, a one-off departure and a weekday schedule), come through a new version unchanged:
not one key or value goes. And Insight turned on and off again leaves each car's plan as it was.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.const import DOMAIN, STORAGE_KEY
from custom_components.ev_household_planner.websocket import vehicle_state

from .conftest import MERCEDES, NIGHT, TESLA, SwitchCalls, set_prices, set_tesla, settle

HOUSEHOLD = {
    "language": "da",
    "house": "angle",
    "calendars": ["calendar.family"],
    "notify_enabled": True,
    "quiet_enabled": True,
    "quiet_from": "22:00",
    "quiet_to": "06:00",
    "quiet_after": "digest",
    "insight_steps": 11,
    "afternoon_added": True,
    "weekplan_on": True,
    "insight": False,
    "insight_use": True,
    "insight_window": True,
    "insight_from": "20:00",
    "insight_to": "07:00",
    "insight_style": 3,
    "insight_notify": True,
    "insight_notify_at": "19:30",
    "price_add": 0.0,
    "update_widgets": True,
    "places": {"home": {"supply_share": "queue"}},
}
TESLA_SETTINGS = {
    "mode": "smart",
    "target_soc": 50.0,
    "min_soc": 20.0,
    "ready_by": "07:00",
    "use_ready_by": True,
    "schedule": {"mon": "default", "tue": "default", "wed": "default", "sat": "none", "sun": "none", "fri": "default"},
    "day_targets": {"wed": 100.0},
    "day_fixed": ["wed"],
    "day_once": {"2026-10-20": {"time": "07:00", "target": None}},
    "day_climate": {"wed": 21.0},
    "price_ceiling_enabled": True,
    "price_ceiling": 1.4,
    "price_ceiling_relative": True,
    "price_ceiling_above": 10.0,
    "low_price_charging": True,
    "low_price_level": 0.3,
    "full_charge": True,
    "full_level": 100.0,
    "full_days": 7,
    "join_period": True,
    "charge_amount": "cheapest",
    "body": "sedan",
    "paint": "white",
    "spot": "left",
}
MERCEDES_SETTINGS = {
    "mode": "smart",
    "target_soc": 32.0,
    "min_soc": 20.0,
    "schedule": {"tue": "07:30", "wed": "07:30", "thu": "07:30", "mon": "none", "fri": "none", "sat": "none"},
    "day_targets": {"tue": 41.0, "wed": 100.0, "thu": 100.0},
    "day_fixed": [],
    "calendar_keyword": "Eqb",
    "body": "suv",
    "paint": "black",
}


def _contains(found: dict[str, Any], kept: dict[str, Any]) -> list[str]:
    return [key for key, value in kept.items() if found.get(key) != value]


# 2.5.0b112 (the owner's decision, 28/11): learning is switched on once for every household. Where it was off, only
# learning comes on: steering, Insight's evening message and who chooses the messages stay as they worked (off).
LEARNING_ON = {"insight": True, "insight_use": False, "insight_notify": False}
KEPT = {key: value for key, value in HOUSEHOLD.items() if key not in LEARNING_ON}


async def test_every_setting_is_kept(
    hass: HomeAssistant,
    now: datetime,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    hass_storage: dict[str, Any],
) -> None:
    key = STORAGE_KEY.format(entry_id=mock_config_entry.entry_id)
    hass_storage[key] = {
        "version": 1,
        "minor_version": 1,
        "key": key,
        "data": {
            "settings": HOUSEHOLD,
            "vehicles": {TESLA: {"settings": TESLA_SETTINGS}, MERCEDES: {"settings": MERCEDES_SETTINGS}},
        },
    }
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = mock_config_entry.runtime_data
    assert _contains(household.settings, KEPT) == []
    assert _contains(household.settings, LEARNING_ON) == []
    assert _contains(household.vehicles[TESLA].settings, TESLA_SETTINGS) == []
    assert _contains(household.vehicles[MERCEDES].settings, MERCEDES_SETTINGS) == []
    # Saved again: still there.
    # Written now: the household's own save waits a second, and the test clock does not move by itself.
    await household._store.async_save(household._data_to_store())
    await hass.async_block_till_done()
    stored = hass_storage[key]["data"]
    assert _contains(stored["settings"], KEPT) == []
    assert _contains(stored["settings"], LEARNING_ON) == []
    assert _contains(stored["vehicles"][TESLA]["settings"], TESLA_SETTINGS) == []
    assert _contains(stored["vehicles"][MERCEDES]["settings"], MERCEDES_SETTINGS) == []
    assert DOMAIN in key


async def test_insight_on_and_off_again_leaves_the_plans(
    hass: HomeAssistant,
    now: datetime,
    init_integration: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
) -> None:
    household = init_integration.runtime_data

    def plans() -> dict[str, Any]:
        out = {}
        for vehicle_id in (TESLA, MERCEDES):
            state = vehicle_state(household, household.vehicles[vehicle_id])
            plan = state.get("plan") or {}
            out[vehicle_id] = (state.get("target"), str(state.get("deadline")), str(plan.get("segments")))
        return out

    before = plans()
    car_settings = {vid: dict(household.vehicles[vid].settings) for vid in (TESLA, MERCEDES)}
    # Steering too (a new household has it off since 2.5.0b111): Insight on and off again leaves the plans.
    await household.async_update_settings({"insight": True, "insight_use": True})
    await settle(hass, freezer)
    await household.async_update_settings({"insight": False})
    await settle(hass, freezer)
    assert plans() == before
    assert {vid: household.vehicles[vid].settings for vid in (TESLA, MERCEDES)} == car_settings
