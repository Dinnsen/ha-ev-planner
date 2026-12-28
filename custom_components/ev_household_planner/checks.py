"""Settings checks: combinations EV Planner knows go wrong, each found with one tap to put it right.

Each finding is a small yellow card in the app with one line, one button and "Skjul". The fix goes
through the settings EV Planner already has (the car's own limit, a car's setting, a place's
setting), and can be undone for a moment after. A hidden finding comes back when its figures change.

The rules are the same as the repair issues' where both exist (the price sensor), so the two never
disagree. Learning (the battery's size, whether the house meter counts the car) adds its own here.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import hashlib
import json
import logging
import math
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .catalog import (
    MODELS_BY_KEY,
    device_brand,
    guess_plugged,
    plug_map,
    plug_state_known,
    states_list,
    suggest_entities,
    suggest_vehicle_entities,
    word_of,
)
from .const import (
    CHARGER_AUTO,
    CONF_CHARGER,
    CONF_CONNECTED_ENTITY,
    CONF_COUNTRY,
    CONF_CURRENT_ENTITY,
    CONF_ENERGY_ENTITY,
    CONF_MODEL,
    CONF_PLUGGED_STATES,
    CONF_POWER_ENTITY,
    CONF_PRICE_ENTITY,
    CONF_SUPPLY_GUARD,
    CONF_SWITCH_ENTITY,
    CONF_UNPLUGGED_STATES,
    COUNTRY_DENMARK,
    DOMAIN,
    MODE_OFF,
    SET_CAPACITY,
    SET_USE_EARLIEST_START,
)
from .stromligning import current_only, daily_sensor, is_stromligning

if TYPE_CHECKING:
    from .household import Household
    from .vehicle import Vehicle

_LOGGER = logging.getLogger(__name__)

STORAGE_KEY = f"{DOMAIN}.{{entry_id}}.checks"
SOC_SILENT = timedelta(hours=24)
# The battery's size: from how many charges, and how far off before it is suggested.
CAPACITY_MIN_COUNT = 3
CAPACITY_OFF = 0.08
# The states a plug sensor has shown this far back are checked (2.5.2b30).
PLUG_SEEN_DAYS = timedelta(days=7)
# How long a fix can be undone.
UNDO_FOR = timedelta(minutes=2)
# A fix that reloads the household (a charger's entity) keeps its undo here, past the reload.
UNDO_KEY = f"{DOMAIN}_checks_undo"

Finding = dict[str, Any]


def finding(key: str, subject: str | None, values: dict[str, Any], fix: dict[str, Any] | None = None) -> Finding:
    """One finding: what (key, for a car or a place), its figures, and the fix (or None: only explained)."""
    return {
        "id": f"{key}:{subject or ''}",
        "key": key,
        "subject": subject,
        "vars": {k: v for k, v in values.items() if v is not None},
        "fix": fix,
    }


def fingerprint(item: Finding) -> str:
    """The finding's figures as a short hash: a hidden finding comes back when they change.

    A finding whose figures drift a little all the time (a learned battery size) says what counts in "same".
    """
    same = item.get("same")
    text = json.dumps(same if same is not None else [item["vars"], item["fix"]], sort_keys=True, default=str)
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def _seen(state: State) -> datetime:
    reported = getattr(state, "last_reported", None)
    return max(state.last_updated, reported) if isinstance(reported, datetime) else state.last_updated


def _settable(entity: str | None) -> bool:
    return bool(entity) and str(entity).split(".", 1)[0] in ("number", "input_number")


def check_limit(household: Household, vehicle: Vehicle, now: datetime) -> list[Finding]:
    """The car's own limit is below what EV Planner aims for: the car stops at its limit."""
    limit, target = vehicle.target_from_car, vehicle.target
    if limit is None or vehicle.mode == MODE_OFF or target <= limit + 0.5 or vehicle.limit_pending:
        return []  # (raised by EV Planner itself when the stay for the departure starts: 2.5.2b39)
    values = {"car": vehicle.name, "limit": round(limit), "target": round(target)}
    if not _settable(vehicle.target_entity) or not household.car_target_steps(vehicle):
        return [finding("limit_low", vehicle.vehicle_id, values)]
    wanted = household.car_target_value(vehicle, target)
    return [
        finding(
            "limit_low", vehicle.vehicle_id, {**values, "to": round(wanted)}, {"kind": "car_limit", "value": wanted}
        )
    ]


def check_window(household: Household, vehicle: Vehicle, now: datetime) -> list[Finding]:
    """The plan cannot reach its target in time because of the earliest start: start earlier."""
    plan = vehicle.plan
    start = vehicle.earliest_start
    short = (plan is not None and plan.short) or getattr(vehicle, "plan_error", None) == "no_window"
    if not short or start is None or vehicle.connected is not True:
        return []
    return [
        finding(
            "window_short",
            vehicle.vehicle_id,
            {"car": vehicle.name, "time": start.strftime("%H:%M")},
            {"kind": "vehicle", "changes": {SET_USE_EARLIEST_START: False}},
        )
    ]


def check_soc(household: Household, vehicle: Vehicle, now: datetime) -> list[Finding]:
    """The battery sensor has said nothing for a day: the plan goes by an old level."""
    entity = vehicle.soc_entity
    state = household.hass.states.get(entity) if entity else None
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return []
    hours = (now - _seen(state)).total_seconds() / 3600
    if hours < SOC_SILENT.total_seconds() / 3600:
        return []
    return [finding("soc_silent", vehicle.vehicle_id, {"car": vehicle.name, "hours": round(hours)})]


def check_prices(household: Household, now: datetime) -> list[Finding]:
    """No price sensor (the same rule as the repair issue): to the setup."""
    if household.hass.states.get(household.price_entity) is not None:
        return []
    return [finding("no_prices", None, {}, {"kind": "open_setup"})]


def check_fuse(household: Household, now: datetime) -> list[Finding]:
    """A charger can draw more than the fuse and the guard is off: turn the guard on (it has a meter)."""
    out = []
    for site_id, supply in household.supplies.items():
        if not supply.active or supply.config.get(CONF_SUPPLY_GUARD) or not supply.meters:
            continue
        top = 0.0
        for vehicle in supply.cars():
            entity = supply.current_entity(vehicle)
            state = household.hass.states.get(entity) if entity else None
            high = state.attributes.get("max") if state is not None else None
            if isinstance(high, int | float):
                top = max(top, float(high))
        if top > supply.limit:
            name = supply.site.name if supply.site is not None else None
            out.append(
                finding(
                    "fuse_over",
                    site_id,
                    {"place": name, "amps": round(top), "fuse": round(supply.limit)},
                    {"kind": "place", "site": site_id, "changes": {CONF_SUPPLY_GUARD: True}},
                )
            )
    return out


def check_capacity(household: Household, vehicle: Vehicle, now: datetime) -> list[Finding]:
    """The charges show another battery size than the car is planned with (2.5.0b76): suggested, never set by itself.

    From three charges on, and more than 8 % off. A hidden finding comes back only when the estimate moves on by more
    than 5 %.
    """
    if vehicle.capacity_from_car is not None and vehicle.capacity_from_car > 0:
        return []  # the car says its own size
    learned = vehicle.capacity_learned
    if learned is None:
        return []
    kwh, count = learned
    have = vehicle.capacity
    if count < CAPACITY_MIN_COUNT or have <= 0 or abs(kwh - have) / have <= CAPACITY_OFF:
        return []
    item = finding(
        "capacity",
        vehicle.vehicle_id,
        {"car": vehicle.name, "kwh": round(kwh), "have": round(have), "n": count},
        {"kind": "vehicle", "changes": {SET_CAPACITY: kwh}},
    )
    # Hidden, it stays hidden until the estimate has moved on by more than 5 % (or the car's size is changed).
    item["same"] = ["capacity", round(math.log(kwh) / math.log(1.05)), round(have)]
    return [item]


def _status_words(entry: er.RegistryEntry) -> str:
    return " ".join(
        str(part).casefold()
        for part in (entry.translation_key, entry.original_name, entry.name, entry.entity_id)
        if part
    )


def _is_connector_status(entry: er.RegistryEntry) -> bool:
    words = _status_words(entry)
    return "status" in words and "connector" in words


def check_charger_status(household: Household, now: datetime) -> list[Finding]:
    """An OCPP charger read by the charge point's "Status", not the cable's "Status Connector" (2.5.0b114).

    The charge point's status stays "Available" with a car in the cable (an ABB Terra AC does), so the car is taken
    to be at another charger. The connector's status is the cable's: one tap sets it, as the setup would have.
    Only for the OCPP integration, and only with one connector status on the charger (or its connector).
    """
    registry = er.async_get(household.hass)
    devices = dr.async_get(household.hass)
    out = []
    for charger_id, charger in household.chargers.items():
        entity_id = charger.connected_entity
        entry = registry.async_get(entity_id) if entity_id else None
        if entry is None or entry.platform != "ocpp" or entry.domain != "sensor" or entry.device_id is None:
            continue
        if _is_connector_status(entry):
            continue
        parent = devices.async_get(entry.device_id)
        ids = {entry.device_id} | {
            device.id
            for config_entry_id in (parent.config_entries if parent is not None else ())
            for device in dr.async_entries_for_config_entry(devices, config_entry_id)
            if device.via_device_id == entry.device_id
        }
        found = [
            other
            for device_id in ids
            for other in er.async_entries_for_device(registry, device_id)
            if other.domain == "sensor"
            and other.platform == "ocpp"
            and other.entity_id != entity_id
            and not other.disabled_by
            and _is_connector_status(other)
        ]
        if len(found) != 1:
            continue
        better = found[0]
        out.append(
            finding(
                "charger_status",
                charger_id,
                {
                    "charger": charger.name,
                    "now": entry.name or entry.original_name or entity_id,
                    "better": better.name or better.original_name or better.entity_id,
                },
                {"kind": "charger", "changes": {CONF_CONNECTED_ENTITY: better.entity_id}},
            )
        )
    return out


def check_charger_plug(household: Household, now: datetime) -> list[Finding]:
    """A charger with no sensor for a car in the cable, while its own device in Home Assistant has one (2.5.2b25).

    Without it EV Planner cannot see the charger stand empty, so a car charging at home at a charger EV Planner does
    not have (a Clever box) was taken to be at this one, and paused and started by its plan (support #10). One tap
    sets the sensor, as the setup would have: the same guess as the setup's (``suggest_entities``).
    """
    registry = er.async_get(household.hass)
    out = []
    for charger_id, charger in household.chargers.items():
        if charger.connected_entity:
            continue
        devices = {
            entry.device_id
            for key in (CONF_SWITCH_ENTITY, CONF_POWER_ENTITY, CONF_ENERGY_ENTITY, CONF_CURRENT_ENTITY)
            if (entity_id := charger.config.get(key))
            and (entry := registry.async_get(entity_id)) is not None
            and entry.device_id is not None
        }
        if len(devices) != 1:
            continue
        device_id = next(iter(devices))
        model = MODELS_BY_KEY.get(str(charger.config.get(CONF_MODEL) or ""))
        guess = suggest_entities(household.hass, device_id, model, device_brand(household.hass, device_id))
        plug = guess.get(CONF_CONNECTED_ENTITY)
        if not plug:
            continue
        changes: dict[str, Any] = {CONF_CONNECTED_ENTITY: plug}
        for key in (CONF_PLUGGED_STATES, CONF_UNPLUGGED_STATES):
            if guess.get(key):
                changes[key] = list(guess[key])
        entry = registry.async_get(plug)
        out.append(
            finding(
                "charger_plug",
                charger_id,
                {"charger": charger.name, "better": (entry.name or entry.original_name or plug) if entry else plug},
                {"kind": "charger", "changes": changes},
            )
        )
    return out


def unknown_plug_states(household: Household, owner: Any, entity_id: str | None) -> list[str]:
    """The states a car's or a charger's plug sensor can have (its options) or has had (the last 7 days, and now) that
    EV Planner does not know: on neither of its lists, no fault, and nothing its integration says (2.5.2b30)."""
    if not entity_id:
        return []
    hass = household.hass
    entry = er.async_get(hass).async_get(entity_id)
    words = [str(o) for o in ((entry.capabilities or {}).get("options") or [] if entry is not None else [])]
    since = dt_util.now() - PLUG_SEEN_DAYS
    for word, at in ((getattr(household, "plug_seen", None) or {}).get(entity_id) or {}).items():
        moment = dt_util.parse_datetime(at) if isinstance(at, str) else None
        if moment is not None and moment >= since:
            words.append(word)
    state = hass.states.get(entity_id)
    if state is not None and state.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        words.append(state.state)
    known = plug_map(hass, entity_id)
    out: list[str] = []
    for item in words:
        word = word_of(item)
        if word not in out and not plug_state_known(word, owner.plugged_states, owner.unplugged_states, known):
            out.append(word)
    return sorted(out)


def _plug_fix(owner: Any, unknown: list[str]) -> dict[str, Any]:
    """The lists with the unknown states added: "no car" by their words, else "plugged in" (as they were read)."""
    changes: dict[str, Any] = {}
    plugged = [word for word in unknown if guess_plugged(word)]
    unplugged = [word for word in unknown if not guess_plugged(word)]
    if plugged:
        changes[CONF_PLUGGED_STATES] = [*states_list(owner.config.get(CONF_PLUGGED_STATES)), *plugged]
    if unplugged:
        before = owner.unplugged_states
        changes[CONF_UNPLUGGED_STATES] = [*(before if isinstance(before, list) else sorted(before)), *unplugged]
    return changes


def check_charger_plug_states(household: Household, now: datetime) -> list[Finding]:
    """A charger's plug sensor shows a state EV Planner does not know (2.5.2b30): one tap puts each on its list."""
    out = []
    for charger_id, charger in household.chargers.items():
        unknown = unknown_plug_states(household, charger, charger.connected_entity)
        if unknown:
            out.append(
                finding(
                    "charger_plug_states",
                    charger_id,
                    {"charger": charger.name, "states": ", ".join(unknown)},
                    {"kind": "charger", "changes": _plug_fix(charger, unknown)},
                )
            )
    return out


def check_car_plug_states(household: Household, vehicle: Vehicle, now: datetime) -> list[Finding]:
    """The car's plug sensor shows a state EV Planner does not know (2.5.2b30): one tap puts each on its list."""
    unknown = unknown_plug_states(household, vehicle, vehicle.connected_entity)
    if not unknown:
        return []
    return [
        finding(
            "car_plug_states",
            vehicle.vehicle_id,
            {"car": vehicle.name, "states": ", ".join(unknown)},
            {"kind": "car_setup", "changes": _plug_fix(vehicle, unknown)},
        )
    ]


def check_car_plug(household: Household, vehicle: Vehicle, now: datetime) -> list[Finding]:
    """A car with no plug sensor, while its own device in Home Assistant has one (2.5.2b30): the Mercedes' AC coupler
    ("0" plugged in, "2" not, "1" the cable in the car only). One tap sets it with its lists, as the setup would."""
    if vehicle.connected_entity:
        return []
    registry = er.async_get(household.hass)
    devices = {
        entry.device_id
        for entity_id in vehicle.watched_entities()
        if (entry := registry.async_get(entity_id)) is not None and entry.device_id is not None
    }
    if len(devices) != 1:
        return []
    guess = suggest_vehicle_entities(household.hass, next(iter(devices)))
    plug = guess.get(CONF_CONNECTED_ENTITY)
    if not plug:
        return []
    changes: dict[str, Any] = {CONF_CONNECTED_ENTITY: plug}
    for key in (CONF_PLUGGED_STATES, CONF_UNPLUGGED_STATES):
        if guess.get(key):
            changes[key] = list(guess[key])
    return [
        finding(
            "car_plug",
            vehicle.vehicle_id,
            {"car": vehicle.name, "better": _name(household, plug)},
            {"kind": "car_setup", "changes": changes},
        )
    ]


def check_price_today_only(household: Household, now: datetime) -> list[Finding]:
    """Strømligning's "current price" has today only, so no night to plan in (2.5.2b3).

    Its "daily prices" have today and tomorrow: one tap uses them when Strømligning has them on, as the setup would.
    Without them on, the card says where to turn them on.
    """
    entity = household.price_entity
    current, daily = current_only(household.hass, entity)
    if not current:
        return []
    now_name = _name(household, entity)
    if daily is None:
        return [finding("price_daily_off", None, {"now": now_name})]
    return [
        finding(
            "price_today_only",
            None,
            {"now": now_name, "better": _name(household, daily)},
            {"kind": "price", "changes": {CONF_PRICE_ENTITY: daily}},
        )
    ]


def check_use_stromligning(household: Household, now: datetime) -> list[Finding]:
    """In Denmark, Strømligning is recommended (the owner 13/12, 2.5.2b27).

    It gives the whole price as on the bill, and its forecast for the coming days came near the price (8-14/12: off
    by 0.3 kr. an hour on average, against Energi Data Service's 0.9 kr. and 1.2 kr. too low at night). Set up: one tap
    uses its daily prices, and Fortryd puts the old sensor back. Not set up: the card says so, with no button. Both
    can be hidden. Nothing is changed by itself (rule 0).
    """
    entity = household.price_entity
    country = str(household.config.get(CONF_COUNTRY) or COUNTRY_DENMARK)
    if country.lower() != COUNTRY_DENMARK.lower() or is_stromligning(household.hass, entity):
        return []
    # Strømligning's current price (today only) has a card of its own (check_price_today_only).
    now_name = _name(household, entity)
    daily = daily_sensor(household.hass)
    if daily is None or not household.hass.states.get(daily):
        return [finding("use_stromligning_get", None, {"now": now_name})]
    return [
        finding(
            "use_stromligning",
            None,
            {"now": now_name, "better": _name(household, daily)},
            {"kind": "price", "changes": {CONF_PRICE_ENTITY: daily}},
        )
    ]


# EV Planner loads its cards itself from here; a dashboard resource elsewhere with its cards in it is an old copy (#50).
OWN_STATIC = "/ev_household_planner_static/"
CARD_FILES = ("ev-planner-cards", "ev_household_planner", "ev-planner-panel")


def old_card_urls(items: Any) -> list[str]:
    """The dashboard resources that load a copy of EV Planner's cards from anywhere but EV Planner itself."""
    out = []
    for item in items or ():
        url = str((item or {}).get("url") or "") if isinstance(item, dict) else ""
        path = url.split("?")[0].lower()
        if any(name in path for name in CARD_FILES) and OWN_STATIC not in path:
            out.append(url)
    return out


def check_old_cards(household: Household, now: datetime) -> list[Finding]:
    """An old copy of the cards added as a dashboard resource: it can load first and leave the cards empty (#50)."""
    try:
        resources = getattr(household.hass.data.get("lovelace"), "resources", None)
        if resources is None or getattr(resources, "loaded", True) is False:
            return []
        urls = old_card_urls(resources.async_items())
    except Exception:  # Home Assistant's own dashboards: they never break the checks
        return []
    return [finding("old_cards", url, {"url": url}) for url in urls]


def _name(household: Household, entity_id: str) -> str:
    state = household.hass.states.get(entity_id)
    entry = er.async_get(household.hass).async_get(entity_id)
    if state is not None and state.name:
        return str(state.name)
    if entry is not None:
        return str(entry.name or entry.original_name or entity_id)
    return entity_id


def check_fixed_charger(household: Household, vehicle: Vehicle, now: datetime) -> list[Finding]:
    """The car is set to one charger and was plugged in at another at the same place (2.5.2b35, Frank EVP-UXAM).

    EV Planner then steered the empty charger and left the car's own alone. "Find selv" lets it find the charger
    each time, as with two chargers it should."""
    other = household.wrong_charger_now(vehicle, now)
    fixed = household.chargers.get(vehicle.fixed_charger or "")
    if other is None or fixed is None:
        return []
    return [
        finding(
            "fixed_charger",
            vehicle.vehicle_id,
            {"car": vehicle.name, "charger": fixed.name, "other": other.name},
            {"kind": "car_setup", "changes": {CONF_CHARGER: CHARGER_AUTO}},
        )
    ]


CAR_CHECKS: tuple[Callable[[Household, Vehicle, datetime], list[Finding]], ...] = (
    check_limit,
    check_window,
    check_soc,
    check_capacity,
    check_car_plug_states,
    check_car_plug,
    check_fixed_charger,
)
HOUSE_CHECKS: tuple[Callable[[Household, datetime], list[Finding]], ...] = (
    check_prices,
    check_price_today_only,
    check_use_stromligning,
    check_old_cards,
    check_fuse,
    check_charger_status,
    check_charger_plug,
    check_charger_plug_states,
)


def find(household: Household, now: datetime) -> list[Finding]:
    """Everything that is wrong now, the household's first, then each car's."""
    out: list[Finding] = []
    for house_check in HOUSE_CHECKS:
        out.extend(house_check(household, now))
    for vehicle in household.vehicles.values():
        for car_check in CAR_CHECKS:
            out.extend(car_check(household, vehicle, now))
    for extra in household.checks.extra(now):
        out.append(extra)
    return out


class Checks:
    """The findings the household hides, the last fix (to undo), and the findings learning adds."""

    def __init__(self, household: Household) -> None:
        self.household = household
        self.hass: HomeAssistant = household.hass
        self._store: Store[dict[str, Any]] = Store(
            self.hass, 1, STORAGE_KEY.format(entry_id=household.config_entry.entry_id)
        )
        self.hidden: dict[str, str] = {}
        # The last fix: the finding's id, how to put it back, and until when.
        self._undo: tuple[str, dict[str, Any], datetime] | None = None
        # Findings from elsewhere (learning): a function of now that gives them.
        self.sources: list[Callable[[datetime], list[Finding]]] = []
        # A charger's fix reloads the household (once or more): its undo was kept for this entry until used or past
        # (2.5.0b114).
        kept = self.hass.data.get(UNDO_KEY, {}).get(household.config_entry.entry_id)
        if kept is not None and kept[2] >= dt_util.now():
            self._undo = kept

    async def async_load(self) -> None:
        try:
            stored = await self._store.async_load()
        except Exception:
            stored = None
        if isinstance(stored, dict) and isinstance(stored.get("hidden"), dict):
            self.hidden = {str(k): str(v) for k, v in stored["hidden"].items()}

    async def async_remove(self) -> None:
        await self._store.async_remove()

    def extra(self, now: datetime) -> list[Finding]:
        out: list[Finding] = []
        for source in self.sources:
            try:
                out.extend(source(now))
            except Exception as err:  # a source must never cost the others
                _LOGGER.debug("A check source failed: %s", err)
        return out

    def shown(self, now: datetime | None = None) -> list[Finding]:
        """The findings for the app: those not hidden, or hidden with other figures than now."""
        now = now or dt_util.now()
        try:
            items = find(self.household, now)
        except Exception as err:  # the checks must never cost the panel
            _LOGGER.debug("The checks failed: %s", err)
            return []
        out = []
        for item in items:
            if self.hidden.get(item["id"]) == fingerprint(item):
                continue
            out.append(item)
        return out

    def _get(self, finding_id: str) -> Finding:
        for item in find(self.household, dt_util.now()):
            if item["id"] == finding_id:
                return item
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="finding_not_found")

    async def async_hide(self, finding_id: str) -> None:
        item = self._get(finding_id)
        self.hidden[finding_id] = fingerprint(item)
        await self._store.async_save({"hidden": self.hidden})
        self.household.async_update_listeners()

    async def async_fix(self, finding_id: str) -> bool:
        """Put it right with the finding's fix; True when it can be undone."""
        item = self._get(finding_id)
        fix = item.get("fix")
        if not fix or fix.get("kind") == "open_setup":
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="finding_no_fix")
        household = self.household
        now = dt_util.now()
        kind = fix["kind"]
        undo: dict[str, Any] | None = None
        if kind == "car_limit":
            vehicle = household.vehicles[str(item["subject"])]
            before = vehicle.target_from_car
            await household._async_set_car_target(vehicle, float(fix["value"]))
            undo = {"kind": "car_limit", "vehicle": vehicle.vehicle_id, "value": before} if before is not None else None
        elif kind == "vehicle":
            vehicle = household.vehicles[str(item["subject"])]
            changes = dict(fix["changes"])
            before_values = {key: vehicle.settings.get(key) for key in changes}
            await household.async_set_vehicle(vehicle.vehicle_id, changes)
            undo = {"kind": "vehicle", "vehicle": vehicle.vehicle_id, "changes": before_values}
        elif kind == "place":
            places = {str(k): dict(v) for k, v in (household.settings.get("places") or {}).items()}
            before_places = {k: dict(v) for k, v in places.items()}
            places.setdefault(str(fix["site"]), {}).update(fix["changes"])
            await household.async_update_settings({"places": places})
            undo = {"kind": "place", "places": before_places}
        elif kind in ("charger", "car_setup"):
            undo = self._set_charger(str(item["subject"]), dict(fix["changes"]), now)
        elif kind == "price":
            undo = self._set_price(str(fix["changes"][CONF_PRICE_ENTITY]), now)
        household.events.add(now, "fix", key=item["key"], vehicle=item["vars"].get("car"))
        self._undo = (finding_id, undo, now + UNDO_FOR) if undo else None
        kept = self.hass.data.setdefault(UNDO_KEY, {})
        if kind in ("charger", "car_setup", "price") and self._undo is not None:
            # The household reloads with the charger's new entity: the undo is kept past it.
            kept[household.config_entry.entry_id] = self._undo
        else:
            kept.pop(household.config_entry.entry_id, None)
        household.async_update_listeners()
        return undo is not None

    def _set_charger(self, charger_id: str, changes: dict[str, Any], now: datetime) -> dict[str, Any] | None:
        """A charger's (or a car's) setup changed as the setup would (its subentry): the household reloads with it."""
        entry = self.household.config_entry
        subentry = entry.subentries.get(charger_id)
        if subentry is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="finding_not_found")
        before = {key: subentry.data.get(key) for key in changes}
        self.household.events.add(
            now,
            "charger_entity",
            charger=subentry.title,
            old=before.get(CONF_CONNECTED_ENTITY),
            new=changes.get(CONF_CONNECTED_ENTITY),
        )
        self.hass.config_entries.async_update_subentry(entry, subentry, data={**subentry.data, **changes})
        return {"kind": "charger", "charger": charger_id, "changes": before}

    def _set_price(self, entity_id: str, now: datetime) -> dict[str, Any]:
        """The household's price sensor changed as the setup would: the household reloads with it."""
        entry = self.household.config_entry
        before = self.household.price_entity
        self.household.events.add(now, "price_entity", old=before, new=entity_id)
        self.hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, CONF_PRICE_ENTITY: entity_id},
            options={k: v for k, v in entry.options.items() if k != CONF_PRICE_ENTITY},
        )
        return {"kind": "price", "entity": before}

    async def async_undo(self, finding_id: str) -> None:
        """Put back what the last fix changed (within two minutes)."""
        if self._undo is None:
            # A charger's fix reloaded the household after this one was made: its undo was kept (2.5.0b114).
            self._undo = self.hass.data.get(UNDO_KEY, {}).get(self.household.config_entry.entry_id)
        if self._undo is None or self._undo[0] != finding_id or self._undo[2] < dt_util.now():
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="finding_no_undo")
        undo = self._undo[1]
        self._undo = None
        household = self.household
        if undo["kind"] == "car_limit":
            await household._async_set_car_target(household.vehicles[undo["vehicle"]], float(undo["value"]))
        elif undo["kind"] == "vehicle":
            await household.async_set_vehicle(undo["vehicle"], undo["changes"])
        elif undo["kind"] == "place":
            await household.async_update_settings({"places": undo["places"]})
        elif undo["kind"] == "charger":
            self.hass.data.get(UNDO_KEY, {}).pop(household.config_entry.entry_id, None)
            self._set_charger(undo["charger"], undo["changes"], dt_util.now())
        elif undo["kind"] == "price":
            self.hass.data.get(UNDO_KEY, {}).pop(household.config_entry.entry_id, None)
            self._set_price(undo["entity"], dt_util.now())
        household.events.add(dt_util.now(), "fix", key=f"undo {finding_id.split(':', 1)[0]}")
        household.async_update_listeners()
