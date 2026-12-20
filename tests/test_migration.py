"""Moving a household from EV Planner 1.x (domain ev_planner) to ev_household_planner."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.catalog import read_plug
from custom_components.ev_household_planner.const import DOMAIN, STORAGE_KEY
from custom_components.ev_household_planner.migration import ISSUE_OLD_FILES, OLD_DOMAIN

from .conftest import (
    CARPORT,
    MERCEDES,
    NIGHT,
    PRICE_ENTITY,
    TESLA,
    SwitchCalls,
    carport_data,
    charger_sub,
    entry_with,
    mercedes_data,
    set_prices,
    set_tesla,
    settle,
    tesla_data,
    vehicle_sub,
)

OLD_ID = "old_entry_id"


def _old_entry(**data: Any) -> MockConfigEntry:
    return MockConfigEntry(
        domain=OLD_DOMAIN,
        entry_id=OLD_ID,
        title="Marielystvej",
        unique_id=OLD_DOMAIN,
        data={
            "price_entity": PRICE_ENTITY,
            "country": "Denmark",
            "motorapi_api_key": "",
            "plate_provider": "motorapi_dk",
            **data,
        },
        options={"currency": "DKK", "notify_services": []},
        subentries_data=[
            config_entries.ConfigSubentryDataWithId(
                data=carport_data(), subentry_id=CARPORT, subentry_type="charger", title="Carport", unique_id=None
            ),
            config_entries.ConfigSubentryDataWithId(
                data=tesla_data(), subentry_id=TESLA, subentry_type="vehicle", title="Tesla", unique_id=None
            ),
        ],
    )


async def test_a_household_of_1x_is_moved_with_everything_in_it(
    hass: HomeAssistant,
    now: datetime,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    hass_storage: dict[str, Any],
) -> None:
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    old = _old_entry()
    old.add_to_hass(hass)
    entities = er.async_get(hass)
    devices = dr.async_get(hass)
    car = devices.async_get_or_create(
        config_entry_id=OLD_ID, config_subentry_id=TESLA, identifiers={(OLD_DOMAIN, TESLA)}, name="Tesla"
    )
    guest = devices.async_get_or_create(config_entry_id=OLD_ID, identifiers={(OLD_DOMAIN, f"{OLD_ID}_guest")})
    status = entities.async_get_or_create(
        "sensor",
        OLD_DOMAIN,
        f"{TESLA}_status",
        config_entry=old,
        config_subentry_id=TESLA,
        device_id=car.id,
        suggested_object_id="tesla_status",
    )
    guest_status = entities.async_get_or_create(
        "sensor",
        OLD_DOMAIN,
        f"{OLD_ID}_guest_status",
        config_entry=old,
        device_id=guest.id,
        suggested_object_id="guest_car_status",
    )
    # Something else with the same domain is left alone.
    other = MockConfigEntry(domain=OLD_DOMAIN, data={"some": "thing"})
    other.add_to_hass(hass)
    hass_storage[f"{OLD_DOMAIN}.{OLD_ID}"] = {
        "version": 1,
        "key": f"{OLD_DOMAIN}.{OLD_ID}",
        "data": {"vehicles": {TESLA: {"settings": {"target_soc": 66, "ready_by": "05:30"}}}},
    }

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "migrate"
    assert result["description_placeholders"] == {"title": "Marielystvej", "cars": "1", "chargers": "1"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    await settle(hass, freezer)

    entry = result["result"]
    assert entry.title == "Marielystvej"
    assert "migrated_from" not in entry.data
    assert entry.data["price_entity"] == PRICE_ENTITY
    # The car and the charger as they were, and the home as a place of its own.
    assert {sid for sid, sub in entry.subentries.items() if sub.subentry_type != "site"} == {CARPORT, TESLA}
    assert [sub.data for sub in entry.subentries.values() if sub.subentry_type == "site"] == [{"home": True}]
    # The 1.x household is gone; the other integration's entry is not.
    assert hass.config_entries.async_get_entry(OLD_ID) is None
    assert hass.config_entries.async_get_entry(other.entry_id) is not None

    # Same entity ids, now in this integration.
    moved = entities.async_get(status.entity_id)
    assert moved is not None and moved.platform == DOMAIN and moved.config_entry_id == entry.entry_id
    assert moved.unique_id == f"{TESLA}_status"
    moved_guest = entities.async_get(guest_status.entity_id)
    assert moved_guest is not None and moved_guest.unique_id == f"{entry.entry_id}_guest_status"
    assert hass.states.get(status.entity_id) is not None
    device = devices.async_get(car.id)
    assert device is not None and device.identifiers == {(DOMAIN, TESLA)}
    assert device.config_entry_id == entry.entry_id
    assert device.config_subentry_id == TESLA
    guest_device = devices.async_get(guest.id)
    assert guest_device is not None and guest_device.identifiers == {(DOMAIN, f"{entry.entry_id}_guest")}

    # The stored settings came along.
    tesla = entry.runtime_data.vehicles[TESLA]
    assert tesla.settings["ready_by"] == "05:30"

    # Adding EV Planner again: it is there already.
    again = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert again["type"] is FlowResultType.ABORT


async def test_the_files_of_1x_get_a_repair(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    from custom_components.ev_household_planner.migration import async_check_old_files

    folder = Path(hass.config.path("custom_components", OLD_DOMAIN))
    folder.mkdir(parents=True, exist_ok=True)
    try:
        (folder / "manifest.json").write_text('{"documentation": "https://github.com/Dinnsen/ha-ev-planner"}')
        await async_check_old_files(hass)
        assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_OLD_FILES) is not None
        # Another integration's files with that domain are none of our business.
        (folder / "manifest.json").write_text('{"documentation": "https://example.com"}')
        await async_check_old_files(hass)
        assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_OLD_FILES) is None
    finally:
        (folder / "manifest.json").unlink(missing_ok=True)
        folder.rmdir()


# ----------------------------------------------------------------------
# The "plugged in" lists, once (2.5.2b30): only added, nothing deleted.

STATUS = "sensor.carport_status"
COUPLER = "sensor.mercedes_coupler"
HISTORY = "custom_components.ev_household_planner.household.async_states_seen"


async def test_the_plugged_in_lists_are_added_once_and_nothing_is_deleted(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, hass_storage: dict[str, Any]
) -> None:
    """A household from before 2.5.2b30: each status sensor (not one of on and off) gets the states that were a car
    the last 7 days and in its options, without its "no car" states, faults and what its integration says is no car.
    Every other value in the setup and the stored file is kept; a binary plug gets nothing; it is done once."""
    registry = er.async_get(hass)
    mb = MockConfigEntry(domain="mbapi2020")
    mb.add_to_hass(hass)
    coupler = registry.async_get_or_create(
        "sensor",
        "mbapi2020",
        "w1n_chargecoupleracstatus",
        config_entry=mb,
        suggested_object_id="mercedes_coupler",
        translation_key="chargecoupleracstatus",
    ).entity_id
    assert coupler == COUPLER
    charger = carport_data(connected_entity=STATUS, unplugged_states=["disconnected"], model="easee_home")
    tesla = tesla_data()
    mercedes = mercedes_data(connected_entity=COUPLER, unplugged_states=["2"])
    entry = entry_with(
        charger_sub(charger), vehicle_sub(TESLA, "Tesla", tesla), vehicle_sub(MERCEDES, "Mercedes", mercedes)
    )
    key = STORAGE_KEY.format(entry_id=entry.entry_id)
    stored = {"settings": {"learning_on": True, "messages_defaults_kept": True, "kept_value": 7}}
    hass_storage[key] = {"version": 1, "minor_version": 1, "key": key, "data": stored}
    set_prices(hass, now, NIGHT)
    set_tesla(hass)
    hass.states.async_set(STATUS, "charging")
    hass.states.async_set(COUPLER, "0")
    seen = {STATUS: {"disconnected", "awaiting_start", "offline", "completed", "unknown 102"}, COUPLER: {"0", "1", "2"}}

    # No history (no recorder): nothing is done, and it is tried again at the next start.
    with patch(HISTORY, return_value=None):
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert dict(entry.subentries[CARPORT].data) == charger
    assert entry.runtime_data.settings.get("plug_states_added") is None
    # As before 2.5.2b30 without the list: a state that is not "no car" is a car; a fault never (rule 31).
    assert entry.runtime_data.chargers[CARPORT].connected is True
    hass.states.async_set(STATUS, "offline")
    await hass.async_block_till_done()
    assert entry.runtime_data.chargers[CARPORT].connected is None
    hass.states.async_set(STATUS, "charging")

    with patch(HISTORY, side_effect=lambda *_args: seen):
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    household = entry.runtime_data
    assert dict(entry.subentries[CARPORT].data) == {
        **charger,
        "plugged_states": ["awaiting_start", "completed", "charging"],
    }, "only added"
    assert dict(entry.subentries[MERCEDES].data) == {**mercedes, "plugged_states": ["0"]}
    assert dict(entry.subentries[TESLA].data) == tesla, "a binary plug has no list"
    assert household.settings["plug_states_added"] is True
    assert household.settings["kept_value"] == 7, "the stored settings are kept"
    assert household.chargers[CARPORT].connected is True
    assert household.vehicles[MERCEDES].connected is True
    # A state never seen is not known now; "no car" and a fault as before.
    plugged, unplugged = household.chargers[CARPORT].plugged_states, household.chargers[CARPORT].unplugged_states
    assert read_plug("de_authorizing", plugged, unplugged) is None
    assert read_plug("disconnected", plugged, unplugged) is False
    assert read_plug("offline", plugged, unplugged) is None

    # Once: a list the household changes afterwards stays as it is.
    subentry = entry.subentries[CARPORT]
    hass.config_entries.async_update_subentry(entry, subentry, data={**subentry.data, "plugged_states": ["charging"]})
    await hass.async_block_till_done()
    seen[STATUS].add("ready_to_charge")
    with patch(HISTORY, side_effect=lambda *_args: seen):
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.subentries[CARPORT].data["plugged_states"] == ["charging"]
    await settle(hass, freezer)
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
