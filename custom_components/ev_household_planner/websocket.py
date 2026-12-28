"""Websocket commands used by the EV Planner panel."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime, timedelta
import functools
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util, slugify

from .catalog import panel_info
from .const import (
    AMOUNT_OPTIONS,
    BODY_OPTIONS,
    CONF_SUPPLY_GUARD,
    CONF_SUPPLY_SHARE,
    CONF_SUPPLY_WAIT,
    CONTROL_FAILS_ISSUE,
    DAY_KEYS,
    DOMAIN,
    FORGET_RESUME,
    GUEST_BATTERY,
    GUEST_CEILING,
    GUEST_CHARGER,
    GUEST_CONTINUOUS,
    GUEST_DEPARTURE,
    GUEST_LIMIT,
    GUEST_PLATE,
    GUEST_POWER,
    GUEST_READY_BY,
    GUEST_SOC,
    GUEST_STEP,
    GUEST_USE_READY_BY,
    MESSAGE_KINDS,
    MODES,
    OCCUPANT_ALLOWED,
    OCCUPANT_GUEST,
    OPPORTUNISTIC_OPTIONS,
    OUTSIDE_KINDS,
    PAINT_OPTIONS,
    PHASES_CHOICES,
    PRIORITY_OPTIONS,
    REASON_NO_ROOM,
    SCHEDULE_DEFAULT,
    SCHEDULE_NONE,
    SET_AFTERNOON,
    SET_AMOUNT,
    SET_BODY,
    SET_CALENDAR_KEYWORD,
    SET_CEILING,
    SET_CEILING_ABOVE,
    SET_CEILING_ENABLED,
    SET_CEILING_RELATIVE,
    SET_CHARGE_ON_LATE,
    SET_CLIMATE_AUTO,
    SET_CLIMATE_BELOW,
    SET_CLIMATE_ENTITY,
    SET_CLIMATE_MINUTES,
    SET_CLIMATE_PLUGGED,
    SET_CLIMATE_TEMP,
    SET_CONTINUOUS,
    SET_DAY_CLIMATE,
    SET_DAY_FIXED,
    SET_DAY_OFF,
    SET_DAY_ONCE,
    SET_DAY_TARGETS,
    SET_EARLIEST_START,
    SET_EARLY_ENABLED,
    SET_EARLY_WITHIN,
    SET_EVENING,
    SET_FOLLOW_LEVEL,
    SET_FULL_DAYS,
    SET_FULL_ENABLED,
    SET_FULL_LEVEL,
    SET_JOIN_ENABLED,
    SET_JOIN_WITHIN,
    SET_KEEP_ON,
    SET_KNOWN_PRICES,
    SET_LIVE,
    SET_LOW_PRICE_ENABLED,
    SET_LOW_PRICE_LEVEL,
    SET_LOW_PRICE_SOC,
    SET_LOW_PRICE_STEPS,
    SET_LOW_SOC_ENABLED,
    SET_LOW_SOC_LEVEL,
    SET_LOW_SOC_MARGIN,
    SET_MANUAL_SOC,
    SET_MIDDAY,
    SET_MIN_SOC,
    SET_MODE,
    SET_MORNING,
    SET_MUST_SOC,
    SET_NOTIFY_AWAY,
    SET_NOTIFY_DONE,
    SET_NOTIFY_PLUG,
    SET_NOTIFY_RECEIPT,
    SET_NOTIFY_TARGETS,
    SET_NOW_TARGET,
    SET_OPPORTUNISTIC,
    SET_OPPORTUNISTIC_LEVEL,
    SET_PAINT,
    SET_PHASES,
    SET_PREHEAT_CHARGE,
    SET_PREHEAT_GRID,
    SET_PRIORITY,
    SET_READY_BY,
    SET_REMINDER,
    SET_REMINDER_DAYS,
    SET_REMINDER_HORIZON,
    SET_REMINDER_PRICE,
    SET_REMINDER_PRICE_ENABLED,
    SET_REMINDER_REPEAT,
    SET_REMINDER_SOC,
    SET_REMINDER_TIME,
    SET_SCHEDULE,
    SET_SOLAR,
    SET_SPOT,
    SET_TARGET_SOC,
    SET_TARGET_STEP,
    SET_TOPUP_ENABLED,
    SET_TOPUP_LEVEL,
    SET_USE_EARLIEST_START,
    SET_USE_READY_BY,
    SET_WEEK_PARITY,
    SHARE_OPTIONS,
    SOLAR_OPTIONS,
    SPOT_OPTIONS,
    TARGET_STEPS,
    WEEKDAYS,
)
from .curator import BY_OPTIONS
from .departures import DAYS as DEPARTURE_DAYS, PRICES as DEPARTURE_PRICES, departures as household_departures
from .guest import GuestSession, serialize_segments
from .help import async_help_bundle
from .house_meter import INCLUDES_OPTIONS
from .household import EVPlannerConfigEntry, Household
from .layout import HOUSES
from .planner import PlanError
from .prices import price_issue
from .rules import LOW_PRICE_STEPS_MAX, VehiclePlan, parse_hhmm
from .schema import vol
from .selftest import CHARGER_ROLES
from .vehicle import Vehicle

ENTRY = vol.Optional("entry_id")
PERCENT = vol.All(vol.Coerce(float), vol.Range(min=0, max=100))
PRICE = vol.All(vol.Coerce(float), vol.Range(min=-5, max=20))


def _hhmm(value: Any) -> str:
    moment = parse_hhmm(value)
    if moment is None:
        raise vol.Invalid("expected HH:MM")
    return moment.strftime("%H:%M")


def _schedule_entry(value: Any) -> str:
    if value in (SCHEDULE_DEFAULT, SCHEDULE_NONE):
        return str(value)
    return _hhmm(value)


VEHICLE_SCHEMA = vol.Schema(
    {
        vol.Optional(SET_MODE): vol.In(MODES),
        vol.Optional(SET_TARGET_SOC): PERCENT,
        vol.Optional(SET_TARGET_STEP): vol.All(cv.string, vol.In(TARGET_STEPS)),
        vol.Optional(SET_MANUAL_SOC): PERCENT,
        vol.Optional(SET_MIN_SOC): PERCENT,
        vol.Optional(SET_READY_BY): _hhmm,
        vol.Optional(SET_USE_READY_BY): cv.boolean,
        vol.Optional(SET_SCHEDULE): {vol.In(WEEKDAYS): _schedule_entry},
        vol.Optional(SET_EARLIEST_START): _hhmm,
        vol.Optional(SET_USE_EARLIEST_START): cv.boolean,
        vol.Optional(SET_CONTINUOUS): cv.boolean,
        vol.Optional(SET_PHASES): vol.In(PHASES_CHOICES),
        vol.Optional(SET_JOIN_ENABLED): cv.boolean,
        vol.Optional(SET_JOIN_WITHIN): vol.All(vol.Coerce(float), vol.Range(min=0, max=2)),
        vol.Optional(SET_CEILING_ENABLED): cv.boolean,
        vol.Optional(SET_CEILING): PRICE,
        vol.Optional(SET_CEILING_RELATIVE): cv.boolean,
        vol.Optional(SET_CEILING_ABOVE): vol.All(vol.Coerce(float), vol.Range(min=0, max=200)),
        vol.Optional(SET_LOW_PRICE_ENABLED): cv.boolean,
        vol.Optional(SET_LOW_PRICE_LEVEL): PRICE,
        vol.Optional(SET_LOW_SOC_ENABLED): cv.boolean,
        vol.Optional(SET_LOW_SOC_LEVEL): PERCENT,
        vol.Optional(SET_LOW_SOC_MARGIN): vol.All(vol.Coerce(float), vol.Range(min=0, max=50)),
        vol.Optional(SET_OPPORTUNISTIC): vol.In(OPPORTUNISTIC_OPTIONS),
        vol.Optional(SET_OPPORTUNISTIC_LEVEL): PERCENT,
        vol.Optional(SET_FOLLOW_LEVEL): vol.All(vol.Coerce(float), vol.Range(min=0, max=200)),
        vol.Optional(SET_KEEP_ON): cv.boolean,
        vol.Optional(SET_PREHEAT_GRID): cv.boolean,
        vol.Optional(SET_PREHEAT_CHARGE): cv.boolean,
        vol.Optional(SET_REMINDER): cv.boolean,
        vol.Optional(SET_REMINDER_TIME): _hhmm,
        vol.Optional(SET_REMINDER_SOC): PERCENT,
        vol.Optional(SET_REMINDER_PRICE_ENABLED): cv.boolean,
        vol.Optional(SET_REMINDER_PRICE): PRICE,
        vol.Optional(SET_REMINDER_DAYS): vol.All(cv.ensure_list, [vol.In(WEEKDAYS)]),
        vol.Optional(SET_REMINDER_REPEAT): vol.All(vol.Coerce(float), vol.Range(min=0, max=240)),
        vol.Optional(SET_REMINDER_HORIZON): vol.All(vol.Coerce(float), vol.Range(min=1, max=48)),
        vol.Optional(SET_NOTIFY_TARGETS): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(SET_LIVE): cv.boolean,
        vol.Optional(SET_NOTIFY_DONE): cv.boolean,
        vol.Optional(SET_NOTIFY_PLUG): cv.boolean,
        vol.Optional(SET_NOTIFY_RECEIPT): cv.boolean,
        vol.Optional(SET_NOTIFY_AWAY): cv.boolean,
        vol.Optional(SET_EARLY_ENABLED): cv.boolean,
        vol.Optional(SET_KNOWN_PRICES): cv.boolean,
        vol.Optional(SET_WEEK_PARITY): cv.boolean,
        vol.Optional(SET_CHARGE_ON_LATE): cv.boolean,
        vol.Optional(SET_MORNING): _hhmm,
        vol.Optional(SET_AFTERNOON): _hhmm,
        vol.Optional(SET_MIDDAY): _hhmm,
        vol.Optional(SET_EVENING): _hhmm,
        vol.Optional(SET_CLIMATE_TEMP): vol.All(vol.Coerce(float), vol.Range(min=10, max=32)),
        vol.Optional(SET_CLIMATE_MINUTES): vol.All(vol.Coerce(int), vol.Range(min=5, max=60)),
        vol.Optional(SET_CLIMATE_AUTO): cv.boolean,
        vol.Optional(SET_CLIMATE_BELOW): vol.All(vol.Coerce(float), vol.Range(min=-30, max=40)),
        vol.Optional(SET_CLIMATE_PLUGGED): cv.boolean,
        vol.Optional(SET_CALENDAR_KEYWORD): vol.All(cv.string, vol.Length(max=40)),
        vol.Optional(SET_CLIMATE_ENTITY): vol.Any("", cv.entity_id),
        vol.Optional(SET_DAY_CLIMATE): {vol.In(WEEKDAYS): vol.All(vol.Coerce(float), vol.Range(min=10, max=32))},
        vol.Optional(SET_EARLY_WITHIN): vol.All(vol.Coerce(float), vol.Range(min=0, max=2)),
        vol.Optional(SET_TOPUP_ENABLED): cv.boolean,
        vol.Optional(SET_TOPUP_LEVEL): vol.All(vol.Coerce(float), vol.Range(min=10, max=100)),
        vol.Optional(SET_MUST_SOC): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
        vol.Optional(SET_PRIORITY): vol.In(PRIORITY_OPTIONS),
        vol.Optional(SET_SOLAR): vol.In(SOLAR_OPTIONS),
        vol.Optional(SET_BODY): vol.In(BODY_OPTIONS),
        vol.Optional(SET_PAINT): vol.In(PAINT_OPTIONS),
        vol.Optional(SET_SPOT): vol.In(SPOT_OPTIONS),
        vol.Optional(SET_DAY_TARGETS): {vol.In(WEEKDAYS): vol.All(vol.Coerce(float), vol.Range(min=10, max=100))},
        vol.Optional(SET_DAY_FIXED): [vol.In(WEEKDAYS)],
        vol.Optional(SET_DAY_ONCE): {
            vol.Match(r"^\d{4}-\d{2}-\d{2}$"): {
                vol.Optional("time"): vol.Any(None, "none", vol.Match(r"^([01]\d|2[0-3]):[0-5]\d$")),
                vol.Optional("target"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=10, max=100))),
            }
        },
        vol.Optional(SET_DAY_OFF): [vol.Any(vol.In(WEEKDAYS), vol.Match(r"^\d{4}-\d{2}-\d{2}$"))],
        vol.Optional(SET_NOW_TARGET): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=10, max=100))),
        vol.Optional(SET_LOW_PRICE_SOC): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
        # "Lad ved lav pris" in steps (2.5.0b110; PLANREGLER.md, rule 18): at most four more [price, level] pairs.
        vol.Optional(SET_LOW_PRICE_STEPS): vol.All(
            [vol.All(vol.ExactSequence([PRICE, PERCENT]), list)], vol.Length(max=LOW_PRICE_STEPS_MAX)
        ),
        vol.Optional(SET_FULL_ENABLED): cv.boolean,
        vol.Optional(SET_FULL_LEVEL): vol.All(vol.Coerce(float), vol.Range(min=50, max=100)),
        vol.Optional(SET_FULL_DAYS): vol.All(vol.Coerce(int), vol.Range(min=1, max=90)),
        vol.Optional(SET_AMOUNT): vol.In(AMOUNT_OPTIONS),
        vol.Optional(FORGET_RESUME): cv.boolean,
    }
)
GUEST_SCHEMA = vol.Schema(
    {
        vol.Optional(GUEST_PLATE): vol.All(cv.string, vol.Length(max=16)),
        vol.Optional(GUEST_SOC): PERCENT,
        vol.Optional(GUEST_LIMIT): PERCENT,
        vol.Optional(GUEST_BATTERY): vol.All(vol.Coerce(float), vol.Range(min=1, max=300)),
        vol.Optional(GUEST_POWER): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=350)),
        vol.Optional(GUEST_READY_BY): _hhmm,
        vol.Optional(GUEST_USE_READY_BY): cv.boolean,
        vol.Optional(GUEST_CONTINUOUS): cv.boolean,
        vol.Optional(GUEST_CHARGER): vol.Any(None, cv.string),
        vol.Optional(GUEST_DEPARTURE): vol.Any(None, vol.All(cv.string, vol.Length(max=40))),
        vol.Optional(GUEST_CEILING): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=-10, max=100))),
        vol.Optional(GUEST_STEP): vol.All(vol.Coerce(int), vol.In([1, 5, 10])),
    }
)
SETTINGS_SCHEMA = vol.Schema(
    {
        vol.Optional("bill_price"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0))),
        vol.Optional("payment_text"): vol.All(cv.string, vol.Length(max=200)),
        vol.Optional("language"): vol.In(["auto", "da", "en"]),
        vol.Optional("house"): vol.In(HOUSES),
        # The house of each of the other places: {the place's id: house}.
        vol.Optional("houses"): {cv.string: vol.In(HOUSES)},
        vol.Optional("notify_enabled"): cv.boolean,
        vol.Optional("calendars"): [cv.entity_id],
        vol.Optional("quiet_enabled"): cv.boolean,
        vol.Optional("guests"): cv.boolean,
        vol.Optional("show_savings"): cv.boolean,
        vol.Optional("insight"): cv.boolean,
        vol.Optional("insight_notify"): cv.boolean,
        vol.Optional("insight_notify_at"): _hhmm,
        vol.Optional("insight_window"): cv.boolean,
        vol.Optional("insight_from"): _hhmm,
        vol.Optional("insight_to"): _hhmm,
        vol.Optional("insight_use"): cv.boolean,
        vol.Optional("insight_style"): vol.All(vol.Coerce(int), vol.Range(min=0, max=10)),
        vol.Optional("insight_names"): {
            cv.string: vol.All(
                cv.ensure_list,
                vol.Length(max=30),
                [
                    vol.Schema(
                        {
                            vol.Required("km"): vol.All(vol.Coerce(float), vol.Range(min=0, max=3000)),
                            vol.Required("name"): vol.All(cv.string, vol.Length(min=1, max=40)),
                            vol.Optional("lat"): vol.All(vol.Coerce(float), vol.Range(min=-90, max=90)),
                            vol.Optional("lon"): vol.All(vol.Coerce(float), vol.Range(min=-180, max=180)),
                        }
                    )
                ],
            )
        },
        vol.Optional("quiet_from"): _hhmm,
        vol.Optional("quiet_to"): _hhmm,
        vol.Optional("quiet_after"): vol.In(["digest", "drop"]),
        vol.Optional("messages"): {
            vol.In(MESSAGE_KINDS): vol.Schema(
                {
                    vol.Optional("on"): cv.boolean,
                    vol.Optional("cars"): vol.Any("all", [cv.string]),
                    vol.Optional("to"): vol.Any("all", [cv.string]),
                    vol.Optional("through"): cv.boolean,
                    vol.Optional("icon"): vol.All(cv.string, vol.Length(max=60)),
                    vol.Optional("color"): vol.Match(r"^#[0-9A-Fa-f]{6}$"),
                    vol.Optional("live"): cv.boolean,
                    vol.Optional("away"): cv.boolean,
                    vol.Optional("at"): _hhmm,
                    vol.Optional("days"): [vol.All(vol.Coerce(int), vol.Range(min=0, max=6))],
                    vol.Optional("plugged"): vol.In(["all", "in", "out"]),
                }
            )
        },
        vol.Optional("days"): {
            vol.In(DAY_KEYS): vol.Schema(
                {
                    vol.Optional("on"): cv.boolean,
                    vol.Optional("before"): vol.All(vol.Coerce(int), vol.Range(min=0, max=40)),
                    vol.Optional("after"): vol.All(vol.Coerce(int), vol.Range(min=0, max=40)),
                    vol.Optional("date"): vol.Any(None, vol.Match(r"^(\d{4}-)?\d{2}-\d{2}$")),
                }
            )
        },
        vol.Optional("day_people"): vol.All(
            [
                {
                    vol.Required("name"): vol.All(cv.string, vol.Length(max=40)),
                    vol.Required("date"): vol.Match(r"^(\d{4}-)?\d{2}-\d{2}$"),
                }
            ],
            vol.Length(max=30),
        ),
        vol.Optional("departures"): vol.All(
            cv.ensure_list,
            vol.Length(max=20),
            [
                vol.Schema(
                    {
                        vol.Required("id"): vol.All(cv.string, vol.Length(min=1, max=40)),
                        vol.Optional("name"): vol.Any(None, vol.All(cv.string, vol.Length(max=40))),
                        vol.Required("day"): vol.In(DEPARTURE_DAYS),
                        vol.Required("time"): _hhmm,
                        vol.Optional("price"): vol.In(DEPARTURE_PRICES),
                        vol.Optional("pct"): vol.All(vol.Coerce(float), vol.Range(min=1, max=100)),
                        vol.Optional("target"): vol.Any(None, PERCENT),
                    }
                )
            ],
        ),
        vol.Optional("phones"): vol.Any(None, [cv.string]),
        vol.Optional("price_add"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=-100, max=100))),
        vol.Optional("update_widgets"): vol.Any(None, cv.boolean),
        vol.Optional("house_includes_cars"): vol.In(INCLUDES_OPTIONS),
        vol.Optional("messages_by"): vol.In(BY_OPTIONS),
        vol.Optional("messages_from"): _hhmm,
        vol.Optional("messages_to"): _hhmm,
        vol.Optional("messages_fewer"): vol.All(cv.ensure_list, [vol.In(["evening", "morning"])]),
        # The Easee chargers that pause a car by their current, not their switch (2.5.0b109).
        vol.Optional("pause_by_current"): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional("hold_unknown"): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional("places"): {
            cv.string: vol.Schema(
                {
                    vol.Optional(CONF_SUPPLY_GUARD): cv.boolean,
                    vol.Optional(CONF_SUPPLY_WAIT): vol.All(vol.Coerce(int), vol.Range(min=10, max=30)),
                    vol.Optional(CONF_SUPPLY_SHARE): vol.In(SHARE_OPTIONS),
                    vol.Optional("open_charging"): cv.boolean,
                }
            )
        },
    }
)

type _Handler = Callable[[HomeAssistant, websocket_api.ActiveConnection, dict[str, Any]], Awaitable[None]]


def _notify_all(hass: HomeAssistant) -> list[str]:
    """The phones and other notify services there are."""
    skip = {"notify", "persistent_notification", "send_message"}
    names = [name for name in hass.services.async_services_for_domain("notify") if name not in skip]
    return sorted(f"notify.{name}" for name in names)


def _household(hass: HomeAssistant, msg: Mapping[str, Any]) -> Household:
    entries: list[EVPlannerConfigEntry] = hass.config_entries.async_loaded_entries(DOMAIN)
    if entry_id := msg.get("entry_id"):
        entries = [entry for entry in entries if entry.entry_id == entry_id]
    if not entries:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="entry_not_found")
    return entries[0].runtime_data


def _vehicle(household: Household, vehicle_id: str) -> Vehicle:
    vehicle = household.vehicles.get(vehicle_id)
    if vehicle is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="car_not_found")
    return vehicle


def _errors(func: _Handler) -> _Handler:
    """Send translated errors back to the panel instead of failing the command."""

    @functools.wraps(func)
    async def wrapper(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        try:
            await func(hass, connection, msg)
        except HomeAssistantError as err:
            connection.send_error(msg["id"], err.translation_key or "unknown", str(err))

    return wrapper


def _target_steps(household: Household, vehicle: Vehicle) -> list[float] | None:
    """The steps the target moves in: the car's own limit's, or the car's chosen steps (within the car's range)."""
    steps = household.car_target_steps(vehicle)
    if (own := vehicle.own_step) is not None:
        return [steps[0] if steps else 10.0, steps[1] if steps else 100.0, own]
    return list(steps) if steps else None


def _r(value: float | None, digits: int = 2) -> float | None:
    return None if value is None else round(value, digits)


def plan_state(plan: VehiclePlan | None) -> dict[str, Any] | None:
    if plan is None:
        return None
    return {
        "segments": serialize_segments(plan.segments),
        "start": plan.start.isoformat() if plan.start else None,
        "end": plan.end.isoformat() if plan.end else None,
        "cost": _r(plan.cost),
        "energy": _r(plan.energy),
        "battery_energy": _r(plan.battery_energy),
        "minutes": plan.minutes,
        "mode": plan.mode,
        "speed": _r(plan.speed, 1),
        "end_soc": _r(plan.end_soc, 1),
        "savings": _r(plan.savings),
        "charge_now_cost": _r(plan.charge_now_cost),
        "average_price": _r(plan.average_price, 4),
        "ceiling": _r(plan.ceiling, 4),
        "opportunistic": plan.opportunistic,
        "limited": plan.limited,
        "min_only": plan.min_only,
        "short": plan.short,
        "joined": plan.joined,
        "joined_extra": _r(plan.joined_extra),
        "early": plan.early,
        "topup": plan.topup,
        "fallback": plan.fallback,
        "kept": plan.kept,
    }


def session_state(vehicle: Vehicle, now: datetime) -> dict[str, Any] | None:
    """The charge going on (from plug-in to unplug), for the panel."""
    session = vehicle.session
    if session is None:
        return None
    return {
        "start": session.start.isoformat(),
        "start_soc": session.start_soc,
        "energy": round(session.energy, 2),
        "cost": round(session.cost, 2),
        "charging": session.charging,
        "periods": [period.to_dict() for period in session.periods],
        "charging_minutes": round(session.charging_minutes(now)),
    }


def _room_free(household: Household, vehicle: Vehicle, now: datetime) -> float | None:
    if vehicle.decision.reason != REASON_NO_ROOM:
        return None
    free = household.supply_of(vehicle).free_now(now)
    return None if free is None else round(max(0.0, free), 1)


def vehicle_state(household: Household, vehicle: Vehicle) -> dict[str, Any]:
    now = dt_util.now()
    charger = household.chargers.get(vehicle.charger_id or "")
    target_entity = vehicle.target_entity
    return {
        "id": vehicle.vehicle_id,
        "name": vehicle.name,
        "image": household.image_url(vehicle.vehicle_id),
        "image_original": household.original_image_url(vehicle.vehicle_id),
        "status": vehicle.status(),
        "reason": vehicle.decision.reason,
        "supply_amps": household.supply_of(vehicle).vehicle_amps(vehicle.vehicle_id, now),
        # Waiting for room on the supply: what the meter shows free now (A), against the 6 A a charger needs.
        "room_free": _room_free(household, vehicle, now),
        "has_current": household.supply.current_entity(vehicle) is not None,
        "control": vehicle.decision.control,
        "control_source": vehicle.control,
        # What paused the car, when it was the backup (the other of the car and the charger).
        "paused_by": vehicle.paused_by,
        # The new car recognition keeps its hands off the car now (2.5.2b32): why (shown behind "?").
        "hands_off": vehicle.hands_off,
        "control_backup": len(household.control_sources(vehicle)) > 1,
        # The car's charger is found each time; "charger" below is the one it is at now.
        "finds_charger": household.pairing.floats(vehicle),
        "site": site.site_id if (site := household.pairing.vehicle_site(vehicle)) else None,
        "control_error": vehicle.control_error,
        # A command that failed once or twice is tried again by itself: when, until it counts as a problem.
        "control_retry": vehicle.retry_after.isoformat()
        if vehicle.retry_after and vehicle.control_error and 0 < vehicle.fail_count < CONTROL_FAILS_ISSUE
        else None,
        "problem": vehicle.problem,
        "mode": vehicle.mode,
        "soc": _r(vehicle.current_soc, 1),
        "soc_source": "sensor" if vehicle.has_soc_sensor else "manual",
        # The level is estimated from what the charger gave since a late reading (rule 40): shown as "ca.".
        "soc_estimated": vehicle.has_soc_sensor
        and vehicle.soc_guess.value is not None
        and vehicle.soc is not None
        and vehicle.soc_guess.value > vehicle.soc,
        "target": _r(vehicle.target, 1),
        "target_editable": target_entity is None or target_entity.split(".", 1)[0] in ("number", "input_number"),
        # The steps the car's own limit takes (a Skoda: 50-100 % in tens), for the slider.
        "target_steps": _target_steps(household, vehicle),
        "pause_floor": vehicle.pause_floor,
        # The car's own charge limit, when it has one: it stops there, whatever the plan says.
        "car_limit": _r(vehicle.target_from_car, 1) if target_entity else None,
        # EV Planner raises the car's limit to the target itself when the stay for the departure starts (2.5.2b39).
        "limit_pending": vehicle.limit_pending,
        "day_target": vehicle.day_target,
        "capacity": vehicle.capacity,
        # What the charges show the battery to be (2.5.0b76): kWh and from how many charges, or None.
        "capacity_learned": _capacity_learned(vehicle),
        "power": household.vehicle_power(vehicle),
        **household.charging_figures(vehicle),
        "resumes": vehicle.learned.resumes,
        "curve": {key: round(value, 1) for key, value in vehicle.learned.curve.items()},
        "margin": vehicle.learned.margin,
        "receipt": vehicle.last_receipt,
        "session": session_state(vehicle, now),
        "connected": vehicle.connected,
        "home": vehicle.home,
        # Plugged in at a charger EV Planner does not know: left alone there.
        "elsewhere": vehicle.elsewhere,
        # Plugged in, but its charger does not say a car is: not known yet that it is at that charger.
        "charger_unsure": vehicle.odd_since is not None and not vehicle.elsewhere,
        # At its charger's place by its own location, plugged in, and the charger does not answer.
        "charger_down": household.charger_down(vehicle),
        "charging": vehicle.charging,
        "charger": {"id": charger.charger_id, "name": charger.name} if charger else None,
        "deadline": vehicle.deadline.isoformat() if vehicle.deadline else None,
        # The household's own next departure, whatever the week plan aims at (2.5.0b90).
        "own_deadline": own.isoformat() if (own := vehicle.own_deadline(dt_util.now())) else None,
        "calendar": None
        if vehicle.calendar_event is None
        else {
            "summary": vehicle.calendar_summary,
            "start": vehicle.calendar_event.isoformat(),
            "target": vehicle.calendar_target,
            "climate": vehicle.calendar_climate,
        },
        # A preset trip, while it is ahead: what it is, when, and its target.
        "trip": None
        if (trip := vehicle.trip) is None
        else {
            "kind": trip.get("kind"),
            "at": trip["at"].isoformat(),
            "target": trip.get("target"),
            "day": trip.get("day"),
        },
        # The prices where the car is, when that place has its own (a summer house in another price area).
        "prices": None
        if household.site_price_entity(household.site_id_of(vehicle)) == household.price_entity
        else [
            {"start": s.start.isoformat(), "end": s.end.isoformat(), "price": s.price, "forecast": s.forecast}
            for s in household.visible_slots(household.vehicle_prices(vehicle, now))
        ],
        "climate": None
        if not vehicle.climate_entity
        else {
            "entity": vehicle.climate_entity,
            "on": household.climate_running(vehicle),
            "started_at": vehicle.climate_on_at.isoformat() if vehicle.climate_on_at else None,
            **household.climate_temps(vehicle),
        },
        "settings": dict(vehicle.settings),
        "plan": plan_state(vehicle.plan),
        "plan_forecast": household.plan_on_forecast(vehicle, now),
        "plan_other_cost": _r(vehicle.other_cost),
        "plan_error": vehicle.plan_error,
        # Charging at a low price: the price now, the step it is at or under and the level it charges to, so the car's
        # page, Forside and the messages say the same (PLANREGLER.md, rules 5 and 18; 2.5.0b110).
        "low_step": {"price": step[2], "step": step[0], "level": _r(step[1], 1)}
        if (step := vehicle.low_step) is not None and vehicle.decision.reason == "low_price"
        else None,
        # The phases the car charges on, as the guard counts it, and as the meters have shown it (GitHub #49).
        "phases": {
            "used": supply.car_phases(vehicle),
            "seen": supply.seen_phases(vehicle),
            "place_phases": supply.phases,
            "meters": len(supply.meters),
            "limit": bool(supply.active),
        }
        if (supply := household.supply_of(vehicle)) is not None
        else None,
        "month": vehicle.month(now),
        "months": vehicle.months,
        "history": vehicle.history[:60],
        # Charges away without a price, for kontering (2.5.2b8): the last 120 days, newest first.
        "outside_open": [
            {k: e.get(k) for k in ("id", "start", "end", "energy", "start_soc", "end_soc", "place")}
            for e in vehicle.history
            if e.get("elsewhere")
            and e.get("cost") is None
            and e.get("kind") is None
            and str(e.get("start") or "") >= (now - timedelta(days=120)).isoformat()
        ][:10],
        # How far the car drove (Insight's log): each month, and each of the last 62 days.
        **dict(zip(("km_months", "km_days"), household.insight.km(vehicle.vehicle_id, now.date()), strict=True)),
    }


def guest_state(household: Household, guest: GuestSession) -> dict[str, Any]:
    now = dt_util.now()
    results = guest.results
    progress = guest.progress(now)
    charger = guest.charger
    return {
        "status": guest.status(now),
        "error": guest.error,
        "error_detail": guest.error_detail,
        "charge_now": guest.is_charge_now(now),
        "control": guest.charger_control(now),
        "release": guest.release_info(now),
        "plan_locked": guest.is_plan_locked(now),
        "inputs": dict(guest.inputs),
        "charger": {"id": charger.charger_id, "name": charger.name, "power": charger.power} if charger else None,
        "car": {
            "brand": results.get("car_brand"),
            "model": results.get("car_model"),
            "variant": results.get("car_variant"),
            "battery": results.get("car_battery_capacity"),
            "model_year": results.get("model_year"),
            "match_score": results.get("match_score"),
            "looked_up": results.get("last_lookup"),
            # When the data cannot tell the batteries apart: the household picks one, and it is kept for the plate.
            "options": results.get("battery_options") or [],
            "battery_from": results.get("battery_from"),
        },
        "plan": {
            "segments": serialize_segments(guest.segments),
            "mode": results.get("plan_mode"),
            "speed": results.get("charging_speed"),
            "minutes": results.get("charge_time"),
            "cost": results.get("charge_costs"),
            "energy": results.get("energy"),
            "savings": results.get("savings"),
            "charge_now_cost": results.get("charge_now_cost"),
            "average_price": results.get("average_price"),
            "calculated": results.get("last_calculation"),
            "info": guest.plan_info,
            "measured_energy": results.get("measured_energy"),
            "measured_cost": results.get("measured_cost"),
            "progress": None
            if progress is None
            else {
                "soc": round(progress.soc, 1),
                "source": progress.source,
                "planned_soc": round(progress.planned_soc, 1),
                "behind_plan": progress.behind_plan,
            },
        },
        "lookup": bool(household.motorapi_key),
        "energy_entity": guest.energy_entity,
        "service_health": dict(guest.service_health),
        "history": guest.history,
    }


def _notify_name(hass: HomeAssistant, service: str) -> str:
    """A phone's name for a notify action: its device's name, else the action's own."""
    name = service.removeprefix("notify.")
    if name.startswith("mobile_app_"):
        for entry in hass.config_entries.async_entries("mobile_app"):
            device_name = str(entry.data.get("device_name") or entry.title or "")
            if device_name and slugify(device_name) == name.removeprefix("mobile_app_"):
                return entry.title or device_name
        name = name.removeprefix("mobile_app_")
    return name.replace("_", " ").strip().capitalize()


def _capacity_learned(vehicle: Vehicle) -> dict[str, Any] | None:
    found = vehicle.capacity_learned
    return {"kwh": found[0], "n": found[1]} if found else None


def panel_state(hass: HomeAssistant, household: Household) -> dict[str, Any]:
    """Everything the panel shows."""
    now = dt_util.now()
    slots = household.shown_slots(now)
    vehicles = sorted(household.vehicles.values(), key=lambda vehicle: vehicle.name.casefold())
    chargers = []
    pairing = household.pairing
    for charger in household.chargers.values():
        control, holder = household.charger_control(charger.charger_id)
        site = pairing.site_of(charger)
        occupant = pairing.occupant(charger)
        unknown = pairing.unknown(charger)
        chargers.append(
            {
                "id": charger.charger_id,
                "name": charger.name,
                "power": charger.power,
                "control": control,
                "holder": holder,
                "connected": charger.connected,
                "site": site.site_id,
                # Who is at it: a car's id or "guest"; with ``unknown`` a car is plugged in, and
                # ``choices`` are the cars it can be, the likeliest first.
                "occupant": occupant,
                "found_by": charger.found_by if charger.occupant is not None else None,
                "unknown": unknown,
                "choices": pairing.choices(charger) if unknown else [],
                "has_plug_sensor": charger.connected_entity is not None,
                "has_switch": charger.switch_entity is not None,
                "has_meter": charger.energy_entity is not None,
                # An Easee charger whose current EV Planner sets: it can pause a car by it (2.5.0b109).
                "easee_current": household.pause_current_entity(charger) is not None,
                # "Hold laderen, til bilen er kendt" can be set (2.5.2b28), and it is held now for a car nobody knows.
                "can_hold": charger.switch_entity is not None and charger.connected_entity is not None,
                "held_unknown": charger.hold_sent and charger.connected is True,
                "allowed": charger.allowed,
                "image": household.image_url(charger.charger_id),
                "image_original": household.original_image_url(charger.charger_id),
                **panel_info(charger.config),
            }
        )
    return {
        "entry_id": household.config_entry.entry_id,
        "title": household.config_entry.title,
        "now": now.isoformat(),
        "currency": household.currency,
        # Home Assistant's time zone: the panel shows every time on the household's clock.
        "time_zone": str(hass.config.time_zone),
        # Test your setup: the last result (None before the first), and whether a test runs now.
        "selftest": household.selftest.state(),
        # Insight vælger beskederne: what it sent, held and left out lately (2.5.0b83).
        "messages_log": household.curator.log[-12:],
        "messages_suggest": household.curator.suggest(dt_util.now()),
        # Settings checks (2.5.0b72): what is wrong now, each with its fix (or only explained), hidden ones left out.
        "checks": household.checks.shown(now),
        # Tonight as Insight expects it (empty while it is off): which car gets the charger, or none.
        "insight": household.insight.tonight if household.insight.enabled else {},
        # The week plan in short (empty while Insight is off): each car's coming charges and its stay at home.
        "week": household.insight.week_brief() if household.insight.enabled else {},
        # A forecast price as Insight corrects it, with Energi Data Service's own in "raw" when that differs.
        "prices": [
            {
                "start": s.start.isoformat(),
                "end": s.end.isoformat(),
                "price": s.price,
                "forecast": s.forecast,
                **({"raw": raw} if raw is not None else {}),
            }
            for s, raw in slots
        ],
        "price_issue": price_issue(household.price_slots(now), now),
        "supply": household.supply.state(now),
        # The household's places, the home first: each with its own supply, sun and house.
        "sites": [
            {
                "id": site.site_id,
                "name": site.name,
                "home": site.home,
                "zone": site.zone,
                "parts": sorted(site.parts),
                "supply": household.supplies[site.site_id].state(now),
                "solar": household.solars[site.site_id].state(now),
                "energy": household.homes[site.site_id].state(now),
                "price_entity": household.site_price_entity(site.site_id),
                "own_price": household.site_price_entity(site.site_id) != household.price_entity,
                "guard": bool(household.supplies[site.site_id].config.get(CONF_SUPPLY_GUARD)),
                # As the guard uses it (5, set before 2.5.0b29, is 10 now).
                "wait": int(household.supplies[site.site_id].headroom_window.total_seconds() // 60),
                "share": household.supplies[site.site_id].share,
                "margin": household.supplies[site.site_id].margin,
                "has_meter": bool(household.supplies[site.site_id].meters),
                # Cars that are not the household's charge at once (a summer house let out).
                "open": household.open_place(site.site_id),
                # The household also charges here on a charge point EV Planner does not see (2.5.2b32).
                "other_points": household.other_points(site.site_id),
            }
            for site in household.sites.values()
        ],
        "solar": household.solar.state(now),
        "heat_pump": household.supply.heat_pump_state(now),
        "home": household.home.state(now),
        "vehicles": [vehicle_state(household, vehicle) for vehicle in vehicles],
        "chargers": chargers,
        "guest": guest_state(household, household.guest),
        "settings": {
            **household.settings,
            "departures": household_departures(household.settings.get("departures")),
            "price_add": household.price_add,
            "update_widgets": household.update_widgets,
        },
        "layout": household.layout,
        # The mode a person who chose none lands on (2.5.0b111): "simple" (Classic) or "futuristic".
        "mode_default": household.mode_default,
        "config": {
            "price_entity": household.price_entity,
            "notify": household.notify_services,
            # Få hjælp can send by itself (phase B is set up).
            "help_send": household.help.ready,
            "notify_names": {
                service: _notify_name(hass, service) for service in {*household.notify_services, *_notify_all(hass)}
            },
            # Every phone Home Assistant can send to, to choose from in the panel.
            "notify_all": _notify_all(hass),
            "update_widgets": household.update_widgets,
        },
    }


LISTS = ("vehicles", "chargers", "sites")


def state_patch(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """What changed from one panel state to the next: {"patch": {key: value}, "items": {list: {id: item}}}.

    The parts that are the same are left out. In the lists of cars and chargers
    only the ones that changed are sent, as long as the list has the same ones
    in the same order.
    """
    patch: dict[str, Any] = {}
    items: dict[str, dict[str, Any]] = {}
    for key, value in new.items():
        before = old.get(key)
        if before == value:
            continue
        if key in LISTS and before is not None and [item["id"] for item in before] == [item["id"] for item in value]:
            items[key] = {item["id"]: item for item, was in zip(value, before, strict=True) if item != was}
        else:
            patch[key] = value
    gone = [key for key in old if key not in new]
    out: dict[str, Any] = {"patch": patch}
    if items:
        out["items"] = items
    if gone:
        out["gone"] = gone
    return out


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/subscribe", ENTRY: str, vol.Optional("changes", default=False): bool}
)
@websocket_api.async_response
@_errors
async def ws_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Send the panel state now and whenever it changes.

    With ``changes``, the whole state comes first and after that only what
    changed (see ``state_patch``); nothing is sent when nothing but the time did.
    """
    household = _household(hass, msg)
    last: dict[str, Any] | None = None

    @callback
    def send() -> None:
        nonlocal last
        # One state for all that follow it at this update, not one each.
        if household.ws_state is None:
            household.ws_state = panel_state(hass, household)
        state = household.ws_state
        if not msg["changes"] or last is None:
            last = state
            connection.send_message(websocket_api.event_message(msg["id"], state))
            return
        changed = state_patch(last, state)
        last = state
        if set(changed["patch"]) <= {"now"} and len(changed) == 1:
            return
        connection.send_message(websocket_api.event_message(msg["id"], changed))

    @callback
    def reloaded() -> None:
        # A reload (a car added, options changed) makes a new household; the panel subscribes again.
        connection.send_message(websocket_api.event_message(msg["id"], {"reload": True}))

    listeners = household.ws_reload
    if listeners is None:
        listeners = household.ws_reload = set()

        @callback
        def all_reloaded() -> None:
            for listener in list(listeners or ()):
                listener()

        household.config_entry.async_on_unload(all_reloaded)
    listeners.add(reloaded)
    stop = household.async_add_listener(send)

    @callback
    def unsubscribe() -> None:
        stop()
        listeners.discard(reloaded)

    connection.subscriptions[msg["id"]] = unsubscribe
    connection.send_result(msg["id"])
    household.ws_state = None
    send()


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/state", ENTRY: str})
@websocket_api.async_response
@_errors
async def ws_state(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    connection.send_result(msg["id"], panel_state(hass, _household(hass, msg)))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/vehicle_set",
        ENTRY: str,
        vol.Required("vehicle_id"): str,
        vol.Required("settings"): VEHICLE_SCHEMA,
    }
)
@websocket_api.async_response
@_errors
async def ws_vehicle_set(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    household = _household(hass, msg)
    _vehicle(household, msg["vehicle_id"])
    await household.async_set_vehicle(msg["vehicle_id"], msg["settings"])
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/vehicle_preview",
        ENTRY: str,
        vol.Required("vehicle_id"): str,
        vol.Optional("settings", default={}): VEHICLE_SCHEMA,
    }
)
@websocket_api.async_response
@_errors
async def ws_vehicle_preview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The plan for settings being changed, without storing anything."""
    household = _household(hass, msg)
    vehicle = _vehicle(household, msg["vehicle_id"])
    trial = Vehicle(vehicle.vehicle_id, vehicle.name, dict(vehicle.config), {**vehicle.settings, **msg["settings"]})
    trial.soc, trial.connected, trial.home = vehicle.soc, vehicle.connected, vehicle.home
    trial.charging, trial.elsewhere = vehicle.charging, vehicle.elsewhere
    trial.calendar_event, trial.calendar_target = vehicle.calendar_event, vehicle.calendar_target
    trial.target_from_car = (
        float(msg["settings"][SET_TARGET_SOC])
        if SET_TARGET_SOC in msg["settings"] and vehicle.target_entity
        else vehicle.target_from_car
    )
    now = dt_util.now()
    # A plan that is only tried out: nothing of it is written in the event log.
    household.events.muted = True
    try:
        household.plan_one(trial, now, household.blocked_for(vehicle, now))
    finally:
        household.events.muted = False
    connection.send_result(
        msg["id"],
        {
            "plan": plan_state(trial.plan),
            "error": trial.plan_error,
            "deadline": trial.deadline.isoformat() if trial.deadline else None,
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/guest_set", ENTRY: str, vol.Required("inputs"): GUEST_SCHEMA}
)
@websocket_api.async_response
@_errors
async def ws_guest_set(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    guest = _household(hass, msg).guest
    for key, value in msg["inputs"].items():
        await guest.async_set_input(key, value)
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/guest_preview", ENTRY: str, vol.Optional("inputs", default={}): GUEST_SCHEMA}
)
@websocket_api.async_response
@_errors
async def ws_guest_preview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    guest = _household(hass, msg).guest
    try:
        plan, _slots = guest.make_plan({**guest.inputs, **msg["inputs"]})
    except PlanError as err:
        connection.send_result(msg["id"], {"error": err.key})
        return
    connection.send_result(
        msg["id"],
        {
            "segments": serialize_segments(plan.segments),
            "mode": plan.mode,
            "cost": round(plan.cost, 2),
            "energy": round(plan.need.grid_kwh, 2),
            "minutes": plan.need.minutes,
            "speed": round(plan.need.speed_pct_per_hour, 1),
            "savings": None if plan.savings is None else round(plan.savings, 2),
            "charge_now_cost": None if plan.charge_now_cost is None else round(plan.charge_now_cost, 2),
        },
    )


def _guest_action(name: str, run: Callable[[GuestSession], Awaitable[None]]) -> Any:
    @websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/{name}", ENTRY: str})
    @websocket_api.async_response
    @_errors
    async def handler(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        await run(_household(hass, msg).guest)
        connection.send_result(msg["id"])

    return handler


ws_guest_lookup = _guest_action("guest_lookup", lambda guest: guest.async_lookup())
ws_guest_plan = _guest_action("guest_plan", lambda guest: guest.async_calculate())
ws_guest_new = _guest_action("guest_new", lambda guest: guest.async_new_guest())
ws_guest_charge_now = _guest_action("guest_charge_now", lambda guest: guest.async_charge_now())
ws_guest_stop = _guest_action("guest_stop", lambda guest: guest.async_stop_charging())


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/delete_history",
        ENTRY: str,
        vol.Optional("vehicle_id"): vol.Any(None, str),
        vol.Optional("history_id"): vol.Any(None, str),
    }
)
@websocket_api.async_response
@_errors
async def ws_delete_history(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Delete one history entry, or all of them, of the guest or a car."""
    household = _household(hass, msg)
    history_id = msg.get("history_id")
    if vehicle_id := msg.get("vehicle_id"):
        vehicle = _vehicle(household, vehicle_id)
        vehicle.forget(history_id)
        household.async_save()
        household.async_update_listeners()
    else:
        await household.guest.async_delete_history(history_id)
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/outside_price",
        ENTRY: str,
        vol.Required("vehicle_id"): str,
        vol.Optional("history_id"): vol.Any(None, str),
        vol.Required("cost"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=100000))),
        vol.Optional("kind"): vol.Any(None, vol.In(OUTSIDE_KINDS)),
    }
)
@websocket_api.async_response
@_errors
async def ws_outside_price(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """A charge away gets its price and kind (kontering, 2.5.2b8); answers with the entry."""
    household = _household(hass, msg)
    _vehicle(household, msg["vehicle_id"])
    entry = household.price_outside(msg["vehicle_id"], msg.get("history_id"), msg["cost"], msg.get("kind") or "paid")
    if entry is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="history_not_found")
    connection.send_result(msg["id"], entry)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/outside_add",
        ENTRY: str,
        vol.Required("vehicle_id"): str,
        vol.Required("start"): str,
        vol.Required("energy"): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=500)),
        vol.Optional("cost"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=100000))),
        vol.Optional("kind"): vol.Any(None, vol.In(OUTSIDE_KINDS)),
        vol.Optional("place"): vol.Any(None, vol.All(str, vol.Length(max=80))),
    }
)
@websocket_api.async_response
@_errors
async def ws_outside_add(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """A charge away EV Planner did not see, written in by the household (2.5.2b8)."""
    household = _household(hass, msg)
    vehicle = _vehicle(household, msg["vehicle_id"])
    start = dt_util.parse_datetime(msg["start"])
    if start is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="bad_period")
    entry = vehicle.add_outside(
        dt_util.as_local(start),
        msg["energy"],
        cost=msg.get("cost"),
        kind=msg.get("kind") or ("paid" if msg.get("cost") is not None else None),
        place=msg.get("place") or None,
    )
    household.events.add(dt_util.now(), "outside_added", vehicle=vehicle.name, energy=entry["energy"])
    household.async_save()
    household.async_update_listeners()
    connection.send_result(msg["id"], entry)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/insight", ENTRY: str})
@websocket_api.async_response
@_errors
async def ws_insight(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """What Insight has logged and expects: the cars' days and weeks, the trips, and the ledger."""
    connection.send_result(msg["id"], _household(hass, msg).insight.detail())


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/settings", ENTRY: str, vol.Required("settings"): SETTINGS_SCHEMA}
)
@websocket_api.async_response
@_errors
async def ws_settings(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    await _household(hass, msg).async_update_settings(msg["settings"])
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/history",
        ENTRY: str,
        vol.Required("period"): vol.In(["day", "week", "month", "year"]),
        vol.Required("start"): str,
        vol.Required("end"): str,
    }
)
@websocket_api.async_response
@_errors
async def ws_history(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The whole house from Home Assistant's statistics: what it bought in each hour, day or month."""
    start = dt_util.parse_datetime(msg["start"])
    end = dt_util.parse_datetime(msg["end"])
    if start is None or end is None or end <= start:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="bad_period")
    result = await _household(hass, msg).home.async_history(msg["period"], start, end)
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/charger_occupant",
        ENTRY: str,
        vol.Required("charger_id"): str,
        # A car's id, "guest", or None to let EV Planner find the car again.
        vol.Required("occupant"): vol.Any(None, str),
    }
)
@websocket_api.async_response
@_errors
async def ws_charger_occupant(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The household says which car is at a charger."""
    household = _household(hass, msg)
    who = msg["occupant"]
    if msg["charger_id"] not in household.chargers or (
        who is not None and who not in (OCCUPANT_GUEST, OCCUPANT_ALLOWED) and who not in household.vehicles
    ):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="car_not_found")
    await household.pairing.async_set(msg["charger_id"], who)
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_image",
        ENTRY: str,
        vol.Required("target_id"): str,
        vol.Required("image_id"): vol.Any(None, vol.Match(r"^[0-9a-f]{32}$")),
        vol.Optional("cutout", default=False): bool,
    }
)
@websocket_api.async_response
@_errors
async def ws_set_image(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Give a car or charger a photo uploaded with image_upload; answers with the photos nothing uses any more."""
    unused = _household(hass, msg).set_image(msg["target_id"], msg["image_id"], msg["cutout"])
    connection.send_result(msg["id"], {"unused": unused})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/restore_image",
        ENTRY: str,
        vol.Required("target_id"): str,
    }
)
@websocket_api.async_response
@_errors
async def ws_restore_image(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Undo a cut-out: back to the photo it was made from."""
    unused = _household(hass, msg).restore_image(msg["target_id"])
    connection.send_result(msg["id"], {"unused": unused})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/layout", ENTRY: str, vol.Required("layout"): dict})
@websocket_api.require_admin
@websocket_api.async_response
@_errors
async def ws_layout(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Where an administrator placed things in the house picture: the things, the wires, the panels, the labels."""
    household = _household(hass, msg)
    household.set_layout(msg["layout"])
    connection.send_result(msg["id"], {"layout": household.layout})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/vehicle_trip",
        ENTRY: str,
        vol.Required("vehicle_id"): str,
        vol.Optional("kind"): vol.Any(None, vol.All(cv.string, vol.Length(min=1, max=40))),
        vol.Optional("date"): vol.Any(None, cv.date),
        vol.Optional("target"): vol.Any(None, PERCENT),
        vol.Optional("time"): vol.Any(None, vol.Match(r"^([01]\d|2[0-3]):[0-5]\d$")),
        # The climate before it: on (True) or at a temperature.
        vol.Optional("climate"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=10, max=32)), cv.boolean),
        # Only the target of the trip that is set: its time and the rest are kept (the battery's handle).
        vol.Optional("only_target"): cv.boolean,
    }
)
@websocket_api.async_response
@_errors
async def ws_vehicle_trip(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """A preset (tomorrow morning, this afternoon, the weekend, a holiday), or back to the week plan."""
    household = _household(hass, msg)
    _vehicle(household, msg["vehicle_id"])
    if msg.get("only_target"):
        at = await household.async_trip_target(msg["vehicle_id"], msg.get("target"))
        connection.send_result(msg["id"], {"at": at.isoformat() if at else None})
        return
    at = await household.async_set_trip(
        msg["vehicle_id"],
        msg.get("kind"),
        day=msg.get("date"),
        target=msg.get("target"),
        at_time=msg.get("time"),
        climate=msg.get("climate"),
    )
    connection.send_result(msg["id"], {"at": at.isoformat() if at else None})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/vehicle_climate",
        ENTRY: str,
        vol.Required("vehicle_id"): str,
        vol.Required("on"): cv.boolean,
        vol.Optional("temperature"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=10, max=32))),
    }
)
@websocket_api.async_response
@_errors
async def ws_vehicle_climate(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Start or stop the car's climate now."""
    household = _household(hass, msg)
    _vehicle(household, msg["vehicle_id"])
    await household.async_climate(msg["vehicle_id"], msg["on"], msg.get("temperature"))
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/selftest", ENTRY: str, vol.Optional("live", default=False): cv.boolean}
)
@websocket_api.require_admin
@websocket_api.async_response
@_errors
async def ws_selftest(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Test the setup now (Admin): the checks, and with ``live`` a start and stop of a car that is plugged in."""
    result = await _household(hass, msg).selftest.async_run(live=msg["live"])
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/charger_entity",
        ENTRY: str,
        vol.Required("charger"): str,
        vol.Required("role"): vol.In([role for role, _key in CHARGER_ROLES]),
        vol.Required("entity_id"): cv.entity_id,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
@_errors
async def ws_charger_entity(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The setup test's "Brug den nye": a charger's entity that does not answer, set to the one that took its place
    (2.5.0b84). Only an entity of the same kind that answers; the household is reloaded with it."""
    household = _household(hass, msg)
    entry = household.config_entry
    subentry = entry.subentries.get(msg["charger"])
    key = dict(CHARGER_ROLES)[msg["role"]]
    old = subentry.data.get(key) if subentry is not None else None
    state = hass.states.get(msg["entity_id"])
    if (
        subentry is None
        or not old
        or str(old).split(".", 1)[0] != msg["entity_id"].split(".", 1)[0]
        or state is None
        or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)
    ):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="bad_entity")
    household.events.add(dt_util.now(), "charger_entity", charger=subentry.title, old=old, new=msg["entity_id"])
    hass.config_entries.async_update_subentry(entry, subentry, data={**subentry.data, key: msg["entity_id"]})
    connection.send_result(msg["id"], {"entity_id": msg["entity_id"]})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/check",
        ENTRY: str,
        vol.Required("finding"): vol.All(cv.string, vol.Length(max=120)),
        vol.Required("action"): vol.In(["fix", "hide", "undo"]),
    }
)
@websocket_api.async_response
@_errors
async def ws_check(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """A settings check's card: put it right (and say whether it can be undone), hide it, or undo the fix."""
    checks = _household(hass, msg).checks
    finding = msg["finding"]
    if msg["action"] == "fix":
        connection.send_result(msg["id"], {"undo": await checks.async_fix(finding)})
        return
    if msg["action"] == "hide":
        await checks.async_hide(finding)
    else:
        await checks.async_undo(finding)
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/help_bundle",
        ENTRY: str,
        vol.Optional("message", default=""): vol.All(cv.string, vol.Length(max=2000)),
        vol.Optional("full_log", default=False): cv.boolean,
    }
)
@websocket_api.async_response
@_errors
async def ws_help_bundle(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Få hjælp (2.5.0b78): the help package, cleaned, its reference code and a GitHub issue filled in. Nothing is
    sent: the app shows it, and the person shares it, opens the issue or sends it (help_send)."""
    household = _household(hass, msg)
    result = await async_help_bundle(hass, household, msg["message"], dt_util.now(), msg["full_log"])
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/help_send",
        ENTRY: str,
        vol.Optional("reference"): vol.Any(None, vol.All(cv.string, vol.Length(max=12))),
        vol.Optional("message", default=""): vol.All(cv.string, vol.Length(max=2000)),
        vol.Optional("full_log", default=False): cv.boolean,
        vol.Optional("image"): vol.Any(
            None,
            {
                vol.Required("type"): vol.In(["image/jpeg", "image/png", "image/webp"]),
                vol.Required("data"): vol.All(cv.string, vol.Length(max=3_000_000)),
            },
        ),
    }
)
@websocket_api.async_response
@_errors
async def ws_help_send(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Få hjælp, phase B (2.5.0b79): send the package (and a screenshot) to EV Planner's help, with a tap."""
    household = _household(hass, msg)
    result = await household.help.async_send(
        msg["message"], full_log=msg["full_log"], image=msg.get("image"), code=msg.get("reference")
    )
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/help_replies", ENTRY: str})
@websocket_api.async_response
@_errors
async def ws_help_replies(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The packages sent, and the developer's answers to them."""
    connection.send_result(msg["id"], {"sent": await _household(hass, msg).help.async_replies()})


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    for command in (
        ws_subscribe,
        ws_state,
        ws_vehicle_set,
        ws_vehicle_trip,
        ws_vehicle_climate,
        ws_vehicle_preview,
        ws_guest_set,
        ws_guest_preview,
        ws_guest_lookup,
        ws_guest_plan,
        ws_guest_new,
        ws_guest_charge_now,
        ws_guest_stop,
        ws_set_image,
        ws_charger_occupant,
        ws_restore_image,
        ws_delete_history,
        ws_outside_price,
        ws_outside_add,
        ws_settings,
        ws_insight,
        ws_history,
        ws_layout,
        ws_selftest,
        ws_charger_entity,
        ws_check,
        ws_help_bundle,
        ws_help_send,
        ws_help_replies,
    ):
        websocket_api.async_register_command(hass, command)
