"""The support export: everything EV Planner knows and used, in one file.

The settings of the household and of every car, charger and place; what the panel shows; what is
stored (plans, history, what was learned about each car, the house and the sun); the events of the
last week and the integration's log lines; and every entity EV Planner reads or controls, and its
own, with their attributes now and their history. Locations, number plates, VINs and keys are left
out, so the file can be sent with a question.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import re
from typing import TYPE_CHECKING, Any

from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .const import DOMAIN, REDACT_KEYS
from .events import LOG_CAPTURE, PACKAGE_LOGGER
from .timeline import TIMELINE_HOURS, lines as timeline_lines

if TYPE_CHECKING:
    from .household import Household

_LOGGER = logging.getLogger(__name__)

HISTORY_HOURS = 48
HISTORY_POINTS = 3000
ENTITY_ID = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
REDACTED = "**REDACTED**"
# Keys whose values are never written: where someone is, who the car is, and keys to services.
SECRET_KEYS = {
    *REDACT_KEYS,
    "latitude",
    "longitude",
    "gps_accuracy",
    "altitude",
    "location",
    "address",
    "street",
    "postal_code",
    "zip",
    "registration",
    "license_plate",
    "vin",
    "api_key",
    "token",
    "access_token",
    "refresh_token",
    "password",
    "secret",
    "user_id",
    "device_trackers",
    "calendar_trip",
    "calendar_summary",
}
# Where a car or a person is: at home or not is kept (the plan depends on it), a zone's name is not.
PLACE_DOMAINS = ("device_tracker", "person")
PLACE_STATES = ("home", "not_home", "unknown", "unavailable")
ELSEWHERE = "not_home (a zone)"


def _place(entity_id: str, value: str) -> str:
    """A tracker's state without the name of the zone it is in."""
    if entity_id.split(".", 1)[0] in PLACE_DOMAINS and value not in PLACE_STATES:
        return ELSEWHERE
    return value


def _events(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The event log without what a calendar event is called (its time and target are kept)."""
    out = []
    for item in items:
        if item.get("kind") == "calendar" and item.get("title"):
            item = {**item, "title": REDACTED}
        out.append(redact(item))
    return out


def _panel(state: dict[str, Any]) -> dict[str, Any]:
    """The panel's state without the calendar events' names."""
    cleaned: dict[str, Any] = redact(state)
    for vehicle in cleaned.get("vehicles") or []:
        calendar = vehicle.get("calendar") if isinstance(vehicle, dict) else None
        if isinstance(calendar, dict) and calendar.get("summary"):
            calendar["summary"] = REDACTED
    return cleaned


def redact(value: Any) -> Any:
    """``value`` with the secret keys' values left out, at any depth."""
    if isinstance(value, dict):
        return {
            key: (REDACTED if str(key).lower() in SECRET_KEYS and item not in (None, "", []) else redact(item))
            for key, item in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact(item) for item in value]
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, set):
        return sorted(redact(item) for item in value)
    if value is None or isinstance(value, str | int | float | bool):
        return value
    return str(value)


def _entity_ids(value: Any, found: set[str]) -> None:
    """Every entity id among the settings (at any depth)."""
    if isinstance(value, str):
        if ENTITY_ID.match(value) and not value.startswith(("notify.", "mobile_app_")):
            found.add(value)
    elif isinstance(value, dict):
        for item in value.values():
            _entity_ids(item, found)
    elif isinstance(value, list | tuple | set):
        for item in value:
            _entity_ids(item, found)


def used_entities(hass: HomeAssistant, household: Household) -> list[str]:
    """The entities EV Planner reads or controls: everything named in its settings, that exists."""
    found: set[str] = set()
    entry = household.config_entry
    _entity_ids(dict(entry.data), found)
    _entity_ids(dict(entry.options), found)
    for subentry in entry.subentries.values():
        _entity_ids(dict(subentry.data), found)
    for vehicle in household.vehicles.values():
        _entity_ids(vehicle.settings, found)
    for site in household.sites.values():
        _entity_ids(site.data, found)
    return sorted(entity for entity in found if hass.states.get(entity) is not None)


def own_entities(hass: HomeAssistant, household: Household) -> list[str]:
    registry = er.async_get(hass)
    return sorted(
        entry.entity_id for entry in er.async_entries_for_config_entry(registry, household.config_entry.entry_id)
    )


# Entities whose state itself is private: a number plate, a VIN, an address or a position.
SECRET_ENTITY = re.compile(r"(plate|vin\b|_vin|license|registration|address|latitude|longitude|position|gps)")


def secret_entity(entity_id: str) -> bool:
    return bool(SECRET_ENTITY.search(entity_id.split(".", 1)[-1]))


def _state(state: State | None) -> dict[str, Any] | None:
    if state is None:
        return None
    if secret_entity(state.entity_id):
        return {"state": REDACTED, "last_changed": state.last_changed.isoformat()}
    attributes = dict(state.attributes)
    if state.domain in ("device_tracker", "person", "zone"):
        attributes = {key: value for key, value in attributes.items() if key in ("source_type", "friendly_name")}
    return {
        "state": _place(state.entity_id, state.state),
        "attributes": redact(attributes),
        "last_changed": state.last_changed.isoformat(),
        "last_updated": state.last_updated.isoformat(),
    }


def _thin(rows: list[tuple[datetime, str]]) -> list[list[str]]:
    """The history with one value a minute at most (the last), and no repeats.

    A number that went higher within the minute than where it ended keeps its peak too: a meter's
    short burst is what the guard acted on, and must be seen in the export.
    """
    by_minute: dict[datetime, list[tuple[datetime, str]]] = {}
    for moment, value in rows:
        by_minute.setdefault(moment.replace(second=0, microsecond=0), []).append((moment, value))
    picked: list[tuple[datetime, str]] = []
    for minute in sorted(by_minute):
        items = by_minute[minute]
        last = items[-1]
        numbers = [(float(value), moment, value) for moment, value in items if _is_number(value)]
        if numbers and _is_number(last[1]):
            top = max(numbers, key=lambda item: item[0])
            if top[0] > float(last[1]) and top[1] != last[0]:
                picked.append((top[1], top[2]))
        picked.append(last)
    out: list[list[str]] = []
    for moment, value in picked:
        if out and out[-1][1] == value:
            continue
        out.append([moment.isoformat(timespec="seconds"), value])
    return out[-HISTORY_POINTS:]


def _is_number(value: str) -> bool:
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


async def async_history(
    hass: HomeAssistant, entity_ids: list[str], start: datetime, end: datetime
) -> dict[str, list[list[str]]] | str:
    """Each entity's states between ``start`` and ``end`` (or why there are none)."""
    if not entity_ids:
        return {}
    try:
        from homeassistant.components.recorder import get_instance, history

        result: dict[str, list[Any]] = await get_instance(hass).async_add_executor_job(
            lambda: history.get_significant_states(
                hass,
                start,
                end,
                entity_ids,
                include_start_time_state=True,
                significant_changes_only=False,  # every change, not only the significant ones
                minimal_response=True,
                no_attributes=True,
            )
        )
    except Exception as err:
        _LOGGER.debug("No history for the support export: %s", err)
        return f"no history: {err}"
    out: dict[str, list[list[str]]] = {}
    for entity_id, states in (result or {}).items():
        rows: list[tuple[datetime, str]] = []
        for item in states:
            if isinstance(item, State):
                rows.append((item.last_changed, item.state))
            elif isinstance(item, dict):
                moment = item.get("last_changed") or item.get("lu") or item.get("last_updated")
                if isinstance(moment, int | float):
                    moment = dt_util.utc_from_timestamp(moment)
                elif isinstance(moment, str):
                    moment = dt_util.parse_datetime(moment)
                value = item.get("state", item.get("s"))
                if isinstance(moment, datetime) and value is not None:
                    rows.append((moment, str(value)))
        rows = [(moment, _place(entity_id, value)) for moment, value in rows]
        out[entity_id] = [[at, REDACTED] for at, _value in _thin(rows)] if secret_entity(entity_id) else _thin(rows)
    return out


MAP_DAYS = 10


async def async_map_counts(hass: HomeAssistant, household: Household, now: datetime) -> dict[str, Any]:
    """What the map in Insight has to draw from, per car: counts only, never a place or a position."""
    start = now - timedelta(days=MAP_DAYS)
    summary = household.insight.summary().get("cars") or {}
    trackers = {vid: (car.get("sources") or {}).get("tracker") for vid, car in summary.items()}
    ids = sorted({entity for entity in trackers.values() if entity})
    rows: dict[str, list[Any]] = {}
    if ids:
        try:
            from homeassistant.components.recorder import get_instance, history

            rows = await get_instance(hass).async_add_executor_job(
                lambda: history.get_significant_states(
                    hass,
                    start,
                    now,
                    ids,
                    include_start_time_state=True,
                    significant_changes_only=False,
                    minimal_response=False,
                    no_attributes=False,
                )
            )
        except Exception as err:
            _LOGGER.debug("No positions for the support export: %s", err)
            return {"error": f"no history: {err}"}
    since = start.isoformat()
    out: dict[str, Any] = {}
    for vid, vehicle in household.vehicles.items():
        trips = [
            trip
            for trip in household.insight.data.get("trips") or []
            if trip.get("vehicle") == vid and str(trip.get("end") or "") >= since
        ]
        places = {trip.get(key) for trip in trips for key in ("from", "to")} - {None, "home", "not_home"}
        tracker = trackers.get(vid)
        reports, with_position, stops = 0, 0, set()
        for item in rows.get(tracker, []) if tracker else []:
            attributes = item.attributes if isinstance(item, State) else (item.get("attributes") or item.get("a") or {})
            reports += 1
            lat, lon = attributes.get("latitude"), attributes.get("longitude")
            if isinstance(lat, int | float) and isinstance(lon, int | float):
                with_position += 1
                stops.add((round(lat, 3), round(lon, 3)))
        out[vehicle.name] = {
            "days": MAP_DAYS,
            "tracker": bool(tracker),
            "trips": len(trips),
            "trips_between_stops": sum(1 for trip in trips if "not_home" in (trip.get("from"), trip.get("to"))),
            "places": len(places),
            "reports": reports,
            "reports_with_position": with_position,
            "different_positions": len(stops),
            "map_hidden": vehicle.hide_map,
        }
    return out


def _system_log(hass: HomeAssistant) -> list[dict[str, Any]]:
    """The warnings and errors Home Assistant keeps (Settings → System → Logs) that are EV Planner's."""
    handler = hass.data.get("system_log")
    records = getattr(handler, "records", None)
    if records is None:
        return []
    out = []
    try:
        for entry in list(records.values()):
            data = entry.to_dict()
            if PACKAGE_LOGGER in str(data.get("name", "")) or DOMAIN in str(data.get("source", "")):
                out.append(data)
    except Exception:
        return []
    cleaned: list[dict[str, Any]] = redact(out)
    return cleaned


def switch_names(household: Household) -> dict[str, str]:
    """Each switch EV Planner starts and stops with, by the name of the car or charger it belongs to."""
    names: dict[str, str] = {}
    for charger in household.chargers.values():
        if charger.switch_entity:
            names[charger.switch_entity] = charger.name
    for vehicle in household.vehicles.values():
        for _kind, entity in household.control_sources(vehicle):
            names.setdefault(entity, vehicle.name)
    return names


def timeline(hass: HomeAssistant, household: Household, now: datetime) -> list[str]:
    """The last 48 hours as one short line per event (timeline.py), in the language of its notifications."""
    lang = "da" if household._danish else "en"  # the language of its notifications
    try:
        return timeline_lines(
            household.events.since(now - timedelta(hours=TIMELINE_HOURS + 24)),
            lang=lang,
            tz=dt_util.get_default_time_zone(),
            names=switch_names(household),
            now=now,
        )
    except Exception as err:  # the timeline must never cost the rest of the file
        _LOGGER.debug("No timeline for the support export: %s", err)
        return [f"no timeline: {type(err).__name__}"]


async def async_bundle(hass: HomeAssistant, household: Household, hours: int = HISTORY_HOURS) -> dict[str, Any]:
    """Everything, for the support export and the diagnostics."""
    from .diagnostics import household_diagnostics
    from .websocket import panel_state

    now = dt_util.now()
    start = now - timedelta(hours=max(1, min(hours, 168)))
    entry = household.config_entry
    try:
        version = str((await async_get_integration(hass, DOMAIN)).version)
    except Exception:
        version = None
    used = used_entities(hass, household)
    own = own_entities(hass, household)
    history = await async_history(hass, sorted({*used, *own}), start, now)
    stored = household.stored_data()
    return {
        # First: the last 48 hours as one line per event, so a problem can be followed in two minutes.
        "timeline": timeline(hass, household, now),
        # The household as EV Planner sees it now (as the diagnostics always had it) ...
        **redact(household_diagnostics(household, now)),
        # ... and everything else.
        "about": {
            "made": now.isoformat(),
            "time_zone": str(hass.config.time_zone),
            "home_assistant": HA_VERSION,
            "ev_planner": version,
            "history_from": start.isoformat(),
            "note": "Locations, zone names, calendar event names, number plates, VINs and keys are left out.",
        },
        "config": redact(
            {
                "data": dict(entry.data),
                "options": dict(entry.options),
                "subentries": {
                    subentry_id: {"type": subentry.subentry_type, "title": subentry.title, "data": dict(subentry.data)}
                    for subentry_id, subentry in entry.subentries.items()
                },
            }
        ),
        "panel": _panel(panel_state(hass, household)),
        # What is kept on disk: settings, plans, history, what was learned about the cars and places.
        "stored": redact(stored),
        "learning": redact(
            {
                vehicle.name: {
                    "learned": vehicle.learned.to_dict(),
                    "meter": vehicle.meter.to_dict(),
                    "figures": household.charging_figures(vehicle),
                }
                for vehicle in household.vehicles.values()
            }
        ),
        # How much Insight has logged and what it reads from: no places and no trips.
        "insight": household.insight.summary(),
        # What the map has to draw from, per car, the last ten days: counts, never a place or a position.
        "map": await async_map_counts(hass, household, now),
        # The last "Test opsætning" and when it ran.
        "selftest": redact(household.selftest.last),
        # The guard over the plans: when the plans disagreed, and how (PLANREGLER.md; 2.5.0b82).
        "plan_guard": redact({"now": household.plan_guard.problems, "history": household.plan_guard.history}),
        # The new car recognition (2.5.2b32): what it concluded, from what, how it scored in the shadow, and its raw
        # readings of the last 48 hours (ids of cars and chargers, never an entity id), to replay it in identify.py.
        "identify": redact(household.recognition.support()),
        "events": _events(household.events.since(start)),
        "log": list(LOG_CAPTURE.lines),
        "system_log": _system_log(hass),
        "entities": {
            "used": {entity: _state(hass.states.get(entity)) for entity in used},
            "own": {entity: _state(hass.states.get(entity)) for entity in own},
        },
        "history": history,
    }
