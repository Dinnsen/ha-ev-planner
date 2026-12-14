"""Tests for the charger catalog and how it reads a charger's device."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.catalog import (
    MODELS,
    STYLES,
    describe_device,
    device_brand,
    get_model,
    match_model,
    model_options,
    panel_info,
    suggest_entities,
    suggest_vehicle_entities,
)


def test_catalog_is_consistent() -> None:
    keys = [model.key for model in MODELS]
    assert len(keys) == len(set(keys))
    assert all(model.style in STYLES and model.power > 0 for model in MODELS)
    options = model_options()
    assert len(options) == len(MODELS)
    # Named chargers first, the generic ones last.
    assert options[-1][0] == "generic_socket"
    assert options[0][1].endswith("kW)")


def test_models() -> None:
    home = get_model("easee_home")
    assert home is not None
    assert home.title == "Easee Home"
    assert home.suggested_power == 11
    socket = get_model("generic_socket")
    assert socket is not None and socket.suggested_power == 2.3
    assert get_model(None) is None
    assert get_model("nope") is None
    assert panel_info({"model": "zaptec_go"}) == {"model": "zaptec_go", "model_title": "Zaptec Go", "style": "slim"}
    assert panel_info({}) == {"model": None, "model_title": None, "style": "box"}


def _key(*args: Any) -> str | None:
    model = match_model(*args)
    return model.key if model else None


def test_match_model() -> None:
    assert _key("Easee", "Easee Home") == "easee_home"
    assert _key("Easee AS", "Charge Lite") == "easee_charge"
    assert _key("Zaptec", "ZAPTEC GO 2") == "zaptec_go2"
    assert _key("Wallbox", "Pulsar Plus") == "wallbox_pulsar_plus"
    assert _key("go-e GmbH", "go-eCharger Gemini flex") == "go_e_gemini_flex"
    assert _key("Tesla, Inc.", "Wall Connector") == "tesla_wall_connector"
    # The integration names the brand when the manufacturer does not.
    assert _key(None, "Home Pro", ["ohme"]) == "ohme_home_pro"
    # OCPP is used by many brands.
    assert _key("Unknown", "Box", ["ocpp"]) == "ocpp_charger"
    assert _key("ABB", "Terra AC W22", ["ocpp"]) == "abb_terra_ac"
    assert _key("Unknown", "Box") is None
    # A model the catalog does not have, of a brand with several: not shown as the brand's first.
    assert _key("Easee", "Something New") is None
    assert _key("Easee", None) is not None
    # Amina S on Zigbee2MQTT: by the manufacturer, never by MQTT itself (GitHub #57).
    assert _key("Amina Distribution AS", "amina S", ["mqtt"]) == "amina_s"
    assert _key("Shelly", "Plug S", ["mqtt"]) is None


async def _device(hass: HomeAssistant, domain: str, manufacturer: str, model: str) -> tuple[MockConfigEntry, str]:
    entry = MockConfigEntry(domain=domain)
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(domain, model)}, manufacturer=manufacturer, model=model
    )
    return entry, device.id


def _add(hass: HomeAssistant, entry: MockConfigEntry, device_id: str, domain: str, key: str, **kwargs: Any) -> str:
    entity = er.async_get(hass).async_get_or_create(
        domain, entry.domain, f"{device_id}_{key}", config_entry=entry, device_id=device_id, **kwargs
    )
    return entity.entity_id


async def test_suggest_entities_with_a_plug_sensor(hass: HomeAssistant) -> None:
    entry, device_id = await _device(hass, "tesla_wall_connector", "Tesla", "Wall Connector")
    plug = _add(hass, entry, device_id, "binary_sensor", "vehicle_connected", original_name="Vehicle connected")
    _add(hass, entry, device_id, "binary_sensor", "contactor", original_name="Contactor closed")
    meter = _add(hass, entry, device_id, "sensor", "energy", original_device_class="energy")
    _add(hass, entry, device_id, "switch", "led", original_name="Status LED")
    _name, model = describe_device(hass, device_id)
    assert model is not None and model.key == "tesla_wall_connector"
    assert suggest_entities(hass, device_id, model) == {"energy_entity": meter, "connected_entity": plug}


async def test_suggest_entities_with_a_status_sensor(hass: HomeAssistant) -> None:
    entry, device_id = await _device(hass, "wallbox", "Wallbox", "Pulsar Plus")
    pause = _add(hass, entry, device_id, "switch", "pause_resume", translation_key="pause_resume")
    status = _add(hass, entry, device_id, "sensor", "status_description", translation_key="status_description")
    power = _add(hass, entry, device_id, "sensor", "charging_power", original_device_class="power")
    model = get_model("wallbox_pulsar_plus")
    assert suggest_entities(hass, device_id, model) == {
        "switch_entity": pause,
        "power_entity": power,
        "connected_entity": status,
        "unplugged_states": ["ready", "disconnected", "locked"],
    }
    # Without a known brand there is nothing to say which states mean "no car".
    assert suggest_entities(hass, device_id, None) == {"switch_entity": pause, "power_entity": power}


async def test_an_ocpp_charger_is_read_by_its_connector_status(hass: HomeAssistant) -> None:
    """ABB Terra AC on OCPP: the charge point's "Status" says Available with a car in; "Status Connector" is the cable
    (2.5.0b114, issue #44)."""
    entry, device_id = await _device(hass, "ocpp", "ABB", "Terra AC W22")
    _add(hass, entry, device_id, "sensor", "status", original_name="Status")
    connector = _add(hass, entry, device_id, "sensor", "status_connector", original_name="Status Connector")
    model = get_model("abb_terra_ac")
    suggested = suggest_entities(hass, device_id, model)
    assert suggested["connected_entity"] == connector
    assert suggested["unplugged_states"] == ["available"]


async def test_describe_a_missing_device(hass: HomeAssistant) -> None:
    assert describe_device(hass, "nope") == (None, None)
    assert device_brand(hass, "nope") is None
    _entry, easee = await _device(hass, "easee", "Easee", "Something New")
    assert describe_device(hass, easee)[1] is None and device_brand(hass, easee) == "easee"


async def test_suggest_a_cars_entities(hass: HomeAssistant) -> None:
    entry, device_id = await _device(hass, "mbapi2020", "Mercedes-Benz", "EQB")
    soc = _add(
        hass, entry, device_id, "sensor", "soc", original_device_class="battery", original_name="State of charge"
    )
    _add(hass, entry, device_id, "sensor", "range", original_name="Range electric")
    _add(
        hass,
        entry,
        device_id,
        "sensor",
        "battery_health",
        original_device_class="battery",
        original_name="Battery health",
    )
    charging = _add(
        hass, entry, device_id, "binary_sensor", "charging_active", original_device_class="battery_charging"
    )
    plug = _add(hass, entry, device_id, "binary_sensor", "cable", original_device_class="plug")
    tracker = _add(hass, entry, device_id, "device_tracker", "location")
    power = _add(hass, entry, device_id, "sensor", "charging_power", original_device_class="power")
    switch = _add(hass, entry, device_id, "switch", "charging", original_name="Charging")
    _add(hass, entry, device_id, "switch", "preheat", original_name="Climate heater")
    climate = _add(hass, entry, device_id, "climate", "air_conditioning", original_name="Air conditioning")
    refresh = _add(hass, entry, device_id, "button", "refresh", original_name="Refresh data")
    _add(hass, entry, device_id, "button", "honk", original_name="Flash lights")
    assert suggest_vehicle_entities(hass, device_id) == {
        "soc_entity": soc,
        "connected_entity": plug,
        "charging_entity": charging,
        "home_entity": tracker,
        "power_entity": power,
        "control_entity": switch,
        "climate_entity": climate,
        "refresh_entity": refresh,
        "control": "car",
    }
    _entry, empty = await _device(hass, "other", "Nobody", "Nothing")
    assert suggest_vehicle_entities(hass, empty) == {}


async def test_an_amina_s_on_zigbee2mqtt_is_read_by_its_keys(hass: HomeAssistant) -> None:
    """GitHub #57: Zigbee2MQTT gives every entity the device's name ("Amina S EV charger"), so "enable offline" and
    "charge limit with on/off" look as good as the charge switch and the charge limit by their names."""
    entry, device_id = await _device(hass, "mqtt", "Amina Distribution AS", "amina S")
    ieee = "0x00124b0029aa1234"

    def add(domain: str, key: str, object_id: str, **kwargs: Any) -> str:
        return (
            er.async_get(hass)
            .async_get_or_create(
                domain,
                "mqtt",
                f"{ieee}_{key}_zigbee2mqtt",
                config_entry=entry,
                device_id=device_id,
                suggested_object_id=object_id,
                **kwargs,
            )
            .entity_id
        )

    offline = add("switch", "enable_offline", "amina_s_ev_charger_enable_offline")
    add("switch", "single_phase", "amina_s_ev_charger_single_phase")
    switch = add("switch", "switch", "amina_s_ev_charger")
    add("number", "charge_limit_with_on_off", "amina_s_ev_charger_charge_limit_with_on_off", unit_of_measurement="A")
    add("number", "offline_current", "amina_s_ev_charger_offline_current", unit_of_measurement="A")
    limit = add("number", "charge_limit", "amina_s_ev_charger_charge_limit", unit_of_measurement="A")
    add("binary_sensor", "charging", "amina_s_ev_charger_charging")
    add("binary_sensor", "alarm_active", "amina_s_ev_charger_alarm_active")
    plug = add("binary_sensor", "ev_connected", "amina_s_ev_charger_ev_connected")
    add("sensor", "last_session_energy", "amina_s_ev_charger_last_session_energy", original_device_class="energy")
    meter = add(
        "sensor", "total_active_energy", "amina_s_ev_charger_total_active_energy", original_device_class="energy"
    )
    add("sensor", "power", "amina_s_ev_charger_power", original_device_class="power")
    power = add("sensor", "total_active_power", "amina_s_ev_charger_total_active_power", original_device_class="power")
    _name, model = describe_device(hass, device_id)
    assert model is not None and model.key == "amina_s" and model.title == "Amina S"
    assert suggest_entities(hass, device_id, model) == {
        "switch_entity": switch,
        "energy_entity": meter,
        "current_entity": limit,
        "power_entity": power,
        "connected_entity": plug,
    }
    # Without the brand, the names alone: "offline" is never the charge switch or the current.
    generic = suggest_entities(hass, device_id, None)
    assert generic["switch_entity"] != offline and generic["connected_entity"] == plug
    assert generic["current_entity"] != "number.amina_s_ev_charger_offline_current"
