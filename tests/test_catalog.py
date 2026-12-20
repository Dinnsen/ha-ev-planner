"""Tests for the charger catalog and how it reads a charger's device."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.ev_household_planner.catalog import (
    FAULT_WORDS,
    MODELS,
    PLUG_MAPS,
    STYLES,
    charging_map,
    describe_device,
    device_brand,
    get_model,
    inverted_switch,
    match_model,
    model_options,
    panel_info,
    plug_map,
    plug_state_known,
    read_charging,
    read_plug,
    suggest_entities,
    suggest_vehicle_entities,
)
from custom_components.ev_household_planner.const import DEFAULT_UNPLUGGED_STATES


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


# ----------------------------------------------------------------------
# Reading a plug or status state (2.5.2b30, PLANREGLER regel 31): a car, no car, or not known.


def test_every_brand_map_reads_faults_as_unknown() -> None:
    """A fault, an offline charger and nothing at all are never a car, also when a list says so; and what an
    integration says it does not know is not known, whatever the lists (Monta's "disconnected", Alfen's "Off")."""
    for word in (*FAULT_WORDS, "unknown 102", "Offline", " ERROR ", "Faulted", "Updating", "Booting"):
        assert read_plug(word) is None, word
        assert read_plug(word, plugged=[word.strip().casefold()]) is None, word
        assert read_plug(word, unplugged=[word.strip().casefold()]) is None, word
        assert plug_state_known(word)
    for (platform, key), states in PLUG_MAPS.items():
        for word, value in states.items():
            if value is None:
                assert read_plug(word, plugged=[word], unplugged=[word], known=states) is None, (platform, key, word)
            else:
                assert read_plug(word, known=states) is value, (platform, key, word)
                assert plug_state_known(word, known=states)
    # As before: without a "plugged in" list, a state that is not "no car" is a car; with one, it is not known.
    assert read_plug("awaiting_start", unplugged=["disconnected"]) is True
    assert read_plug("awaiting_start", plugged=["charging"], unplugged=["disconnected"]) is None
    assert read_plug("charging", plugged=["charging"], unplugged=["disconnected"]) is True
    assert read_plug("Disconnected", plugged=["charging"], unplugged=["disconnected"]) is False
    assert read_plug(None) is None
    assert not plug_state_known("awaiting_start", unplugged=["disconnected"])
    # Every integration's words.
    assert read_plug("on") is True and read_plug("off") is False
    assert read_plug("Not connected", unplugged=["x"]) is False and read_plug("not_plugged", unplugged=["x"]) is False


async def test_monta_reads_the_cable_not_the_status(hass: HomeAssistant) -> None:
    """Monta's charger state says "disconnected" when Monta cannot reach the charger: offline, not "no car". The
    cable is its own sensor, and the state is never suggested as the plug."""
    entry, device_id = await _device(hass, "monta", "Monta", "Charger")
    status = _add(
        hass,
        entry,
        device_id,
        "sensor",
        "charger_state",
        original_name="Charger state",
        original_device_class="enum",
        capabilities={"options": ["available", "busy-charging", "disconnected", "error", "passive"]},
    )
    cable = _add(hass, entry, device_id, "binary_sensor", "cable_plugged_in", original_device_class="plug")
    assert device_brand(hass, device_id) == "monta"
    assert suggest_entities(hass, device_id, None, "monta")["connected_entity"] == cable
    er.async_get(hass).async_remove(cable)
    assert "connected_entity" not in suggest_entities(hass, device_id, None, "monta")
    # Read with the default "no car" list (which has "disconnected"): offline is not known, available is no car.
    known = plug_map(hass, status)
    assert read_plug("disconnected", unplugged=DEFAULT_UNPLUGGED_STATES, known=known) is None
    assert read_plug("error", unplugged=DEFAULT_UNPLUGGED_STATES, known=known) is None
    assert read_plug("available", unplugged=DEFAULT_UNPLUGGED_STATES, known=known) is False
    assert read_plug("busy-charging", unplugged=DEFAULT_UNPLUGGED_STATES, known=known) is True
    # Monta's "charging" is charging.
    assert read_charging("busy-charging", None) is True


async def test_nrgkick_and_go_e_v1_get_a_plug_suggestion(hass: HomeAssistant) -> None:
    """NRGkick's status has "standby" for no car, go-e API v1's car status "Charger ready, no vehicle": before, neither
    got a plug suggestion, and every state was a car."""
    entry, device_id = await _device(hass, "nrgkick", "DiniTech", "NRGkick Gen2")
    status = _add(
        hass,
        entry,
        device_id,
        "sensor",
        "status",
        translation_key="status",
        original_device_class="enum",
        capabilities={"options": ["standby", "connected", "charging", "error", "wakeup"]},
    )
    suggested = suggest_entities(hass, device_id, get_model("nrgkick_gen2"))
    assert suggested["connected_entity"] == status
    assert suggested["unplugged_states"] == ["standby"]
    assert suggested["plugged_states"] == ["connected", "charging"]
    known = plug_map(hass, status)
    assert read_plug("standby", known=known) is False and read_plug("wakeup", known=known) is None

    entry, device_id = await _device(hass, "goecharger", "go-e", "go-eCharger HOME+")
    car = _add(hass, entry, device_id, "sensor", "car_status", original_name="Car status")
    suggested = suggest_entities(hass, device_id, None, device_brand(hass, device_id))
    assert suggested["connected_entity"] == car
    assert suggested["unplugged_states"] == ["charger ready, no vehicle"]
    known = plug_map(hass, car)
    assert read_plug("Charger ready, no vehicle", known=known) is False
    assert read_plug("Waiting for vehicle", known=known) is True
    assert read_plug("charging finished, vehicle still connected", known=known) is True


async def test_v2c_pause_switch_is_inverted(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    """V2C's "Pause session" is on while the charger pauses: for V2C it is the charge switch, the other way round; a
    "paused" switch of any other charger is never suggested."""
    entry, device_id = await _device(hass, "v2c", "V2C", "Trydan")
    paused = _add(hass, entry, device_id, "switch", "paused", translation_key="paused", original_name="Pause session")
    _add(hass, entry, device_id, "switch", "dynamic", translation_key="dynamic", original_name="Dynamic intensity")
    assert device_brand(hass, device_id) == "v2c"
    assert suggest_entities(hass, device_id, None, "v2c")["switch_entity"] == paused
    assert inverted_switch(hass, paused)
    other_entry, other = await _device(hass, "other_charger", "Someone", "Box")
    other_paused = _add(hass, other_entry, other, "switch", "paused", original_name="Paused")
    assert "switch_entity" not in suggest_entities(hass, other, None)
    assert not inverted_switch(hass, other_paused)

    household = init_integration.runtime_data
    turn_on = async_mock_service(hass, "switch", "turn_on")
    turn_off = async_mock_service(hass, "switch", "turn_off")
    hass.states.async_set(paused, "on")
    assert household._state(paused) == "off", "paused: the charge switch is off"
    assert await household._async_switch(paused, True) is None
    assert [call.data["entity_id"] for call in turn_off] == [paused] and not turn_on
    assert await household._async_switch(paused, False) is None
    assert [call.data["entity_id"] for call in turn_on] == [paused]


async def test_mercedes_numeric_states(hass: HomeAssistant) -> None:
    """Mercedes (mbapi2020) as seen in the owner's car 15-20/12: the charging status "3" not plugged in, "8" plugged
    in and not charging, "0" charging, "1" plugged in and done; the AC coupler "0" plugged in, "2" not, "1" the cable
    in the car only. Before, the numbers were read as kW: "0" not charging, "3" and "8" charging."""
    entry, device_id = await _device(hass, "mbapi2020", "Mercedes-Benz", "EQB")
    status = _add(hass, entry, device_id, "sensor", "chargingstatus", translation_key="chargingstatus")
    coupler = _add(hass, entry, device_id, "sensor", "chargecoupleracstatus", translation_key="chargecoupleracstatus")
    charging = charging_map(hass, status)
    assert read_charging("0", None, charging) is True
    assert read_charging("3", None, charging) is False
    assert read_charging("8", None, charging) is False
    assert read_charging("1", None, charging) is False
    assert read_charging("14", None, charging) is True
    assert read_charging("9", None, charging) is None
    plug = plug_map(hass, status)
    assert read_plug("3", known=plug) is False
    assert read_plug("8", known=plug) is True and read_plug("0", known=plug) is True and read_plug("1", known=plug)
    assert read_plug("4", known=plug) is None
    plug = plug_map(hass, coupler)
    assert read_plug("0", known=plug) is True
    assert read_plug("2", known=plug) is False
    assert read_plug("1", known=plug) is False, "the cable in the car only: at no charger"
    assert read_plug("3", unplugged=["2"], known=plug) is None
    # A Mercedes with no binary plug: the setup suggests the coupler, with its lists.
    soc = _add(
        hass, entry, device_id, "sensor", "soc", original_device_class="battery", original_name="State of charge"
    )
    suggested = suggest_vehicle_entities(hass, device_id)
    assert suggested["soc_entity"] == soc
    assert suggested["connected_entity"] == coupler
    assert suggested["plugged_states"] == ["0"] and suggested["unplugged_states"] == ["1", "2"]
    # The same numbers from another integration say nothing of their own.
    assert plug_map(hass, "sensor.other_status") == {} and read_charging("3", None, {}) is None


def test_a_power_number_needs_a_power_unit() -> None:
    """A number is a power (or a current) only with its unit; else it is a code, not known (Mercedes' "3" was 3 kW)."""
    assert read_charging("7.2", "kW") is True
    assert read_charging("0", "W") is False
    assert read_charging("16", "A") is True
    assert read_charging("3", None) is None
    assert read_charging("3", "%") is None
    assert read_charging("on", None) is True and read_charging("off", None) is False
    assert read_charging("charging_dc", None) is True and read_charging("charge_in_progress", None) is True
    assert read_charging("unavailable", "kW") is None and read_charging("error", None) is None
    assert read_charging(None, "kW") is None
