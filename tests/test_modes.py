"""The panel's mode a person lands on when they chose none (2.5.0b111, the owner's decision).

A new household and one from 2.3.x (stable, no choice of pages) land on Classic, simple and manual, with Insight off.
A household that ran a 2.4/2.5 beta, where the newer pages were what one had without choosing, keeps Futuristic.
It is decided once, from the file the earlier version left, and kept with the household; no setting is changed.
"""

from __future__ import annotations

from datetime import datetime
import json
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.const import PANEL_MODE_FUTURISTIC, PANEL_MODE_SIMPLE, STORAGE_KEY
from custom_components.ev_household_planner.household import mode_default_of
from custom_components.ev_household_planner.websocket import panel_state

from .conftest import MERCEDES, NIGHT, TESLA, SwitchCalls, set_prices, set_tesla, settle

# As 2.3.0 stored a household: its five settings, and each car without anything 2.4 added.
SETTINGS_23 = {"bill_price": 2.5, "payment_text": "MobilePay", "language": "da", "house": "angle", "houses": {}}
CAR_23 = {"settings": {"mode": "smart", "target_soc": 70.0, "ready_by": "07:00"}, "history": [], "plan": None}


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


def test_the_signal_from_what_was_stored() -> None:
    # Nothing stored: a new household.
    assert mode_default_of(None) == PANEL_MODE_SIMPLE
    # 2.3.x: the five settings and the file's own keys.
    assert mode_default_of({"settings": SETTINGS_23, "vehicles": {TESLA: CAR_23}, "layout": {}}) == PANEL_MODE_SIMPLE
    # 2.4.0b1-b8 stored each car's "late_target"; 2.4.0b9 and on more settings; 2.5 keys of their own in the file.
    assert mode_default_of({"settings": SETTINGS_23, "vehicles": {TESLA: {**CAR_23, "late_target": None}}}) == (
        PANEL_MODE_FUTURISTIC
    )
    assert mode_default_of({"settings": {**SETTINGS_23, "calendars": []}}) == PANEL_MODE_FUTURISTIC
    assert mode_default_of({"settings": SETTINGS_23, "curator": {}}) == PANEL_MODE_FUTURISTIC
    assert (
        mode_default_of({"settings": {**SETTINGS_23, "insight": False, "insight_use": True}}) == PANEL_MODE_FUTURISTIC
    )
    # Once decided it is what the file says, whatever else this version has written to it since.
    assert (
        mode_default_of({"settings": {**SETTINGS_23, "insight": False}, "mode_default": PANEL_MODE_SIMPLE})
        == PANEL_MODE_SIMPLE
    )
    assert mode_default_of({"settings": SETTINGS_23, "mode_default": PANEL_MODE_FUTURISTIC}) == PANEL_MODE_FUTURISTIC
    # A value it does not know is decided again.
    assert mode_default_of({"settings": SETTINGS_23, "mode_default": "odd"}) == PANEL_MODE_SIMPLE


async def test_a_new_household_lands_on_classic_without_insight(
    hass: HomeAssistant,
    now: datetime,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    hass_storage: dict[str, Any],
) -> None:
    key = STORAGE_KEY.format(entry_id=mock_config_entry.entry_id)
    assert key not in hass_storage
    household = await _start(hass, now, mock_config_entry, freezer)
    assert household.mode_default == PANEL_MODE_SIMPLE
    state = json.loads(json.dumps(panel_state(hass, household)))
    assert state["mode_default"] == PANEL_MODE_SIMPLE
    # A new household learns from the start (2.5.0b112), and the week plan does not steer: nothing of Insight is
    # shown in Classic until steering is switched on.
    assert state["settings"]["insight"] is True
    assert state["settings"]["insight_use"] is False
    assert all(vehicle.week_target is None for vehicle in household.vehicles.values())
    # Kept with the household: what this version writes (all of today's settings) does not make it a beta's.
    stored = await _saved(hass, household, hass_storage, key)
    assert stored["mode_default"] == PANEL_MODE_SIMPLE
    assert stored["settings"]["insight_use"] is False
    # Switched on by the household, it stays on: decided once, never again.
    await household.async_update_settings({"insight": True, "insight_use": True})
    assert await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.runtime_data.mode_default == PANEL_MODE_SIMPLE
    assert mock_config_entry.runtime_data.settings["insight_use"] is True


async def test_a_household_from_2_3_lands_on_classic_and_keeps_its_settings(
    hass: HomeAssistant,
    now: datetime,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    hass_storage: dict[str, Any],
) -> None:
    key = STORAGE_KEY.format(entry_id=mock_config_entry.entry_id)
    hass_storage[key] = _file(key, {"settings": SETTINGS_23, "vehicles": {TESLA: CAR_23, MERCEDES: CAR_23}})
    household = await _start(hass, now, mock_config_entry, freezer)
    assert household.mode_default == PANEL_MODE_SIMPLE
    # Insight did not exist in 2.3: learning comes on (2.5.0b112), and the week plan does not steer (the switch-on of
    # 2.5.0b35 for a household without "weekplan_on" is not for it).
    assert household.settings["insight"] is True
    assert household.settings["insight_use"] is False
    assert panel_state(hass, household)["mode_default"] == PANEL_MODE_SIMPLE
    # Nothing the household set is changed.
    assert {k: household.settings[k] for k in SETTINGS_23} == SETTINGS_23
    for car in (TESLA, MERCEDES):
        assert {k: household.vehicles[car].settings.get(k) for k in CAR_23["settings"]} == CAR_23["settings"]
    stored = await _saved(hass, household, hass_storage, key)
    assert stored["mode_default"] == PANEL_MODE_SIMPLE
    # The next start reads the decision, not the file this version wrote.
    assert await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.runtime_data.mode_default == PANEL_MODE_SIMPLE


async def test_a_household_from_a_beta_keeps_futuristic_and_its_insight(
    hass: HomeAssistant,
    now: datetime,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    hass_storage: dict[str, Any],
) -> None:
    key = STORAGE_KEY.format(entry_id=mock_config_entry.entry_id)
    settings = {**SETTINGS_23, "calendars": [], "weekplan_on": True, "insight": True, "insight_use": True}
    car = {**CAR_23, "late_target": None}
    hass_storage[key] = _file(key, {"settings": settings, "vehicles": {TESLA: car, MERCEDES: car}, "curator": {}})
    household = await _start(hass, now, mock_config_entry, freezer)
    assert household.mode_default == PANEL_MODE_FUTURISTIC
    assert panel_state(hass, household)["mode_default"] == PANEL_MODE_FUTURISTIC
    # A household with Insight settings stored keeps them.
    assert household.settings["insight"] is True
    assert household.settings["insight_use"] is True
    stored = await _saved(hass, household, hass_storage, key)
    assert stored["mode_default"] == PANEL_MODE_FUTURISTIC
    assert stored["settings"]["insight"] is True


async def test_a_household_from_an_early_2_4_beta_keeps_futuristic(
    hass: HomeAssistant,
    now: datetime,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    hass_storage: dict[str, Any],
) -> None:
    key = STORAGE_KEY.format(entry_id=mock_config_entry.entry_id)
    car = {**CAR_23, "late_target": 80.0}
    hass_storage[key] = _file(key, {"settings": SETTINGS_23, "vehicles": {TESLA: car}})
    household = await _start(hass, now, mock_config_entry, freezer)
    assert household.mode_default == PANEL_MODE_FUTURISTIC
    # Learning comes on (2.5.0b112) and, as it was off, nothing more: the week plan does not take over the charging,
    # whatever "let the week plan steer" said while learning was off.
    assert household.settings["insight"] is True
    assert household.settings["insight_use"] is False
