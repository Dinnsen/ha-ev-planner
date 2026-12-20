"""Known chargers: power, look, and how their Home Assistant entities fit in.

Choosing a charger fills in the setup: the power, and - when the charger has
a device in Home Assistant - its charge switch, energy meter and the entity
that shows whether a car is plugged in. Everything can still be changed.

``style`` picks one of the panel's own drawings (no manufacturer photos are
shipped); a photo of your own charger can be added in the panel.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

STYLE_BOX = "box"
STYLE_SLIM = "slim"
STYLE_ROUND = "round"
STYLE_POST = "post"
STYLE_PORTABLE = "portable"
STYLE_SOCKET = "socket"
STYLES = (STYLE_BOX, STYLE_SLIM, STYLE_ROUND, STYLE_POST, STYLE_PORTABLE, STYLE_SOCKET)

MODEL_AUTO = "auto"
MODEL_OTHER = "other"

# What a typical Danish home gets out of a 22 kW charger: 3 x 16 A.
TYPICAL_HOME_KW = 11.0


@dataclass(frozen=True, slots=True)
class Brand:
    """Integration domains and the states of its status sensor that mean "no car"."""

    name: str
    domains: tuple[str, ...] = ()
    unplugged: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    # The entity for a role by its own key, where the names alone cannot tell (Zigbee2MQTT gives every entity the
    # device's name): (role, key), the key as it ends the unique id ("<ieee>_<key>_zigbee2mqtt") or the entity id.
    keys: tuple[tuple[str, str], ...] = ()
    # Entities never suggested as the plug, by their key (Monta's charger state: "disconnected" is offline).
    avoid_plug: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ChargerModel:
    key: str
    brand: str
    model: str
    power: float
    """Rated power in kW."""
    style: str = STYLE_BOX
    aliases: tuple[str, ...] = field(default=())

    @property
    def title(self) -> str:
        return f"{BRANDS[self.brand].name} {self.model}".strip()

    @property
    def suggested_power(self) -> float:
        """The rated power, but at most what a typical home connection gives."""
        return min(self.power, TYPICAL_HOME_KW)


BRANDS: dict[str, Brand] = {
    "easee": Brand("Easee", ("easee",), ("disconnected",)),
    "zaptec": Brand("Zaptec", ("zaptec",), ("disconnected",)),
    "wallbox": Brand("Wallbox", ("wallbox",), ("ready", "disconnected", "locked")),
    "tesla": Brand("Tesla", ("tesla_wall_connector",), aliases=("tesla motors", "tesla, inc.")),
    # go-e API v1 (cathiele) says "Charger ready, no vehicle" with no car (2.5.2b30).
    "go_e": Brand(
        "go-e",
        ("goecharger", "goecharger_api2", "go_e"),
        ("charger ready, no vehicle",),
        aliases=("go-e gmbh", "goe"),
    ),
    "ohme": Brand("Ohme", ("ohme",), ("unplugged",)),
    # Peblar's own integration and the community ones for its local API. Chargers Peblar builds for
    # others (OK in Denmark, CoolBlue's BlueBuilt) show up as Peblar when their local API is on.
    "peblar": Brand(
        "Peblar",
        ("peblar", "peblar_rest", "peblar_api", "peblar_modbus"),
        ("no_ev_connected", "no ev connected"),
        aliases=("bluebuilt", "coolblue"),
    ),
    "alfen": Brand("Alfen", ("alfen_wallbox",), ("available",)),
    "charge_amps": Brand("Charge Amps", ("chargeamps",), ("available", "disconnected"), aliases=("chargeamps",)),
    "myenergi": Brand("myenergi", ("myenergi",), ("ev disconnected",)),
    "keba": Brand("KEBA", ("keba",)),
    "abb": Brand("ABB", ("abb_terra_ac", "ocpp"), ("available",)),
    "defa": Brand("DEFA", ("defa_power", "ocpp"), ("available",)),
    "ctek": Brand("CTEK", ("ctek", "ocpp"), ("available",)),
    "elli": Brand("Elli", ("ocpp",), ("available",)),
    "mennekes": Brand("Mennekes", ("mennekes", "ocpp"), ("available",)),
    "nrgkick": Brand("NRGkick", ("nrgkick",), ("standby",)),
    # Monta (2.5.2b30): the cable is its own sensor; the charger's state says "disconnected" when Monta cannot reach
    # the charger, so it is never the plug.
    "monta": Brand(
        "Monta", ("monta",), keys=(("connected_entity", "cable_plugged_in"),), avoid_plug=("charger_state",)
    ),
    # V2C Trydan (2.5.2b30): its switch is "Pause session", on = paused (``inverted_switch``).
    "v2c": Brand("V2C", ("v2c",), keys=(("switch_entity", "paused"),)),
    "autel": Brand("Autel", ("ocpp",), ("available",)),
    "ocpp": Brand("OCPP", ("ocpp",), ("available",)),
    # Amina S on Zigbee2MQTT (GitHub #57): the device's name is in every entity, so the roles go by their keys. Not
    # by the integration (MQTT has every kind of device); by the manufacturer, "Amina Distribution AS".
    "amina": Brand(
        "Amina",
        keys=(
            ("switch_entity", "switch"),
            ("current_entity", "charge_limit"),
            ("connected_entity", "ev_connected"),
            ("energy_entity", "total_active_energy"),
            ("power_entity", "total_active_power"),
        ),
    ),
    "generic": Brand(""),
}

MODELS: tuple[ChargerModel, ...] = (
    ChargerModel("easee_home", "easee", "Home", 22.0, STYLE_SLIM),
    ChargerModel("easee_charge", "easee", "Charge", 22.0, STYLE_SLIM, ("charge core", "charge lite")),
    ChargerModel("easee_one", "easee", "One", 22.0, STYLE_SLIM),
    ChargerModel("zaptec_go", "zaptec", "Go", 22.0, STYLE_SLIM),
    ChargerModel("zaptec_go2", "zaptec", "Go 2", 22.0, STYLE_SLIM, ("go2",)),
    ChargerModel("zaptec_pro", "zaptec", "Pro", 22.0, STYLE_SLIM),
    ChargerModel("wallbox_pulsar_plus", "wallbox", "Pulsar Plus", 22.0, STYLE_BOX, ("pulsar plus",)),
    ChargerModel("wallbox_pulsar_max", "wallbox", "Pulsar Max", 22.0, STYLE_BOX, ("pulsar max",)),
    ChargerModel("wallbox_pulsar_pro", "wallbox", "Pulsar Pro", 22.0, STYLE_BOX, ("pulsar pro",)),
    ChargerModel("wallbox_commander_2", "wallbox", "Commander 2", 22.0, STYLE_BOX, ("commander",)),
    ChargerModel("wallbox_copper_sb", "wallbox", "Copper SB", 22.0, STYLE_ROUND, ("copper",)),
    ChargerModel("tesla_wall_connector", "tesla", "Wall Connector (Gen 3)", 11.0, STYLE_SLIM, ("wall connector",)),
    ChargerModel("tesla_universal", "tesla", "Universal Wall Connector", 11.0, STYLE_SLIM, ("universal",)),
    ChargerModel("go_e_gemini", "go_e", "Charger Gemini", 22.0, STYLE_ROUND, ("gemini",)),
    ChargerModel("go_e_gemini_flex", "go_e", "Charger Gemini flex", 22.0, STYLE_PORTABLE, ("gemini flex",)),
    ChargerModel("go_e_homefix", "go_e", "Charger HOMEfix", 11.0, STYLE_ROUND, ("homefix",)),
    ChargerModel("ohme_home_pro", "ohme", "Home Pro", 7.4, STYLE_BOX, ("home pro",)),
    ChargerModel("ohme_epod", "ohme", "ePod", 7.4, STYLE_SLIM, ("epod",)),
    ChargerModel("peblar_home", "peblar", "Home", 11.0, STYLE_BOX, ("peblar home",)),
    ChargerModel("peblar_business", "peblar", "Business", 22.0, STYLE_BOX, ("business",)),
    ChargerModel("peblar_ok", "peblar", "Home (OK)", 11.0, STYLE_BOX, ("ok home", "ok hjemmelader", "ok lader")),
    ChargerModel("alfen_eve_single", "alfen", "Eve Single Pro-line", 22.0, STYLE_BOX, ("eve single",)),
    ChargerModel("alfen_eve_double", "alfen", "Eve Double", 22.0, STYLE_POST, ("eve double",)),
    ChargerModel("charge_amps_halo", "charge_amps", "Halo", 11.0, STYLE_SLIM, ("halo",)),
    ChargerModel("charge_amps_aura", "charge_amps", "Aura", 22.0, STYLE_BOX, ("aura",)),
    ChargerModel("charge_amps_dawn", "charge_amps", "Dawn", 22.0, STYLE_ROUND, ("dawn",)),
    ChargerModel("myenergi_zappi", "myenergi", "zappi", 22.0, STYLE_BOX, ("zappi",)),
    ChargerModel("keba_p30", "keba", "KeContact P30", 22.0, STYLE_BOX, ("p30",)),
    ChargerModel("keba_p40", "keba", "KeContact P40", 22.0, STYLE_BOX, ("p40",)),
    ChargerModel("abb_terra_ac", "abb", "Terra AC", 22.0, STYLE_BOX, ("terra ac",)),
    ChargerModel("defa_power", "defa", "Power", 22.0, STYLE_SLIM, ("defa power",)),
    ChargerModel("ctek_chargestorm", "ctek", "Chargestorm Connected 3", 22.0, STYLE_BOX, ("chargestorm",)),
    ChargerModel("elli_charger_2", "elli", "Charger 2 Connect", 11.0, STYLE_BOX, ("charger 2", "wallbox connect")),
    ChargerModel("mennekes_amtron", "mennekes", "AMTRON", 22.0, STYLE_BOX, ("amtron",)),
    ChargerModel("nrgkick_gen2", "nrgkick", "Gen2", 22.0, STYLE_PORTABLE, ("nrgkick",)),
    ChargerModel("autel_maxicharger", "autel", "MaxiCharger AC", 22.0, STYLE_BOX, ("maxicharger",)),
    ChargerModel("ocpp_charger", "ocpp", "charger (OCPP)", 22.0, STYLE_BOX),
    ChargerModel("amina_s", "amina", "S", 22.0, STYLE_BOX, ("amina s",)),
    ChargerModel("generic_box", "generic", "Wall charger", 11.0, STYLE_BOX),
    ChargerModel("generic_post", "generic", "Charging post", 22.0, STYLE_POST),
    ChargerModel("generic_portable", "generic", "Portable charger", 11.0, STYLE_PORTABLE),
    ChargerModel("generic_socket", "generic", "Household socket", 2.3, STYLE_SOCKET),
)
MODELS_BY_KEY: dict[str, ChargerModel] = {model.key: model for model in MODELS}


def get_model(key: object) -> ChargerModel | None:
    return MODELS_BY_KEY.get(key) if isinstance(key, str) else None


def model_options() -> list[tuple[str, str]]:
    """(key, label) for a dropdown, generic models last."""

    def label(model: ChargerModel) -> str:
        return f"{model.title} ({model.power:g} kW)"

    named = sorted((m for m in MODELS if m.brand != "generic"), key=lambda m: m.title.casefold())
    generic = [m for m in MODELS if m.brand == "generic"]
    return [(m.key, label(m)) for m in (*named, *generic)]


def _norm(text: object) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").casefold()).strip()


def match_brands(manufacturer: str | None, domains: Iterable[str] = ()) -> list[str]:
    """The catalog brands a device's manufacturer and integration name."""
    maker = _norm(manufacturer)
    domain_set = set(domains)
    brands = [
        key
        for key, brand in BRANDS.items()
        if key != "generic"
        and (
            (maker and (_norm(brand.name) in maker or any(_norm(alias) in maker for alias in brand.aliases)))
            # OCPP is shared by many brands, so it does not name one.
            or domain_set & (set(brand.domains) - {"ocpp"})
        )
    ]
    if not brands and "ocpp" in domain_set:
        brands = ["ocpp"]
    return brands


def match_model(manufacturer: str | None, model: str | None, domains: Iterable[str] = ()) -> ChargerModel | None:
    """The catalog model that fits a device's manufacturer, model and integration.

    A brand's only model is taken on the brand alone. With several, the device's model must name
    one of them: an unknown model of a known brand is not shown as the first in the list.
    """
    model_name = _norm(model)
    brands = match_brands(manufacturer, domains)
    candidates = [candidate for candidate in MODELS if candidate.brand in brands]
    best: ChargerModel | None = None
    best_score = -1
    for candidate in candidates:
        # "Zaptec Go 2" is model "Go 2" of brand Zaptec.
        name = " ".join(model_name.replace(_norm(BRANDS[candidate.brand].name), " ").split())
        words = [_norm(candidate.model), *(_norm(alias) for alias in candidate.aliases)]
        score = max((len(word) for word in words if word and word in name), default=0)
        if score > best_score:
            best, best_score = candidate, score
    if best_score <= 0 and model_name and len(candidates) > 1:
        return None
    return best


# ----------------------------------------------------------------------
# Entities of a charger device

SWITCH_GOOD = ("charg", "enable", "start", "resume", "charge_control", "pause")
SWITCH_BAD = (
    "lock",
    "led",
    "light",
    "phase",
    "smart",
    "schedul",
    "eco",
    "boost",
    "cable",
    "update",
    "auto",
    "solar",
    "offline",
    # V2C's "Pause session" is on while paused: only taken for V2C, by its key (2.5.2b30).
    "paused",
)
METER_GOOD = ("total", "lifetime", "meter", "import", "register", "life")
METER_BAD = ("session", "added", "today", "day", "week", "month", "year", "last")
PLUG_GOOD = ("plug", "connected", "cable", "vehicle", "car")
# A cable lock, the charger online, or a card asked for: not a car in the cable (2.5.2b25).
PLUG_BAD = ("lock", "permanent", "online", "authori")
STATUS_GOOD = ("status", "state", "operation", "mode", "cp")
CURRENT_GOOD = ("limit", "current", "amp", "charge_limit", "max_current")
CURRENT_BAD = (
    "solar",
    "threshold",
    "target",
    "grid",
    "installation",
    "available",
    "phase",
    "switch",
    "min",
    "offline",
    "hardware",
)
POWER_BAD = ("phase", "l1", "l2", "l3", "solar", "grid", "threshold", "target")
NO_CAR_WORDS = (
    "disconnect",
    "unplug",
    "no_ev",
    "not_connected",
    "no car",
    "no_car",
    "ev disconnected",
    # 2.5.2b30: Toyota "Not connected", go-e v1 "Charger ready, no vehicle", Porsche "not_plugged", Škoda's
    # "connect_cable", NRGkick "standby".
    "not connected",
    "no vehicle",
    "not_plugged",
    "connect_cable",
    "standby",
)


# ----------------------------------------------------------------------
# What a plug or status state says (2.5.2b30, PLANREGLER regel 31): a car (True), no car (False), or not known (None).
# Before, every state that was not on the "no car" list was a car, also "offline", "error" and "" (a charger that
# lost its cloud was a car plugged in), and Mercedes' numbers were read as kW.

# Never a car and never no car, also when a list says so: the entity or its device does not know.
FAULT_WORDS = frozenset(
    {"", "unknown", "unavailable", "error", "fault", "faulted", "offline", "booting", "updating", "invalid"}
)
# Said by any integration: no car, or a car.
GENERIC_PLUG: dict[str, bool] = {
    "off": False,
    "false": False,
    "disconnected": False,
    "unplugged": False,
    "not_connected": False,
    "not connected": False,
    "not_plugged": False,
    "no_ev_connected": False,
    "no ev connected": False,
    "ev disconnected": False,
    "connect_cable": False,
    "charger ready, no vehicle": False,
    "on": True,
    "true": True,
    "connected": True,
    "plugged": True,
    "plugged_in": True,
    "plugged in": True,
}

# By integration (the entity registry's platform) and the entity's own key ("" = every entity of it): what each state
# says. A state mapped to None is never a car or no car, whatever a list says (Monta's "disconnected" is offline).
PLUG_MAPS: dict[tuple[str, str], dict[str, bool | None]] = {
    # Monta's charger state (chargers.md 1.4).
    ("monta", "charger_state"): {
        "available": False,
        "busy": True,
        "busy-charging": True,
        "busy-non-charging": True,
        "busy-non-released": True,
        "busy-scheduled": True,
        "busy-blocked": None,
        "busy-reserved": None,
        "disconnected": None,
        "passive": None,
        "other": None,
    },
    # NRGkick Gen2's status.
    ("nrgkick", ""): {"standby": False, "connected": True, "charging": True, "wakeup": None},
    # go-e API v1's car status.
    ("goecharger", ""): {
        "charger ready, no vehicle": False,
        "waiting for vehicle": True,
        "charging": True,
        "charging finished, vehicle still connected": True,
    },
    # OCPP: a reserved connector has no car.
    ("ocpp", ""): {"reserved": False},
    # Alfen: "Off" is the charger, not the cable.
    ("alfen_wallbox", ""): {"off": None},
    # Mercedes (mbapi2020), seen in the owner's car 15-20/12: the AC coupler "0" plugged in at both ends, "1" the
    # cable in the car only (at no charger), "2" not plugged in; "3", "4" not known.
    ("mbapi2020", "chargecoupleracstatus"): {"0": True, "1": False, "2": False, "3": None, "4": None},
    # Mercedes' charging status: "3" not plugged in; "8" plugged in, not charging; "0" charging; "1" plugged in and
    # done (seen at 100 % on 20/12); the others after cars.md.
    ("mbapi2020", "chargingstatus"): {
        "0": True,
        "1": True,
        "2": True,
        "3": False,
        "4": None,
        "5": True,
        "6": True,
        "7": None,
        "8": True,
        "12": True,
        "13": True,
        "14": True,
    },
}
# The same for "charging": True charging, False not charging, None not known.
CHARGING_MAPS: dict[tuple[str, str], dict[str, bool | None]] = {
    ("mbapi2020", "chargingstatus"): {
        "0": True,
        "1": False,
        "2": False,
        "3": False,
        "4": None,
        "5": True,
        "6": True,
        "7": False,
        "8": False,
        "12": False,
        "13": True,
        "14": True,
    },
}
# A plug sensor the setup suggests for a car that has no binary one (the Mercedes' coupler).
PLUG_SUGGEST = (("mbapi2020", "chargecoupleracstatus"),)
# A number is power (or current) only with one of these units; else it is a code (Mercedes' "3").
FLOW_UNITS = frozenset({"w", "kw", "mw", "a", "ma"})
# Words that mean charging, from any integration (MG, Smart, Renault, Ford, Porsche, Monta; cars.md).
CHARGING_WORDS = frozenset(
    {
        "on",
        "charging",
        "true",
        "yes",
        "active",
        "charging_ac",
        "charging_dc",
        "dc_charging",
        "charge_in_progress",
        "in_progress",
        "instant_charging",
        "busy-charging",
    }
)


def word_of(state: object) -> str:
    """A state as it is compared: trimmed, any case."""
    return str(state if state is not None else "").strip().casefold()


def is_fault(word: str) -> bool:
    """A fault, an offline device, or nothing at all (Easee's "unknown 102" too)."""
    return word in FAULT_WORDS or word.startswith("unknown ")


def _key_of(text: object) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(text or "").casefold())


def _matches(entry: er.RegistryEntry, key: str) -> bool:
    if not key:
        return True
    want = _key_of(key)
    return any(
        _key_of(part).endswith(want) for part in (entry.translation_key, entry.unique_id, entry.entity_id) if part
    )


def _entity_map(
    hass: HomeAssistant, entity_id: str | None, maps: Mapping[tuple[str, str], Mapping[str, bool | None]]
) -> dict[str, bool | None]:
    if not entity_id:
        return {}
    entry = er.async_get(hass).async_get(entity_id)
    if entry is None:
        return {}
    out: dict[str, bool | None] = {}
    for (platform, key), states in maps.items():
        if entry.platform == platform and _matches(entry, key):
            out.update(states)
    return out


def plug_map(hass: HomeAssistant, entity_id: str | None) -> dict[str, bool | None]:
    """What the entity's own integration says each of its states means, as a plug ({} when it says nothing)."""
    return _entity_map(hass, entity_id, PLUG_MAPS)


def charging_map(hass: HomeAssistant, entity_id: str | None) -> dict[str, bool | None]:
    """What the entity's own integration says each of its states means, as charging."""
    return _entity_map(hass, entity_id, CHARGING_MAPS)


def states_list(raw: Any) -> list[str]:
    """A list of states from the setup (a list, or text with commas), as compared."""
    if isinstance(raw, str):
        raw = raw.split(",")
    return [word for item in raw or () if (word := word_of(item))]


def read_plug(
    state: str | None,
    plugged: Iterable[str] = (),
    unplugged: Iterable[str] = (),
    known: Mapping[str, bool | None] | None = None,
) -> bool | None:
    """Whether a plug or status state says a car (True), no car (False), or nothing known (None).

    A fault, an offline device and what the integration says is not known are None, whatever the lists say. Then the
    setup's lists, then the integration, then the words every integration uses. With a "car" list, any other state is
    not known; without one, as before 2.5.2b30, a car.
    """
    if state is None:
        return None
    word = word_of(state)
    known = known or {}
    if is_fault(word) or (word in known and known[word] is None):
        return None
    plugged = set(plugged)
    if word in set(unplugged):
        return False
    if word in plugged:
        return True
    if word in known:
        return known[word]
    if word in GENERIC_PLUG:
        return GENERIC_PLUG[word]
    return None if plugged else True


def plug_state_known(
    state: str | None,
    plugged: Iterable[str] = (),
    unplugged: Iterable[str] = (),
    known: Mapping[str, bool | None] | None = None,
) -> bool:
    """EV Planner knows what the state means (a fault is known: not known what it says)."""
    word = word_of(state)
    if state is None or is_fault(word):
        return True
    return word in set(plugged) or word in set(unplugged) or word in (known or {}) or word in GENERIC_PLUG


def guess_plugged(word: str) -> bool:
    """Where a state EV Planner does not know goes, when the household lets it put it right: "no car" by its words,
    else a car (as it was read before 2.5.2b30)."""
    if word in GENERIC_PLUG:
        return GENERIC_PLUG[word]
    return not any(no in word for no in NO_CAR_WORDS)


def read_charging(state: str | None, unit: str | None, known: Mapping[str, bool | None] | None = None) -> bool | None:
    """Whether a charging state says charging: the integration's own meaning, a power (or current) above zero, or a
    word that means charging. A number without a unit of power or current is a code, not a power: not known."""
    if state is None:
        return None
    word = word_of(state)
    known = known or {}
    if word in known:
        return known[word]
    if is_fault(word):
        return None
    try:
        number = float(word)
    except ValueError:
        return word in CHARGING_WORDS
    if number != number or word_of(unit) not in FLOW_UNITS:
        return None
    return number > 0.05


def _words(entry: er.RegistryEntry) -> str:
    return " ".join(
        str(part).casefold()
        for part in (entry.translation_key, entry.original_name, entry.name, entry.entity_id, entry.unique_id)
        if part
    )


def _has_word(text: str, words: Iterable[str]) -> bool:
    """A word in ``text`` starts with one of ``words`` ("led" is not in "is_enabled")."""
    tokens = re.split(r"[^a-z0-9]+", text)
    return any(token.startswith(word) for token in tokens for word in words)


# Words that count only as a word of their own: "car" is not in "carport" (a charger's name).
WHOLE_WORDS = frozenset({"car"})


def _score(text: str, good: Iterable[str], bad: Iterable[str] = ()) -> int:
    if _has_word(text, bad):
        return -1
    tokens = set(re.split("[^a-z0-9]+", text))
    return sum(1 for word in good if (word in tokens if word in WHOLE_WORDS else word in text))


def suggest_entities(
    hass: HomeAssistant, device_id: str, model: ChargerModel | None, brand_key: str | None = None
) -> dict[str, Any]:
    """Guess the switch, energy meter and plugged-in entity of a charger device."""
    registry = er.async_get(hass)
    entries = [entry for entry in er.async_entries_for_device(registry, device_id) if not entry.disabled_by]
    suggested: dict[str, Any] = {}

    switches = [(e, _score(_words(e), SWITCH_GOOD, SWITCH_BAD)) for e in entries if e.domain == "switch"]
    switches = [(e, s) for e, s in switches if s > 0]
    if switches:
        suggested["switch_entity"] = max(switches, key=lambda item: item[1])[0].entity_id

    meters: list[tuple[er.RegistryEntry, int]] = []
    for entry in entries:
        if entry.domain != "sensor" or (entry.device_class or entry.original_device_class) != "energy":
            continue
        text = _words(entry)
        score = 1 + _score(text, METER_GOOD)
        if _has_word(text, METER_BAD):
            score -= 2
        if (entry.capabilities or {}).get("state_class") == "total_increasing":
            score += 1
        meters.append((entry, score))
    if meters:
        suggested["energy_entity"] = max(meters, key=lambda item: item[1])[0].entity_id

    # The charger's own current limit (A): what the cars on a shared supply are turned up and down with.
    currents = [
        (e, _score(_words(e), CURRENT_GOOD, CURRENT_BAD) + (1 if e.unit_of_measurement == "A" else 0))
        for e in entries
        if e.domain == "number" and (e.unit_of_measurement in (None, "A"))
    ]
    currents = [(e, s) for e, s in currents if s > 0]
    if currents:
        suggested["current_entity"] = max(currents, key=lambda item: item[1])[0].entity_id

    # What it gives now (kW): tells which car is at it, when two could be.
    powers = [
        e
        for e in entries
        if e.domain == "sensor"
        and (e.device_class or e.original_device_class) == "power"
        and not _has_word(_words(e), POWER_BAD)
    ]
    if powers:
        suggested["power_entity"] = min(powers, key=lambda e: len(e.entity_id)).entity_id

    brand = BRANDS.get(model.brand) if model else BRANDS.get(brand_key or "")
    if brand is not None and brand.keys:
        suggested.update(_by_keys(entries, brand.keys))
        if "connected_entity" in suggested:
            return suggested

    plugs = [
        (
            e,
            _score(_words(e), PLUG_GOOD, PLUG_BAD)
            + (3 if (e.device_class or e.original_device_class) == "plug" else 0),
        )
        for e in entries
        if e.domain == "binary_sensor"
    ]
    plugs = [(e, s) for e, s in plugs if s > 0]
    if plugs:
        suggested["connected_entity"] = max(plugs, key=lambda item: item[1])[0].entity_id
        return suggested

    # An OCPP charger has the charge point's "Status" and the cable's "Status Connector": the charge point's stays
    # "Available" with a car in the cable (an ABB Terra AC), so the connector's is the one (2.5.0b114).
    statuses = [
        (
            e,
            _score(_words(e), STATUS_GOOD)
            + (1 if (e.device_class or e.original_device_class) == "enum" else 0)
            + (2 if _has_word(_words(e), ("connector",)) and _has_word(_words(e), ("status",)) else 0),
        )
        for e in entries
        if e.domain == "sensor"
    ]
    for entry, _score_value in sorted(statuses, key=lambda item: -item[1]):
        if _score_value <= 0:
            break
        if brand is not None and any(_matches(entry, key) for key in brand.avoid_plug):
            continue
        options = [str(o).casefold() for o in (entry.capabilities or {}).get("options") or []]
        unplugged = [o for o in options if any(word in o for word in NO_CAR_WORDS)]
        if not unplugged and brand and brand.unplugged:
            unplugged = [o for o in brand.unplugged if not options or o in options]
        if unplugged:
            suggested["connected_entity"] = entry.entity_id
            suggested["unplugged_states"] = unplugged
            # The states that are a car, so any other is not known (2.5.2b30); none without options, as before.
            if plugged := plugged_from(options, unplugged, plug_map(hass, entry.entity_id)):
                suggested["plugged_states"] = plugged
            break
    return suggested


def plugged_from(
    words: Iterable[str], unplugged: Iterable[str], known: Mapping[str, bool | None] | None = None
) -> list[str]:
    """The states among ``words`` that are a car: not "no car", not a fault, and not what the integration (or every
    integration) says is no car or not known. As before 2.5.2b30, everything else was a car."""
    unplugged = states_list(list(unplugged))
    out: list[str] = []
    for item in words:
        word = word_of(item)
        if word and word not in out and read_plug(word, (), unplugged, known) is True:
            out.append(word)
    return out


# Switches whose "on" is "paused" (2.5.2b30): (integration, key).
INVERTED_SWITCHES = (("v2c", "paused"),)


def inverted_switch(hass: HomeAssistant, entity_id: str | None) -> bool:
    """The charge switch is on while the charger pauses (V2C's "Pause session"): EV Planner turns it the other way."""
    if not entity_id or not entity_id.startswith("switch."):
        return False
    entry = er.async_get(hass).async_get(entity_id)
    return entry is not None and any(
        entry.platform == platform and _matches(entry, key) for platform, key in INVERTED_SWITCHES
    )


ROLE_DOMAINS = {
    "switch_entity": ("switch",),
    "current_entity": ("number",),
    "connected_entity": ("binary_sensor",),
    "energy_entity": ("sensor",),
    "power_entity": ("sensor",),
}


def _by_keys(entries: Iterable[er.RegistryEntry], keys: Iterable[tuple[str, str]]) -> dict[str, str]:
    """A brand's entities by their own keys: the unique id's or the entity id's ending (``Brand.keys``)."""
    entries = list(entries)
    found: dict[str, str] = {}
    for role, key in keys:
        for entry in entries:
            if entry.domain not in ROLE_DOMAINS.get(role, ()):
                continue
            unique = str(entry.unique_id or "").casefold()
            if unique.endswith((f"_{key}_zigbee2mqtt", f"_{key}")) or entry.entity_id.endswith(f"_{key}"):
                found[role] = entry.entity_id
                break
    return found


SOC_GOOD = ("battery", "level", "soc", "state_of_charge", "charge")
SOC_BAD = ("range", "12v", "temperature", "temp", "health", "capacity", "limit", "target", "voltage")
LIMIT_GOOD = ("limit", "target", "max_charge", "charge_level", "soc")
LIMIT_BAD = ("current", "amp", "temperature", "climate", "seat")
CABLE_GOOD = ("cable", "plug", "connected", "charge_port_latch", "charging_cable")
CABLE_BAD = ("door", "port_door", "window", "trunk", "frunk")
CHARGING_GOOD = ("charging", "charge_state", "charger_state")
CHARGING_BAD = ("cable", "plug", "port", "rate", "power", "time", "energy", "added", "limit")
SWITCH_CAR_GOOD = ("charge", "charging", "charger")
SWITCH_CAR_BAD = ("port", "door", "heater", "climate", "sentry", "valet", "seat", "defrost", "steering")
CAR_POWER_GOOD = ("charg", "power")
# A button that makes the car report now ("Refresh", "Update data", "Opdater").
REFRESH_GOOD = ("refresh", "update", "opdat", "wake", "poll", "sync")


def _best(candidates: Iterable[tuple[er.RegistryEntry, int]]) -> str | None:
    found = [(entry, score) for entry, score in candidates if score > 0]
    return max(found, key=lambda item: item[1])[0].entity_id if found else None


def suggest_vehicle_entities(hass: HomeAssistant, device_id: str) -> dict[str, Any]:
    """Guess a car's entities from its device: charge level, limit, plug, charging, switch, location, power.

    Works by device class first and by the words in the entities' names, so it
    fits most car integrations (Tesla, Mercedes, Volkswagen, Kia/Hyundai …).
    """
    registry = er.async_get(hass)
    entries = [entry for entry in er.async_entries_for_device(registry, device_id) if not entry.disabled_by]

    def device_class(entry: er.RegistryEntry) -> str | None:
        return entry.device_class or entry.original_device_class

    suggested: dict[str, Any] = {}
    soc = _best(
        (e, _score(_words(e), SOC_GOOD, SOC_BAD) + (3 if device_class(e) == "battery" else 0))
        for e in entries
        if e.domain == "sensor"
    )
    limit = _best((e, _score(_words(e), LIMIT_GOOD, LIMIT_BAD)) for e in entries if e.domain == "number")
    cable = _best(
        (e, _score(_words(e), CABLE_GOOD, CABLE_BAD) + (3 if device_class(e) == "plug" else 0))
        for e in entries
        if e.domain == "binary_sensor"
    )
    charging = _best(
        (e, _score(_words(e), CHARGING_GOOD, CHARGING_BAD) + (3 if device_class(e) == "battery_charging" else 0))
        for e in entries
        if e.domain in ("binary_sensor", "sensor")
    )
    plug_states: dict[str, list[str]] = {}
    if cable is None:
        # No binary plug: a status the integration is known for (the Mercedes' AC coupler, 2.5.2b30), with its lists.
        for entry in entries:
            if entry.domain == "sensor" and any(
                entry.platform == platform and _matches(entry, key) for platform, key in PLUG_SUGGEST
            ):
                states = plug_map(hass, entry.entity_id)
                cable = entry.entity_id
                plug_states = {
                    "plugged_states": [word for word, value in states.items() if value is True],
                    "unplugged_states": [word for word, value in states.items() if value is False],
                }
                break
    switch = _best((e, _score(_words(e), SWITCH_CAR_GOOD, SWITCH_CAR_BAD)) for e in entries if e.domain == "switch")
    tracker = next((e.entity_id for e in entries if e.domain == "device_tracker"), None)
    climate = next((e.entity_id for e in entries if e.domain == "climate"), None)
    refresh = _best(
        (e, _score(_words(e), REFRESH_GOOD)) for e in entries if e.domain in ("button", "input_button", "script")
    )
    power = _best(
        (e, _score(_words(e), CAR_POWER_GOOD)) for e in entries if e.domain == "sensor" and device_class(e) == "power"
    )
    for key, value in (
        ("soc_entity", soc),
        ("target_entity", limit),
        ("connected_entity", cable),
        ("charging_entity", charging),
        ("home_entity", tracker),
        ("power_entity", power),
        ("control_entity", switch),
        ("climate_entity", climate),
        ("refresh_entity", refresh),
    ):
        if value:
            suggested[key] = value
    if switch:
        suggested["control"] = "car"
    suggested.update(plug_states)
    return suggested


def device_brand(hass: HomeAssistant, device_id: str) -> str | None:
    """The catalog brand of a device, also when its model is not in the catalog."""
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        return None
    entry_id: str | None = getattr(device, "config_entry_id", None)
    entry_ids = [entry_id] if entry_id else list(getattr(device, "config_entries", ()))
    domains = [entry.domain for eid in entry_ids if (entry := hass.config_entries.async_get_entry(eid)) is not None]
    brands = match_brands(getattr(device, "manufacturer", None), domains)
    return brands[0] if brands else None


def describe_device(hass: HomeAssistant, device_id: str) -> tuple[str | None, ChargerModel | None]:
    """The device's name and the catalog model it matches."""
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        return None, None
    # Newer Home Assistant: one config entry per device; older: a set of them.
    entry_id: str | None = getattr(device, "config_entry_id", None)
    entry_ids = [entry_id] if entry_id else list(getattr(device, "config_entries", ()))
    domains = [entry.domain for eid in entry_ids if (entry := hass.config_entries.async_get_entry(eid)) is not None]
    manufacturer: str | None = getattr(device, "manufacturer", None)
    model: str | None = getattr(device, "model", None)
    return device.name_by_user or device.name, match_model(manufacturer, model, domains)


def panel_info(config: Mapping[str, Any]) -> dict[str, Any]:
    """What the panel needs to draw a charger."""
    model = get_model(config.get("model"))
    return {
        "model": model.key if model else None,
        "model_title": model.title if model else None,
        "style": model.style if model else STYLE_BOX,
    }


# ----------------------------------------------------------------------
# How a charger's switch stops a car, and how late each integration reports (2.5.2b32, PLANREGLER regel 32).
# A stop that ends the session (OCPP's RemoteStopTransaction, Monta's stop, Zaptec's "stop charging final") is never a
# pause: the car does not start again before it is plugged in anew. Such a charger is paused at 0 A when it has a
# current, else by the car's own switch, else not at all (and Test opsætning says so).

STOP_ENDS = frozenset({"ocpp", "monta", "zaptec"})
# A switch that cuts the power (a smart plug, a relay): the car starts again when it comes back.
STOP_CUTS = frozenset({"shelly", "tasmota", "tplink", "sonoff", "tuya", "meross", "esphome", "zha"})
# How many pauses a charger's own lever takes in how many seconds (Zaptec asks for at most one change per 15 min).
PAUSE_BUDGETS: dict[str, tuple[int, float]] = {"zaptec": (1, 900.0), "peblar": (3, 600.0)}

STOP_PAUSE = "pause"
STOP_ENDS_KIND = "ends"
STOP_CUT = "cut"


def entity_platform(hass: HomeAssistant, entity_id: str | None) -> str | None:
    """The integration an entity belongs to (None: not in the registry)."""
    if not entity_id:
        return None
    entry = er.async_get(hass).async_get(entity_id)
    return entry.platform if entry is not None else None


def stop_kind(hass: HomeAssistant, entity_id: str | None) -> str | None:
    """How the switch stops a car: ``pause`` (it starts again), ``ends`` (the session is over) or ``cut`` (a relay).
    None without a switch."""
    if not entity_id:
        return None
    platform = entity_platform(hass, entity_id)
    if platform in STOP_ENDS:
        return STOP_ENDS_KIND
    if platform in STOP_CUTS:
        return STOP_CUT
    return STOP_PAUSE


def pause_budget(hass: HomeAssistant, entity_id: str | None) -> tuple[int, float] | None:
    """How many pauses the charger's own lever takes in how many seconds (None: no limit known)."""
    return PAUSE_BUDGETS.get(entity_platform(hass, entity_id) or "")


# How soon a change reaches Home Assistant, worst case, per integration: (lag s, push). A push source with a lag of at
# most 30 s is "live"; anything slower is polled. Where an integration reports slower at night or asleep, the slower
# figure is the third value (Test opsætning: "melder sig langsommere i nogle tilstande"). Sources: cars.md and
# chargers.md of the analysis (2.5.2b32). Unknown integrations: live, 5 s (what a template or an automation gives).
LAGS: dict[str, tuple[float, bool, float | None]] = {
    # Cars
    "teslemetry": (5.0, True, None),
    "tessie": (10.0, False, None),
    "tesla_fleet": (600.0, False, None),
    "tesla_custom": (660.0, False, None),
    "teslamate": (60.0, True, None),
    "mbapi2020": (5.0, True, 180.0),
    "myskoda": (300.0, False, None),
    "skodaconnect": (300.0, False, None),
    "volvo": (120.0, False, None),
    "renault": (420.0, False, None),
    "smart": (300.0, False, None),
    "nissan_leaf": (600.0, False, None),
    "toyota": (360.0, False, None),
    "kia_uvo": (1800.0, False, None),
    "hyundai_kia_connect": (1800.0, False, None),
    "audiconnect": (900.0, False, None),
    "porscheconnect": (1920.0, False, None),
    "polestar_api": (60.0, False, None),
    "stellantis_vehicles": (60.0, False, 600.0),
    "mg_saic": (600.0, False, None),
    "bmw_connected_drive": (300.0, False, None),
    "bmw_cardata": (300.0, True, 1800.0),
    "volkswagencarnet": (300.0, False, None),
    "ford": (60.0, True, None),
    "ovms": (10.0, True, None),
    # Chargers
    "easee": (60.0, True, None),
    "zaptec": (600.0, False, None),
    "wallbox": (90.0, False, None),
    "monta": (3600.0, False, None),
    "goecharger": (20.0, False, None),
    "goecharger_api2": (5.0, True, None),
    "ocpp": (5.0, True, None),
    "ohme": (30.0, False, None),
    "podpoint": (300.0, False, None),
    "myenergi": (60.0, False, None),
    "keba": (5.0, False, None),
    "alfen_wallbox": (20.0, False, None),
    "peblar": (10.0, True, None),
    "tesla_wall_connector": (30.0, False, None),
    "nrgkick": (30.0, False, None),
    "v2c": (5.0, False, None),
    "openevse": (5.0, True, None),
    "chargeamps": (30.0, False, None),
    "mqtt": (10.0, True, None),
}
DEFAULT_LAG: tuple[float, bool, float | None] = (5.0, True, None)


def entity_lag(hass: HomeAssistant, entity_id: str | None) -> tuple[float, bool, float | None]:
    """How late the entity's integration reports: (lag s, push, slower lag in some modes or None)."""
    return LAGS.get(entity_platform(hass, entity_id) or "", DEFAULT_LAG)
