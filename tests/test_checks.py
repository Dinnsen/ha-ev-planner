"""Settings checks: each finding, its fix, hiding it and undoing the fix."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from types import SimpleNamespace
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.checks import check_fuse, check_limit, check_window, finding, fingerprint
from custom_components.ev_household_planner.const import DOMAIN
from custom_components.ev_household_planner.selftest import check_chargers

from .conftest import CARPORT, MERCEDES, PRICE_ENTITY, SOC, TESLA, move, settle

NOW = datetime(2026, 11, 23, 20, 0)


def car(**extra: Any) -> SimpleNamespace:
    values = {
        "vehicle_id": "tesla",
        "name": "Tesla",
        "mode": "smart",
        "target": 90.0,
        "target_from_car": 80.0,
        "target_entity": "number.tesla_limit",
        "plan": None,
        "earliest_start": None,
        "connected": True,
        "limit_pending": False,
    }
    values.update(extra)
    return SimpleNamespace(**values)


def house(steps: bool = True) -> SimpleNamespace:
    return SimpleNamespace(
        car_target_steps=lambda _v: (50.0, 100.0, 10.0) if steps else None,
        car_target_value=lambda _v, value: float(min(100, -(-value // 10) * 10)),
    )


def test_a_limit_below_the_target_is_found_with_its_fix() -> None:
    found = check_limit(house(), car(target=85.0), NOW)
    assert found == [
        finding(
            "limit_low",
            "tesla",
            {"car": "Tesla", "limit": 80, "target": 85, "to": 90},
            {"kind": "car_limit", "value": 90.0},
        )
    ]
    # A limit EV Planner cannot set: said, no button.
    assert check_limit(house(), car(target_entity="sensor.tesla_limit"), NOW)[0]["fix"] is None
    assert check_limit(house(steps=False), car(), NOW)[0]["fix"] is None
    # Nothing wrong, or nothing to compare with, or the car is off.
    assert check_limit(house(), car(target=80.0), NOW) == []
    assert check_limit(house(), car(target_from_car=None), NOW) == []
    assert check_limit(house(), car(mode="off"), NOW) == []
    # EV Planner raises the limit itself when the stay for the departure starts (2.5.2b39): no finding meanwhile.
    assert check_limit(house(), car(limit_pending=True), NOW) == []


def test_a_window_too_short_for_the_earliest_start() -> None:
    short = SimpleNamespace(short=True)
    found = check_window(house(), car(plan=short, earliest_start=time(6, 0)), NOW)
    assert found[0]["vars"] == {"car": "Tesla", "time": "06:00"}
    assert found[0]["fix"] == {"kind": "vehicle", "changes": {"use_earliest_start": False}}
    assert check_window(house(), car(plan=SimpleNamespace(short=False), earliest_start=time(6, 0)), NOW) == []
    assert check_window(house(), car(plan=short), NOW) == []
    assert check_window(house(), car(plan=short, earliest_start=time(6, 0), connected=False), NOW) == []


def test_a_charger_that_can_draw_more_than_the_fuse_without_the_guard() -> None:
    tesla = car()
    state = SimpleNamespace(attributes={"max": 32})
    supply = SimpleNamespace(
        active=True,
        config={},
        meters=["sensor.house_amps"],
        cars=lambda: [tesla],
        current_entity=lambda _v: "number.charger_current",
        limit=25.0,
        site=SimpleNamespace(name="Hjem"),
    )
    household = SimpleNamespace(
        supplies={"home": supply}, hass=SimpleNamespace(states=SimpleNamespace(get=lambda _e: state))
    )
    found = check_fuse(household, NOW)  # type: ignore[arg-type]
    assert found[0]["vars"] == {"place": "Hjem", "amps": 32, "fuse": 25}
    assert found[0]["fix"] == {"kind": "place", "site": "home", "changes": {"supply_guard": True}}
    supply.config = {"supply_guard": True}
    assert check_fuse(household, NOW) == []  # type: ignore[arg-type]


def test_a_hidden_finding_comes_back_when_its_figures_change() -> None:
    one = finding("soc_silent", "tesla", {"car": "Tesla", "hours": 30})
    assert fingerprint(one) == fingerprint(finding("soc_silent", "tesla", {"car": "Tesla", "hours": 30}))
    assert fingerprint(one) != fingerprint(finding("soc_silent", "tesla", {"car": "Tesla", "hours": 31}))


async def test_no_prices_points_to_the_setup(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    household = init_integration.runtime_data
    hass.states.async_remove(PRICE_ENTITY)
    shown = household.checks.shown()
    assert [item["id"] for item in shown if item["key"] == "no_prices"] == ["no_prices:"]
    with pytest.raises(ServiceValidationError):
        await household.checks.async_fix("no_prices:")
    with pytest.raises(ServiceValidationError):
        await household.checks.async_fix("nothing:here")


async def test_a_silent_battery_sensor(
    hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    household = init_integration.runtime_data
    await move(hass, freezer, hass.states.get(SOC).last_updated + timedelta(hours=25))
    found = [item for item in household.checks.shown() if item["key"] == "soc_silent"]
    assert found and found[0]["subject"] == TESLA and found[0]["fix"] is None


async def test_fix_hide_and_undo_from_the_panel(
    hass: HomeAssistant, init_integration: MockConfigEntry, hass_ws_client: Any, freezer: FrozenDateTimeFactory
) -> None:
    household = init_integration.runtime_data
    tesla = household.vehicles[TESLA]
    # Ready at 07:00, but it may not start before 06:30: an hour is not enough for 30 %.
    await household.async_set_vehicle(
        TESLA, {"use_earliest_start": True, "earliest_start": "06:30", "ready_by": "07:00", "use_ready_by": True}
    )
    await settle(hass, freezer)
    finding_id = f"window_short:{TESLA}"
    assert any(item["id"] == finding_id for item in household.checks.shown())

    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/check", "finding": finding_id, "action": "fix"})
    msg = await client.receive_json()
    assert msg["success"] and msg["result"] == {"undo": True}
    assert tesla.settings["use_earliest_start"] is False
    await settle(hass, freezer)
    assert not any(item["id"] == finding_id for item in household.checks.shown())

    await client.send_json({"id": 2, "type": f"{DOMAIN}/check", "finding": finding_id, "action": "undo"})
    assert (await client.receive_json())["success"]
    assert tesla.settings["use_earliest_start"] is True
    await settle(hass, freezer)
    assert any(item["id"] == finding_id for item in household.checks.shown())
    # Undone once: not again.
    await client.send_json({"id": 3, "type": f"{DOMAIN}/check", "finding": finding_id, "action": "undo"})
    assert not (await client.receive_json())["success"]

    await client.send_json({"id": 4, "type": f"{DOMAIN}/check", "finding": finding_id, "action": "hide"})
    assert (await client.receive_json())["success"]
    assert not any(item["id"] == finding_id for item in household.checks.shown())
    # Another earliest start: the finding is new, so it is shown again.
    await household.async_set_vehicle(TESLA, {"earliest_start": "06:45"})
    await settle(hass, freezer)
    assert any(item["id"] == finding_id for item in household.checks.shown())
    assert any(item["kind"] == "fix" for item in household.events.since(dt_util.now() - timedelta(hours=1)))


async def test_the_place_fix_turns_the_guard_on_and_undo_puts_it_back(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    household = init_integration.runtime_data
    checks = household.checks
    item = finding(
        "fuse_over",
        "home",
        {"amps": 32, "fuse": 25},
        {"kind": "place", "site": "home", "changes": {"supply_guard": True}},
    )
    checks.sources.append(lambda _now: [item])
    assert await checks.async_fix("fuse_over:home") is True
    assert household.settings["places"]["home"]["supply_guard"] is True
    await checks.async_undo("fuse_over:home")
    assert household.settings["places"].get("home", {}).get("supply_guard") is not True
    # A source that fails costs nothing.
    checks.sources.append(lambda _now: 1 / 0)  # type: ignore[arg-type,return-value]
    assert any(i["id"] == "fuse_over:home" for i in checks.shown())


async def test_the_car_limit_fix_sets_the_cars_limit(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    household = init_integration.runtime_data
    checks = household.checks
    calls: list[dict[str, Any]] = []

    async def set_value(call: Any) -> None:
        calls.append(dict(call.data))

    hass.services.async_register("number", "set_value", set_value)
    item = finding(
        "limit_low", TESLA, {"car": "Tesla", "limit": 80, "target": 90, "to": 90}, {"kind": "car_limit", "value": 90.0}
    )
    checks.sources.append(lambda _now: [item])
    assert await checks.async_fix(f"limit_low:{TESLA}") is True
    assert calls[-1]["value"] == 90.0
    await checks.async_undo(f"limit_low:{TESLA}")
    assert calls[-1]["value"] == 80.0


async def test_an_ocpp_charger_read_by_the_charge_points_status_is_found_set_and_undone(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """ABB Terra AC on OCPP (issue #44): "Status" says Available with a car in, so the car seemed to be at another
    charger. The check finds it, one tap sets "Status Connector", and Fortryd puts it back, past the reload
    (2.5.0b114)."""
    ocpp = MockConfigEntry(domain="ocpp")
    ocpp.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=ocpp.entry_id, identifiers={("ocpp", "abb")}, manufacturer="ABB", model="Terra AC"
    )
    registry = er.async_get(hass)
    station = registry.async_get_or_create(
        "sensor", "ocpp", "abb_status", config_entry=ocpp, device_id=device.id, original_name="Status"
    ).entity_id
    connector = registry.async_get_or_create(
        "sensor",
        "ocpp",
        "abb_status_connector",
        config_entry=ocpp,
        device_id=device.id,
        original_name="Status Connector",
    ).entity_id
    hass.states.async_set(station, "Available")
    hass.states.async_set(connector, "Preparing")
    entry = init_integration
    subentry = entry.subentries[CARPORT]
    hass.config_entries.async_update_subentry(entry, subentry, data={**subentry.data, "connected_entity": station})
    await hass.async_block_till_done()

    finding_id = f"charger_status:{CARPORT}"
    found = [item for item in entry.runtime_data.checks.shown() if item["id"] == finding_id]
    assert found and found[0]["fix"] == {"kind": "charger", "changes": {"connected_entity": connector}}
    assert found[0]["vars"]["charger"] == "Carport"
    # The setup test says it too, with the same "Brug …", and not that the car charges at another charger.
    rows = check_chargers(entry.runtime_data, dt_util.now())
    row = next(row for row in rows if row["key"] == "charger_status")
    assert row["state"] == "warn" and row["vars"]["charger"] == CARPORT and row["vars"]["entity"] == connector
    assert not any(row["key"] == "other_charger" and row["name"] == "Tesla" for row in rows)

    assert await entry.runtime_data.checks.async_fix(finding_id) is True
    await hass.async_block_till_done()
    assert entry.subentries[CARPORT].data["connected_entity"] == connector
    # Read by its connector, nothing to say.
    assert not any(item["id"] == finding_id for item in entry.runtime_data.checks.shown())

    # Fortryd, on the household loaded again with the new entity.
    await entry.runtime_data.checks.async_undo(finding_id)
    await hass.async_block_till_done()
    assert entry.subentries[CARPORT].data["connected_entity"] == station

    # Another integration's "Status" is not touched.
    other = registry.async_get_or_create("sensor", "easee", "easee_status", original_name="Status").entity_id
    hass.states.async_set(other, "disconnected")
    subentry = entry.subentries[CARPORT]
    hass.config_entries.async_update_subentry(entry, subentry, data={**subentry.data, "connected_entity": other})
    await hass.async_block_till_done()
    assert not any(item["key"] == "charger_status" for item in entry.runtime_data.checks.shown())


async def test_a_charger_without_a_plug_sensor_whose_device_has_one_is_found_set_and_undone(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Support #10: a Zaptec set up without its "Charger mode", so EV Planner could not see it stand empty and steered
    a car charging at a Clever box at home. The check finds the device's sensor (as the setup would), one tap sets it
    with its "no car" state, and Fortryd puts it back (2.5.2b25). A cable lock is never taken for it."""
    zaptec = MockConfigEntry(domain="zaptec")
    zaptec.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=zaptec.entry_id, identifiers={("zaptec", "go")}, manufacturer="Zaptec", model="Go"
    )
    registry = er.async_get(hass)
    switch = registry.async_get_or_create(
        "switch", "zaptec", "go_charging", config_entry=zaptec, device_id=device.id, original_name="Charging"
    ).entity_id
    registry.async_get_or_create(
        "binary_sensor",
        "zaptec",
        "go_cable_lock",
        config_entry=zaptec,
        device_id=device.id,
        original_name="Permanent cable lock",
    )
    mode = registry.async_get_or_create(
        "sensor",
        "zaptec",
        "go_charger_mode",
        config_entry=zaptec,
        device_id=device.id,
        original_name="Charger mode",
        capabilities={"options": ["unknown", "disconnected", "connected_requesting", "connected_charging"]},
    ).entity_id
    hass.states.async_set(switch, "off")
    hass.states.async_set(mode, "disconnected")
    entry = init_integration
    subentry = entry.subentries[CARPORT]
    data = {key: value for key, value in subentry.data.items() if key != "connected_entity"}
    hass.config_entries.async_update_subentry(entry, subentry, data={**data, "switch_entity": switch})
    await hass.async_block_till_done()

    finding_id = f"charger_plug:{CARPORT}"
    found = [item for item in entry.runtime_data.checks.shown() if item["id"] == finding_id]
    assert found and found[0]["fix"] == {
        "kind": "charger",
        "changes": {
            "connected_entity": mode,
            # The states that are a car (2.5.2b30): "unknown" is a fault, never a car.
            "plugged_states": ["connected_requesting", "connected_charging"],
            "unplugged_states": ["disconnected"],
        },
    }
    assert found[0]["vars"] == {"charger": "Carport", "better": "Charger mode"}
    rows = check_chargers(entry.runtime_data, dt_util.now())
    row = next(row for row in rows if row["key"] == "charger_plug")
    assert row["state"] == "warn" and row["vars"]["better"] == "Charger mode"

    assert await entry.runtime_data.checks.async_fix(finding_id) is True
    await hass.async_block_till_done()
    assert entry.subentries[CARPORT].data["connected_entity"] == mode
    assert entry.subentries[CARPORT].data["unplugged_states"] == ["disconnected"]
    assert entry.runtime_data.chargers[CARPORT].connected is False
    assert not any(item["id"] == finding_id for item in entry.runtime_data.checks.shown())

    await entry.runtime_data.checks.async_undo(finding_id)
    await hass.async_block_till_done()
    assert entry.subentries[CARPORT].data.get("connected_entity") is None

    # A charger whose device has no such sensor: nothing to say.
    registry.async_remove(mode)
    await hass.async_block_till_done()
    assert not any(item["key"] == "charger_plug" for item in entry.runtime_data.checks.shown())


async def test_stromlignings_current_price_is_found_and_its_daily_prices_used(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Strømligning's "Aktuel pris" has today only, so EV Planner sees no night. The check finds it, one tap uses
    "Daglige priser" (today and tomorrow) from the same Strømligning, and Fortryd puts it back, past the reload. Without
    the daily prices on, it says where to turn them on, with no button (2.5.2b3)."""
    strom = MockConfigEntry(domain="stromligning")
    strom.add_to_hass(hass)
    registry = er.async_get(hass)
    current = registry.async_get_or_create(
        "sensor", "stromligning", "home_current_price_vat", config_entry=strom, translation_key="current_price_vat"
    ).entity_id
    start = dt_util.start_of_local_day()
    today = [
        {
            "price": 2.0,
            "start": (start + timedelta(hours=h)).isoformat(),
            "end": (start + timedelta(hours=h + 1)).isoformat(),
        }
        for h in range(24)
    ]
    hass.states.async_set(current, "2.0", {"prices": today})
    daily = registry.async_get_or_create(
        "sensor",
        "stromligning",
        "home_daily_prices",
        config_entry=strom,
        translation_key="daily_prices",
        disabled_by=er.RegistryEntryDisabler.INTEGRATION,
    ).entity_id
    entry = init_integration
    hass.config_entries.async_update_entry(entry, data={**entry.data, "price_entity": current})
    await hass.async_block_till_done()

    # Daily prices off: said where to turn them on, nothing to tap.
    found = {item["id"]: item for item in entry.runtime_data.checks.shown()}
    assert "price_daily_off:" in found and found["price_daily_off:"]["fix"] is None
    assert "price_today_only:" not in found

    registry.async_update_entity(daily, disabled_by=None)
    rows = [
        {
            "value": 1.5,
            "start": (start + timedelta(hours=h)).isoformat(),
            "end": (start + timedelta(hours=h + 1)).isoformat(),
        }
        for h in range(48)
    ]
    hass.states.async_set(daily, "2.0", {"raw_today": rows[:24], "raw_tomorrow": rows[24:]})
    await hass.async_block_till_done()
    found = {item["id"]: item for item in entry.runtime_data.checks.shown()}
    assert found["price_today_only:"]["fix"] == {"kind": "price", "changes": {"price_entity": daily}}
    assert "price_daily_off:" not in found

    assert await entry.runtime_data.checks.async_fix("price_today_only:") is True
    await hass.async_block_till_done()
    assert entry.data["price_entity"] == daily
    assert not any(item["key"].startswith("price_") for item in entry.runtime_data.checks.shown())

    await entry.runtime_data.checks.async_undo("price_today_only:")
    await hass.async_block_till_done()
    assert entry.data["price_entity"] == current

    # Another integration's sensor is not touched.
    hass.config_entries.async_update_entry(entry, data={**entry.data, "price_entity": PRICE_ENTITY})
    await hass.async_block_till_done()
    assert not any(item["key"].startswith("price_") for item in entry.runtime_data.checks.shown())


async def test_stromligning_is_recommended_in_denmark(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    """The owner 13/12 (2.5.2b27): in Denmark Strømligning is recommended. Not set up: a card says so, with no button.
    Set up: one tap uses its daily prices, and Fortryd puts the old sensor back. On it, or in another country: no
    card. Nothing is changed by itself (rule 0)."""
    entry = init_integration
    found = {item["id"]: item for item in entry.runtime_data.checks.shown()}
    assert "use_stromligning_get:" in found and found["use_stromligning_get:"]["fix"] is None
    assert entry.data["price_entity"] == PRICE_ENTITY

    strom = MockConfigEntry(domain="stromligning")
    strom.add_to_hass(hass)
    daily = (
        er.async_get(hass)
        .async_get_or_create(
            "sensor", "stromligning", "home_daily_prices", config_entry=strom, translation_key="daily_prices"
        )
        .entity_id
    )
    start = dt_util.start_of_local_day()
    rows = [
        {
            "value": 1.5,
            "start": (start + timedelta(hours=h)).isoformat(),
            "end": (start + timedelta(hours=h + 1)).isoformat(),
        }
        for h in range(48)
    ]
    hass.states.async_set(daily, "2.0", {"raw_today": rows[:24], "raw_tomorrow": rows[24:]})
    await hass.async_block_till_done()
    found = {item["id"]: item for item in entry.runtime_data.checks.shown()}
    assert found["use_stromligning:"]["fix"] == {"kind": "price", "changes": {"price_entity": daily}}
    assert "use_stromligning_get:" not in found
    assert entry.data["price_entity"] == PRICE_ENTITY

    assert await entry.runtime_data.checks.async_fix("use_stromligning:") is True
    await hass.async_block_till_done()
    assert entry.data["price_entity"] == daily
    assert not any(item["key"].startswith("use_stromligning") for item in entry.runtime_data.checks.shown())

    await entry.runtime_data.checks.async_undo("use_stromligning:")
    await hass.async_block_till_done()
    assert entry.data["price_entity"] == PRICE_ENTITY

    # Another country: no card.
    hass.config_entries.async_update_entry(entry, data={**entry.data, "country": "other"})
    await hass.async_block_till_done()
    assert not any(item["key"].startswith("use_stromligning") for item in entry.runtime_data.checks.shown())


def test_an_old_copy_of_the_cards_as_a_dashboard_resource_is_found() -> None:
    """#50: an old copy of the cards added as a resource can load first and leave them empty (2.5.2b16)."""
    from custom_components.ev_household_planner.checks import check_old_cards, old_card_urls

    items = [
        {"id": "1", "type": "module", "url": "/local/ev-planner-cards.js?v=2.4.0"},
        {"id": "2", "type": "module", "url": "/hacsfiles/ha-ev-planner/ev-planner-cards.js"},
        {"id": "3", "type": "module", "url": "/ev_household_planner_static/ev-planner-cards.js?v=2.5.2"},
        {"id": "4", "type": "module", "url": "/hacsfiles/bubble-card/bubble-card.js"},
    ]
    assert old_card_urls(items) == [
        "/local/ev-planner-cards.js?v=2.4.0",
        "/hacsfiles/ha-ev-planner/ev-planner-cards.js",
    ]

    def household(data: dict[str, Any]) -> Any:
        return SimpleNamespace(hass=SimpleNamespace(data=data))

    resources = SimpleNamespace(loaded=True, async_items=lambda: items)
    found = check_old_cards(household({"lovelace": SimpleNamespace(resources=resources)}), datetime.now())
    assert [item["id"] for item in found] == [
        "old_cards:/local/ev-planner-cards.js?v=2.4.0",
        "old_cards:/hacsfiles/ha-ev-planner/ev-planner-cards.js",
    ]
    # Not loaded yet, no dashboards, or something unexpected: nothing found, nothing broken.
    assert (
        check_old_cards(
            household({"lovelace": SimpleNamespace(resources=SimpleNamespace(loaded=False))}), datetime.now()
        )
        == []
    )
    assert check_old_cards(household({}), datetime.now()) == []
    assert (
        check_old_cards(
            household({"lovelace": SimpleNamespace(resources=SimpleNamespace(async_items=None))}), datetime.now()
        )
        == []
    )


async def test_a_plug_state_ev_planner_does_not_know_is_said_and_put_right_with_one_tap(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """2.5.2b30: a state on neither list is not known (never a car). The self-test fails on it, and the card puts each
    state on its list in one tap: "no car" by its words, else plugged in. A fault is never asked about."""
    entry = init_integration
    status = "sensor.carport_status"
    hass.states.async_set(status, "charging")
    subentry = entry.subentries[CARPORT]
    data = {**subentry.data, "connected_entity": status, "plugged_states": ["charging"], "unplugged_states": ["idle"]}
    hass.config_entries.async_update_subentry(entry, subentry, data=data)
    await hass.async_block_till_done()
    household = entry.runtime_data
    assert household.chargers[CARPORT].connected is True
    assert not [item for item in household.checks.shown() if item["key"] == "charger_plug_states"]

    hass.states.async_set(status, "offline")
    await hass.async_block_till_done()
    assert household.chargers[CARPORT].connected is None
    hass.states.async_set(status, "awaiting_start")
    await hass.async_block_till_done()
    assert household.chargers[CARPORT].connected is None, "not known: not a car"
    hass.states.async_set(status, "standby")
    await hass.async_block_till_done()

    finding_id = f"charger_plug_states:{CARPORT}"
    found = [item for item in household.checks.shown() if item["id"] == finding_id]
    assert found and found[0]["vars"] == {"charger": "Carport", "states": "awaiting_start, standby"}
    assert found[0]["fix"] == {
        "kind": "charger",
        "changes": {"plugged_states": ["charging", "awaiting_start"], "unplugged_states": ["idle", "standby"]},
    }
    rows = check_chargers(household, dt_util.now())
    row = next(row for row in rows if row["key"] == "charger_plug_states")
    assert row["state"] == "fail" and row["vars"]["finding"] == finding_id

    assert await household.checks.async_fix(finding_id) is True
    await hass.async_block_till_done()
    household = entry.runtime_data
    assert entry.subentries[CARPORT].data["plugged_states"] == ["charging", "awaiting_start"]
    assert household.chargers[CARPORT].connected is False
    hass.states.async_set(status, "awaiting_start")
    await hass.async_block_till_done()
    assert household.chargers[CARPORT].connected is True
    assert not [item for item in household.checks.shown() if item["key"] == "charger_plug_states"]


async def test_a_mercedes_without_a_plug_sensor_is_offered_its_coupler(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """2.5.2b30: the Mercedes' AC coupler status ("0" plugged in, "1" the cable in the car only, "2" not) is its plug.
    A car without a plug sensor whose device has it gets a card that sets it with its lists in one tap."""
    entry = init_integration
    mb = MockConfigEntry(domain="mbapi2020")
    mb.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=mb.entry_id, identifiers={("mbapi2020", "w1n")}, manufacturer="Mercedes-Benz", model="EQB"
    )
    registry = er.async_get(hass)
    soc = registry.async_get_or_create(
        "sensor", "mbapi2020", "w1n_soc", config_entry=mb, device_id=device.id, original_device_class="battery"
    ).entity_id
    coupler = registry.async_get_or_create(
        "sensor",
        "mbapi2020",
        "w1n_chargecoupleracstatus",
        config_entry=mb,
        device_id=device.id,
        translation_key="chargecoupleracstatus",
        original_name="Charge Coupler AC Status",
    ).entity_id
    hass.states.async_set(soc, "40")
    hass.states.async_set(coupler, "1")
    subentry = entry.subentries[MERCEDES]
    hass.config_entries.async_update_subentry(entry, subentry, data={**subentry.data, "soc_entity": soc})
    await hass.async_block_till_done()
    household = entry.runtime_data

    finding_id = f"car_plug:{MERCEDES}"
    found = [item for item in household.checks.shown() if item["id"] == finding_id]
    assert found and found[0]["fix"] == {
        "kind": "car_setup",
        "changes": {"connected_entity": coupler, "plugged_states": ["0"], "unplugged_states": ["1", "2"]},
    }
    rows = check_chargers(household, dt_util.now())
    assert next(row for row in rows if row["key"] == "car_plug")["state"] == "warn"

    assert await household.checks.async_fix(finding_id) is True
    await hass.async_block_till_done()
    household = entry.runtime_data
    assert entry.subentries[MERCEDES].data["connected_entity"] == coupler
    assert entry.subentries[MERCEDES].data["soc_entity"] == soc, "nothing else changed"
    assert household.vehicles[MERCEDES].connected is False, "the cable in the car only"
    hass.states.async_set(coupler, "0")
    await hass.async_block_till_done()
    assert household.vehicles[MERCEDES].connected is True
    assert not [item for item in household.checks.shown() if item["key"] in ("car_plug", "car_plug_states")]

    await household.checks.async_undo(finding_id)
    await hass.async_block_till_done()
    assert entry.subentries[MERCEDES].data.get("connected_entity") is None
