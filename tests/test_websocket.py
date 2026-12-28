"""Tests for the panel's websocket commands, the actions and diagnostics."""

from __future__ import annotations

from datetime import timedelta
import json
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.ev_household_planner.const import DOMAIN
from custom_components.ev_household_planner.diagnostics import async_get_config_entry_diagnostics
from custom_components.ev_household_planner.insight import INSIGHT_SETTINGS
from custom_components.ev_household_planner.websocket import _notify_name, state_patch

from .conftest import CARPORT, MERCEDES, PRICE_ENTITY, TESLA, settle


async def _ws(client: Any, msg_id: int, **msg: Any) -> dict[str, Any]:
    await client.send_json({"id": msg_id, **msg})
    result: dict[str, Any] = await client.receive_json()
    return result


async def test_state(
    hass: HomeAssistant, init_integration: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    client = await hass_ws_client(hass)
    msg = await _ws(client, 1, type="ev_household_planner/state")
    assert msg["success"]
    state = msg["result"]
    assert state["currency"] == "DKK"
    assert len(state["prices"]) == 11
    names = [vehicle["name"] for vehicle in state["vehicles"]]
    assert names == ["Mercedes", "Tesla"]
    tesla = state["vehicles"][1]
    assert tesla["status"] == "planned"
    assert tesla["soc_source"] == "sensor"
    assert tesla["target_editable"] is True
    assert tesla["charger"] == {"id": "carport_id", "name": "Carport"}
    assert tesla["plan"]["segments"][0]["start"].startswith("2026-10-20T02:00")
    assert tesla["plan"]["energy"] == 20
    assert state["vehicles"][0]["soc_source"] == "manual"
    assert state["chargers"][0]["name"] == "Carport"
    assert state["guest"]["status"] == "ready"
    assert state["guest"]["charger"]["name"] == "Carport"

    msg = await _ws(client, 2, type="ev_household_planner/state", entry_id="nope")
    assert not msg["success"]
    assert msg["error"]["code"] == "entry_not_found"


async def test_subscribe_and_vehicle_settings(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
    freezer: FrozenDateTimeFactory,
) -> None:
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "ev_household_planner/subscribe"})
    assert (await client.receive_json())["success"]
    event = await client.receive_json()
    assert event["event"]["vehicles"][1]["name"] == "Tesla"

    await client.send_json(
        {
            "id": 2,
            "type": "ev_household_planner/vehicle_set",
            "vehicle_id": MERCEDES,
            "settings": {"manual_soc": 30, "schedule": {"tue": "none", "wed": "08:30"}, "continuous": True},
        }
    )
    # Events and the result may come in any order.
    seen_result = False
    for _ in range(10):
        msg = await client.receive_json()
        if msg.get("id") == 2 and msg.get("type") == "result":
            assert msg["success"]
            seen_result = True
            break
    assert seen_result
    mercedes = init_integration.runtime_data.vehicles[MERCEDES]
    assert mercedes.settings["manual_soc"] == 30
    assert mercedes.settings["schedule"] == {"tue": "none", "wed": "08:30"}

    await client.send_json(
        {"id": 3, "type": "ev_household_planner/vehicle_set", "vehicle_id": "nope", "settings": {"mode": "pause"}}
    )
    for _ in range(10):
        msg = await client.receive_json()
        if msg.get("id") == 3 and msg.get("type") == "result":
            assert not msg["success"]
            assert msg["error"]["code"] == "car_not_found"
            break


async def test_vehicle_preview(
    hass: HomeAssistant, init_integration: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    client = await hass_ws_client(hass)
    msg = await _ws(
        client,
        1,
        type="ev_household_planner/vehicle_preview",
        vehicle_id=TESLA,
        settings={"target_soc": 90, "ready_by": "06:00"},
    )
    assert msg["success"]
    assert msg["result"]["plan"]["end_soc"] == 90
    assert msg["result"]["deadline"].startswith("2026-10-20T06:00")
    # Nothing was stored.
    assert init_integration.runtime_data.vehicles[TESLA].settings["ready_by"] == "07:00"

    msg = await _ws(
        client, 2, type="ev_household_planner/vehicle_preview", vehicle_id=TESLA, settings={"target_soc": 40}
    )
    assert msg["result"]["plan"] is None
    assert msg["result"]["error"] == "limit_not_above_soc"
    # A plan that is only tried out leaves nothing in the event log.
    events = init_integration.runtime_data.events
    before = len(events.items)
    await _ws(client, 3, type="ev_household_planner/vehicle_preview", vehicle_id=TESLA, settings={"target_soc": 95})
    assert len(events.items) == before and events.muted is False


async def test_guest_commands(
    hass: HomeAssistant, init_integration: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    client = await hass_ws_client(hass)
    msg = await _ws(client, 1, type="ev_household_planner/guest_set", inputs={"license_plate": " ab 1 ", "soc": 30})
    assert msg["success"]
    guest = init_integration.runtime_data.guest
    assert guest.inputs["license_plate"] == "AB 1"

    msg = await _ws(client, 2, type="ev_household_planner/guest_preview", inputs={"charge_limit": 90})
    assert msg["success"] and msg["result"]["energy"] > 0
    msg = await _ws(client, 3, type="ev_household_planner/guest_preview", inputs={"charge_limit": 10})
    assert msg["result"] == {"error": "limit_not_above_soc"}

    msg = await _ws(client, 4, type="ev_household_planner/guest_plan")
    assert msg["success"]
    assert guest.status() == "planned"
    msg = await _ws(client, 5, type="ev_household_planner/guest_lookup")
    assert not msg["success"]
    assert msg["error"]["code"] == "motorapi_key_missing"
    msg = await _ws(client, 6, type="ev_household_planner/guest_new")
    assert msg["success"]
    assert guest.status() == "ready"

    guest.history = [{"id": "a"}, {"id": "b"}]
    msg = await _ws(client, 7, type="ev_household_planner/delete_history", history_id="a")
    assert msg["success"] and guest.history == [{"id": "b"}]
    tesla = init_integration.runtime_data.vehicles[TESLA]
    tesla.history = [{"id": "x"}]
    msg = await _ws(client, 8, type="ev_household_planner/delete_history", vehicle_id=TESLA)
    assert msg["success"] and tesla.history == []

    msg = await _ws(
        client, 9, type="ev_household_planner/settings", settings={"bill_price": 2.5, "payment_text": "MobilePay"}
    )
    assert msg["success"]
    assert init_integration.runtime_data.settings == {
        "bill_price": 2.5,
        "payment_text": "MobilePay",
        "language": "auto",
        "house": "classic",
        "house_includes_cars": "auto",
        "houses": {},
        "calendars": [],
        "notify_enabled": True,
        "quiet_enabled": False,
        "guests": True,
        "quiet_from": "22:00",
        "quiet_to": "06:00",
        "departures": None,
        "phones": None,
        "price_add": None,
        "update_widgets": None,
        "weekplan_on": True,
        "places": {},
        # Off: no charger pauses by its current (2.5.0b109).
        "pause_by_current": [],
        # Off: no charger holds a car it does not know (2.5.2b28).
        "hold_unknown": [],
        "recognition": False,
        "show_savings": True,
        "quiet_after": "digest",
        "insight_steps": 11,
        "afternoon_added": True,
        "messages": {},
        "messages_by": "self",
        "messages_fewer": [],
        "messages_from": "07:00",
        "messages_to": "21:30",
        "days": {},
        "day_people": [],
        **INSIGHT_SETTINGS,
        # A new household lands in Classic without the week plan steering (2.5.0b111).
        "insight_use": False,
        # It learns from the start, with the new message defaults (2.5.0b112): the steps for an older one are done.
        "insight": True,
        "learning_on": True,
        "messages_defaults_kept": True,
        # Its cars and chargers have their plug lists from the setup (2.5.2b30).
        "plug_states_added": True,
        # It has no house forecast learned with a car on one phase too few (2.5.2b31).
        "phases_forecast_cleared": True,
    }
    msg = await _ws(client, 90, type="ev_household_planner/settings", settings={"language": "da"})
    assert msg["success"] and init_integration.runtime_data.settings["language"] == "da"
    msg = await _ws(client, 91, type="ev_household_planner/settings", settings={"language": "fr"})
    assert not msg["success"]


async def test_cut_out_photos(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
) -> None:
    client = await hass_ws_client(hass)
    photo, cut, recut, other = "a" * 32, "b" * 32, "c" * 32, "d" * 32
    household = init_integration.runtime_data
    msg = await _ws(client, 1, type="ev_household_planner/restore_image", target_id=TESLA)
    assert not msg["success"]
    await _ws(client, 2, type="ev_household_planner/set_image", target_id=TESLA, image_id=photo)
    # A cut-out keeps the photo it was made from.
    msg = await _ws(client, 3, type="ev_household_planner/set_image", target_id=TESLA, image_id=cut, cutout=True)
    assert msg["result"] == {"unused": []}
    assert household.images[TESLA] == cut and household.originals[TESLA] == photo
    state = (await _ws(client, 4, type="ev_household_planner/state"))["result"]
    assert state["vehicles"][1]["image_original"] == f"/api/image/serve/{photo}/original"
    # Cutting again replaces the cut-out, never the photo.
    msg = await _ws(client, 5, type="ev_household_planner/set_image", target_id=TESLA, image_id=recut, cutout=True)
    assert msg["result"] == {"unused": [cut]}
    assert household.originals[TESLA] == photo

    # Kept across a restart.
    await hass.config_entries.async_reload(init_integration.entry_id)
    await hass.async_block_till_done()
    household = init_integration.runtime_data
    assert household.images == {TESLA: recut} and household.originals == {TESLA: photo}

    # Undo: the photo is back, the cut-out is no longer used.
    client = await hass_ws_client(hass)
    msg = await _ws(client, 6, type="ev_household_planner/restore_image", target_id=TESLA)
    assert msg["result"] == {"unused": [recut]}
    assert household.images == {TESLA: photo} and household.originals == {}
    msg = await _ws(client, 7, type="ev_household_planner/restore_image", target_id="nope")
    assert not msg["success"]

    # A new photo drops both the cut-out and the photo it was made from.
    await _ws(client, 8, type="ev_household_planner/set_image", target_id=TESLA, image_id=cut, cutout=True)
    msg = await _ws(client, 9, type="ev_household_planner/set_image", target_id=TESLA, image_id=other)
    assert msg["result"] == {"unused": [cut, photo]}
    assert household.originals == {}
    # A photo another car still shows is not dropped.
    await _ws(client, 10, type="ev_household_planner/set_image", target_id=CARPORT, image_id=other)
    msg = await _ws(client, 11, type="ev_household_planner/set_image", target_id=TESLA, image_id=None)
    assert msg["result"] == {"unused": []}


async def test_images(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
    freezer: FrozenDateTimeFactory,
) -> None:
    client = await hass_ws_client(hass)
    first, second = "a" * 32, "b" * 32
    msg = await _ws(client, 1, type="ev_household_planner/set_image", target_id=TESLA, image_id=first)
    assert msg["success"] and msg["result"] == {"unused": []}
    msg = await _ws(client, 2, type="ev_household_planner/set_image", target_id=TESLA, image_id=second)
    assert msg["result"] == {"unused": [first]}
    msg = await _ws(client, 3, type="ev_household_planner/set_image", target_id=CARPORT, image_id=first)
    assert msg["success"]
    await hass.async_block_till_done()

    state = (await _ws(client, 4, type="ev_household_planner/state"))["result"]
    assert state["vehicles"][1]["image"] == f"/api/image/serve/{second}/512x512"
    assert state["vehicles"][1]["image_original"] is None
    assert state["vehicles"][0]["image"] is None
    assert state["chargers"][0]["image"] == f"/api/image/serve/{first}/512x512"
    assert state["chargers"][0]["style"] == "box"
    tesla_status = hass.states.get("sensor.tesla_status")
    assert tesla_status is not None
    assert tesla_status.attributes["entity_picture"] == f"/api/image/serve/{second}/512x512"
    carport = hass.states.get("sensor.carport_charger_control")
    assert carport is not None and carport.attributes["entity_picture"].startswith("/api/image/serve/")

    msg = await _ws(client, 5, type="ev_household_planner/set_image", target_id=TESLA, image_id=None)
    assert msg["result"] == {"unused": [second]}
    msg = await _ws(client, 6, type="ev_household_planner/set_image", target_id="nope", image_id=first)
    assert not msg["success"]
    msg = await _ws(client, 7, type="ev_household_planner/set_image", target_id=TESLA, image_id="../etc")
    assert not msg["success"]

    # Kept across a restart.
    await hass.config_entries.async_reload(init_integration.entry_id)
    await hass.async_block_till_done()
    assert init_integration.runtime_data.images == {CARPORT: first}

    msg = await _ws(client, 8, type="ev_household_planner/guest_charge_now")
    assert msg["success"]
    assert init_integration.runtime_data.guest.status() == "charging"


async def test_actions(hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory) -> None:
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, TESLA), init_integration.entry_id)
    assert device is not None
    await hass.services.async_call(DOMAIN, "set_mode", {"vehicle": device.id, "mode": "pause"}, blocking=True)
    await settle(hass, freezer)
    assert hass.states.get("select.tesla_mode").state == "pause"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "set_mode", {"vehicle": "nope", "mode": "pause"}, blocking=True)
    await hass.services.async_call(DOMAIN, "recalculate", {}, blocking=True)
    await hass.services.async_call(DOMAIN, "guest_plan", {}, blocking=True)
    assert init_integration.runtime_data.guest.status() == "planned"
    await hass.services.async_call(DOMAIN, "new_guest", {}, blocking=True)
    assert init_integration.runtime_data.guest.status() == "ready"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "guest_lookup", {}, blocking=True)


async def test_diagnostics(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    await init_integration.runtime_data.guest.async_set_input("license_plate", "AB12345")
    diagnostics = await async_get_config_entry_diagnostics(hass, init_integration)
    assert diagnostics["vehicles"][TESLA]["status"] == "planned"
    assert diagnostics["vehicles"][TESLA]["plan"]["energy"] == 20
    assert diagnostics["guest"]["inputs"]["license_plate"] == "**REDACTED**"
    assert diagnostics["price_slots"] == 11
    # The places and where each car and charger is, for a support question about a summer house.
    assert diagnostics["sites"]["home"]["home"] is True
    assert "supply" in diagnostics["sites"]["home"] and "solar" in diagnostics["sites"]["home"]
    assert diagnostics["vehicles"][TESLA]["site"] == "home"
    assert all(c["site"] == "home" for c in diagnostics["chargers"].values())
    # The support export: what is used, what was learned, what happened.
    # First in the file: the last 48 hours, one line per event, without entity ids.
    assert next(iter(diagnostics)) == "timeline"
    assert isinstance(diagnostics["timeline"], list)
    assert not any("switch." in text or "sensor." in text for text in diagnostics["timeline"])
    for key in ("about", "config", "panel", "stored", "learning", "events", "log", "entities", "history"):
        assert key in diagnostics
    assert diagnostics["entities"]["used"], "the entities EV Planner reads are in the export"
    assert any(entity.startswith("sensor.") for entity in diagnostics["entities"]["own"])
    assert "AB12345" not in json.dumps(diagnostics), "the number plate is left out everywhere"
    json.dumps(diagnostics)


async def test_phone_names(hass: HomeAssistant) -> None:
    MockConfigEntry(domain="mobile_app", title="Dinners iPhone", data={"device_name": "Dinner iPhone 17"}).add_to_hass(
        hass
    )
    assert _notify_name(hass, "notify.mobile_app_dinner_iphone_17") == "Dinners iPhone"
    assert _notify_name(hass, "notify.mobile_app_old_phone") == "Old phone"
    assert _notify_name(hass, "notify.family_email") == "Family email"


async def test_a_subscription_with_changes_sends_only_what_changed(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
    freezer: FrozenDateTimeFactory,
) -> None:
    household = init_integration.runtime_data
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "ev_household_planner/subscribe", "changes": True})
    assert (await client.receive_json())["success"]
    first = (await client.receive_json())["event"]
    assert "patch" not in first
    assert len(first["vehicles"]) == 2

    # Nothing changed: nothing is sent. Then one car changes: only that car comes.
    household.async_update_listeners()
    household.vehicles[MERCEDES].settings["manual_soc"] = 33
    household.async_update_listeners()
    event = (await client.receive_json())["event"]
    assert set(event["patch"]) <= {"now"}
    assert list(event["items"]) == ["vehicles"]
    assert list(event["items"]["vehicles"]) == [MERCEDES]
    assert "gone" not in event

    # A setting of the household: that part whole, no cars.
    household.settings["house"] = "angle"
    household.async_update_listeners()
    event = (await client.receive_json())["event"]
    assert event["patch"]["settings"]["house"] == "angle"
    assert "items" not in event


def test_a_patch_of_a_list_that_changed_its_cars_is_the_whole_list() -> None:
    old = {"now": "a", "vehicles": [{"id": "1", "soc": 1}, {"id": "2", "soc": 2}], "guest": None, "old": 1}
    new = {"now": "b", "vehicles": [{"id": "2", "soc": 2}], "guest": None}
    assert state_patch(old, new) == {"patch": {"now": "b", "vehicles": [{"id": "2", "soc": 2}]}, "gone": ["old"]}
    same = {"now": "b", "vehicles": [{"id": "1", "soc": 5}, {"id": "2", "soc": 2}], "guest": None, "old": 1}
    assert state_patch(old, same) == {"patch": {"now": "b"}, "items": {"vehicles": {"1": {"id": "1", "soc": 5}}}}


async def test_a_car_gets_a_place_in_the_drive(
    hass: HomeAssistant, init_integration: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    client = await hass_ws_client(hass)
    tesla = init_integration.runtime_data.vehicles[TESLA]
    assert tesla.settings["spot"] == "auto"
    await client.send_json(
        {"id": 1, "type": "ev_household_planner/vehicle_set", "vehicle_id": TESLA, "settings": {"spot": "left"}}
    )
    assert (await client.receive_json())["success"]
    assert tesla.settings["spot"] == "left"
    await client.send_json(
        {"id": 2, "type": "ev_household_planner/vehicle_set", "vehicle_id": TESLA, "settings": {"spot": "roof"}}
    )
    assert not (await client.receive_json())["success"]


async def test_a_page_that_stops_following_leaves_nothing_behind(
    hass: HomeAssistant, init_integration: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    household = init_integration.runtime_data
    client = await hass_ws_client(hass)
    for number in (1, 2):
        await client.send_json({"id": number, "type": "ev_household_planner/subscribe", "changes": True})
        assert (await client.receive_json())["success"]
        assert "vehicles" in (await client.receive_json())["event"]
    assert household.ws_reload is not None and len(household.ws_reload) == 2
    # One state is made for both at an update.
    household.async_update_listeners()
    first = household.ws_state
    assert first is not None
    await client.send_json({"id": 3, "type": "unsubscribe_events", "subscription": 1})
    assert (await client.receive_json())["success"]
    assert len(household.ws_reload) == 1
    # The one still following is told when the household is made again.
    await hass.config_entries.async_reload(init_integration.entry_id)
    await hass.async_block_till_done()
    for _ in range(5):
        message = await client.receive_json()
        if message.get("event") == {"reload": True}:
            assert message["id"] == 2
            break
    else:
        raise AssertionError("no reload message")


async def test_the_low_price_steps_are_kept_checked_and_said(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
    freezer: FrozenDateTimeFactory,
) -> None:
    """PLANREGLER.md, rule 18 (2.5.0b110): at most four more steps, price -5..20 and level 0..100.

    Without Insight a step over the target charges on to it, and the car's state says the price, the step and the
    level (the screens and the live message say it from there).
    """
    client = await hass_ws_client(hass)
    settings = {
        "manual_soc": 85,
        "low_price_charging": True,
        "low_price_level": 0.2,
        "low_price_soc": 0,
        "low_price_steps": [[2.0, 100], [1.0, 90]],
    }
    msg = await _ws(client, 1, type="ev_household_planner/vehicle_set", vehicle_id=MERCEDES, settings=settings)
    assert msg["success"]
    household = init_integration.runtime_data
    mercedes = household.vehicles[MERCEDES]
    assert mercedes.settings["low_price_steps"] == [[2.0, 100.0], [1.0, 90.0]]
    await settle(hass, freezer)
    # 1.80 kr. now is under the step at 2.00: on from 85 % to 100 %, over the target of 80 %.
    assert (mercedes.decision.control, mercedes.decision.reason) == ("charge", "low_price")
    msg = await _ws(client, 2, type="ev_household_planner/state")
    state = next(v for v in msg["result"]["vehicles"] if v["id"] == MERCEDES)
    assert state["status"] == "charging_low_price"
    assert state["low_step"] == {"price": 1.8, "step": 2.0, "level": 100.0}
    for index, bad in enumerate(
        ([[1.0, 50]] * 5, [[25.0, 50]], [[-6.0, 50]], [[1.0, 101]], [[1.0, -1]], [[1.0]], [[1.0, 50, 3]], "x"), start=3
    ):
        msg = await _ws(
            client,
            index,
            type="ev_household_planner/vehicle_set",
            vehicle_id=MERCEDES,
            settings={"low_price_steps": bad},
        )
        assert not msg["success"], bad
    assert mercedes.settings["low_price_steps"] == [[2.0, 100.0], [1.0, 90.0]]
    # Turned off: no step, and the steps are kept.
    msg = await _ws(
        client, 20, type="ev_household_planner/vehicle_set", vehicle_id=MERCEDES, settings={"low_price_charging": False}
    )
    assert msg["success"]
    await settle(hass, freezer)
    assert mercedes.decision.reason == "full" and mercedes.low_step is None
    assert mercedes.settings["low_price_steps"] == [[2.0, 100.0], [1.0, 90.0]]
    # Only a published price counts, never the forecast (the owner, 28/11): a forecast under every step charges nothing.
    await household.async_set_vehicle(MERCEDES, {"low_price_charging": True})
    now = dt_util.now()
    hour = now.replace(minute=0, second=0, microsecond=0)
    forecast = [{"hour": (hour + timedelta(hours=h)).isoformat(), "price": 0.1 + h / 200} for h in range(-2, 24)]
    hass.states.async_set(PRICE_ENTITY, "0.1", {"raw_today": [], "raw_tomorrow": [], "forecast": forecast})
    await settle(hass, freezer)
    slots = household.price_slots(dt_util.now())
    assert slots and all(slot.forecast for slot in slots)
    assert mercedes.decision.reason == "full" and mercedes.low_step is None


async def test_charges_away_are_booked_and_written_in(
    hass: HomeAssistant, init_integration: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    """Kontering (2.5.2b8): the state lists the charges away without a price and the km driven; one gets its price
    and kind, and one EV Planner did not see is written in."""
    home = init_integration.runtime_data
    tesla = home.vehicles[TESLA]
    start = dt_util.now() - timedelta(days=1)
    tesla.history.insert(
        0,
        {
            "id": "away",
            "start": start.isoformat(),
            "end": start.isoformat(),
            "energy": 32.0,
            "cost": None,
            "start_soc": 27,
            "end_soc": 70,
            "elsewhere": True,
            "place": "Clever Kolding",
            "kind": None,
        },
    )
    day = (dt_util.now().date() - timedelta(days=2)).isoformat()
    home.insight.data.setdefault("days", {}).setdefault(TESLA, {})[day] = {"km": 42.5}
    client = await hass_ws_client(hass)
    msg = await _ws(client, 1, type="ev_household_planner/state")
    car = next(v for v in msg["result"]["vehicles"] if v["id"] == TESLA)
    assert [e["id"] for e in car["outside_open"]] == ["away"]
    assert car["outside_open"][0]["place"] == "Clever Kolding"
    assert car["km_days"][day] == 42.5 and car["km_months"][day[:7]] == 42.5

    msg = await _ws(
        client, 2, type="ev_household_planner/outside_price", vehicle_id=TESLA, history_id="away", cost=189, kind="paid"
    )
    assert msg["success"] and msg["result"]["cost"] == 189
    msg = await _ws(client, 3, type="ev_household_planner/state")
    car = next(v for v in msg["result"]["vehicles"] if v["id"] == TESLA)
    assert car["outside_open"] == []
    # Not a charge of this car's: an error.
    msg = await _ws(
        client, 4, type="ev_household_planner/outside_price", vehicle_id=TESLA, history_id="nope", cost=1, kind="paid"
    )
    assert not msg["success"]
    msg = await _ws(
        client, 5, type="ev_household_planner/outside_price", vehicle_id=TESLA, history_id="away", cost=1, kind="other"
    )
    assert not msg["success"]

    msg = await _ws(
        client,
        6,
        type="ev_household_planner/outside_add",
        vehicle_id=TESLA,
        start=(dt_util.now() - timedelta(days=3)).isoformat(),
        energy=20,
        cost=100,
        place="Ionity",
    )
    assert msg["success"] and msg["result"]["kind"] == "paid" and msg["result"]["source"] == "manual"
    assert any(e["id"] == msg["result"]["id"] for e in tesla.history)
