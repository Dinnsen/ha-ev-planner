"""The household coordinator: prices, cars, chargers and the guest.

EV Planner does not poll. It reacts to the price sensor, the cars' and
chargers' entities, user input, and a one-minute tick that decides what each
charger should do now (plans start and end on whole minutes, and the low
price rule follows the current price).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from functools import partial
import logging
import math
import re
from typing import Any, Literal

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfEnergy, UnitOfPower
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.helpers.translation import async_get_translations
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .catalog import (
    STOP_ENDS_KIND,
    charging_map,
    entity_lag,
    entity_platform,
    inverted_switch,
    is_fault,
    pause_budget,
    plug_map,
    plugged_from,
    read_charging,
    read_plug,
    states_list,
    stop_kind,
    word_of,
)
from .checks import Checks, finding
from .const import (
    ACTION_CHARGE_NOW,
    ACTION_FEWER,
    ACTION_FOLLOW_PLAN,
    ACTION_KEEP_NIGHT,
    ACTION_OUTSIDE,
    ACTION_OUTSIDE_FREE,
    ACTION_REPLY,
    ACTION_SWAP_NIGHT,
    AWAY_CONFIRM,
    BLIP_HOLD,
    BLIP_KWH,
    CALENDAR_LOOKAHEAD,
    CALENDAR_REFRESH,
    CHARGER_AUTO,
    COMMAND_REPEAT,
    COMMAND_TIMEOUT,
    CONF_CALENDAR_KEYWORD,
    CONF_CAR_CURRENT_LIMIT,
    CONF_CHARGER,
    CONF_CLIMATE_ENTITY,
    CONF_CONNECTED_ENTITY,
    CONF_COUNTRY,
    CONF_CURRENCY,
    CONF_CURRENT_ENTITY,
    CONF_ENERGY_ENTITY,
    CONF_EXPORT_PRICE,
    CONF_EXPORT_PRICE_ENTITY,
    CONF_HOME,
    CONF_MOTORAPI_KEY,
    CONF_NOTIFY,
    CONF_PLATE_PROVIDER,
    CONF_PLUGGED_STATES,
    CONF_POWER,
    CONF_POWER_ENTITY,
    CONF_PRICE_ADD,
    CONF_PRICE_ENTITY,
    CONF_SITE,
    CONF_SITE_PRICE_ENTITY,
    CONF_SOC_ENTITY,
    CONF_SUPPLY_GUARD,
    CONF_SUPPLY_SHARE,
    CONF_SUPPLY_WAIT,
    CONF_SWITCH_ENTITY,
    CONF_SWITCH_OFF,
    CONF_SWITCH_ON,
    CONF_TARGET_ENTITY,
    CONF_UNPLUGGED_STATES,
    CONNECTED_NONE,
    CONNECTED_OTHER,
    CONNECTED_UNKNOWN,
    CONTROL_BACKOFF,
    CONTROL_CAR,
    CONTROL_CHARGE,
    CONTROL_CHARGER,
    CONTROL_FAILS_ISSUE,
    CONTROL_NONE,
    CONTROL_PAUSE,
    CONTROL_RELEASED,
    COUNTRY_DENMARK,
    DEFAULT_CHARGE_POWER,
    DEFAULT_COUNTRY,
    DEFAULT_CURRENCY,
    DEFAULT_PLATE_PROVIDER,
    DEFAULT_UNPLUGGED_STATES,
    DOMAIN,
    ERROR_LIMIT_NOT_ABOVE_SOC,
    EVENT_NOTIFICATION_ACTION,
    EVENT_NOTIFICATION_CLEARED,
    FORGET_RESUME,
    GUEST_CHARGING,
    GUEST_PLANNED,
    GUEST_STOPPED,
    HOLD_UNKNOWN_AFTER,
    ISSUE_CHARGER_MISSING,
    ISSUE_CONTROL_FAILED,
    ISSUE_PRICE_ENTITY_MISSING,
    ISSUE_SOC_SHARED,
    LIVE_MIN_INTERVAL,
    MIN_REST,
    MODE_CHARGE_NOW,
    MODE_OFF,
    MODE_PAUSE,
    MODE_SMART,
    MODES,
    MOVED_KEYS,
    NO_CHARGER,
    OCCUPANT_GUEST,
    OUTSIDE_ON_OWN,
    OUTSIDE_ON_TIMES,
    OUTSIDE_ON_TOLD,
    OUTSIDE_ON_WITHIN,
    PAIR_ASK_AFTER,
    PAIR_ASK_CAR_AT,
    PANEL_MODE_DEFAULTS,
    PANEL_MODE_FUTURISTIC,
    PANEL_MODE_SIMPLE,
    PART_KEYS,
    PART_TYPES,
    PAUSED_BY_CURRENT,
    PLANNING_HORIZON,
    PROBLEM_BACKOFF,
    PROBLEM_RECHECK,
    REASON_CHARGE_NOW,
    REASON_LOW_PRICE,
    REASON_LOW_SOC,
    REASON_NO_ROOM,
    REASON_PLANNED,
    REASON_PREHEAT,
    REASON_SOLAR,
    REASON_WAITING,
    RECALCULATE_DELAY,
    RECALCULATE_MAX_WAIT,
    REMINDER_MAX_REPEATS,
    SAVE_COUNTERS,
    SET_AFTERNOON,
    SET_CALENDAR_KEYWORD,
    SET_CHARGE_ON_LATE,
    SET_CLIMATE_AUTO,
    SET_CLIMATE_BELOW,
    SET_CLIMATE_ENTITY,
    SET_CLIMATE_MINUTES,
    SET_CLIMATE_PLUGGED,
    SET_CLIMATE_TEMP,
    SET_DAY_CLIMATE,
    SET_DAY_FIXED,
    SET_DAY_LIMIT_FOR,
    SET_DAY_ONCE,
    SET_DAY_TARGETS,
    SET_EVENING,
    SET_HOLD_UNKNOWN,
    SET_KNOWN_PRICES,
    SET_LIVE,
    SET_MANUAL_SOC,
    SET_MIDDAY,
    SET_MODE,
    SET_MORNING,
    SET_NOTIFY_AWAY,
    SET_NOTIFY_DONE,
    SET_NOTIFY_PLUG,
    SET_NOTIFY_RECEIPT,
    SET_NOW_TARGET,
    SET_PAUSE_BY_CURRENT,
    SET_PHASES,
    SET_PREHEAT_CHARGE,
    SET_PREHEAT_GRID,
    SET_PREHEAT_LIMIT_FROM,
    SET_RECOGNITION,
    SET_REMINDER,
    SET_REMINDER_DAYS,
    SET_REMINDER_HORIZON,
    SET_REMINDER_PRICE,
    SET_REMINDER_PRICE_ENABLED,
    SET_REMINDER_REPEAT,
    SET_REMINDER_SOC,
    SET_REMINDER_TIME,
    SET_SCHEDULE,
    SET_TARGET_SOC,
    SET_TARGET_STEP,
    SET_TRIP,
    SET_TRIP_LIMIT_FROM,
    SHOWN_FORECAST,
    SITE_HOME,
    STORAGE_KEY,
    STORAGE_VERSION,
    SUBENTRY_CHARGER,
    SUBENTRY_SITE,
    SUBENTRY_VEHICLE,
    TARGET_STEP_AUTO,
    TARGET_STEPS,
    TRIP_ONCE,
    UNPLUG_CONFIRM,
    VERIFY_BACKOFF,
    VERIFY_DELAY,
    VERIFY_UNKNOWN_TRIES,
    WEEKDAYS,
    WIDGET_MIN_INTERVAL,
)
from .curator import BY_INSIGHT, BY_SELF, Curator
from .departures import (
    ceiling as departure_ceiling,
    deadline as departure_deadline,
    departures as household_departures,
    find as find_departure,
    from_cars as departures_from_cars,
    with_afternoon,
)
from .events import EventLog
from .guard_plans import PlanGuard
from .guest import GuestSession
from .help import Help
from .home import HomeInfo
from .house_meter import INCLUDES_AUTO, MeterWatch, includes
from .insight import INSIGHT_SETTINGS, SET_INSIGHT, SET_INSIGHT_NOTIFY, SET_INSIGHT_USE, Insight, hourly
from .layout import clean_layouts
from .learning import MIN_POWER_KW
from .notifications import COLOR_CHARGE, COLOR_ERROR, COLOR_WARN, Notifier, battery_icon, tag_for
from .pairing import Pairing, Recognition, Site
from .planner import FULL_WITHIN, PlanError, PriceSlot, Segment, segments_to_schedule
from .prices import extract_price_slots
from .rules import (
    Car,
    Decision,
    VehiclePlan,
    cheap_ceiling,
    current_price,
    decide,
    fallback_plan,
    in_segments,
    keep_fallback,
    keep_previous,
    parse_hhmm,
    plan_vehicle,
    trip_deadline,
)
from .selftest import SelfTest
from .soc_estimate import reading_time as soc_reading_time
from .solar_control import SolarControl
from .stromligning import forecast_sibling
from .supply import HouseForecast, kw
from .supply_control import PHASES_BY, SupplyControl
from .vehicle import CHARGE_EFFICIENCY, Vehicle, elapsed, to_float

# The week's target is there within this (%): no start for less (2.5.0b89).
STEER_CLOSE = 1.0
# A charge this small (kWh) is not said as "Ladet" (2.5.0b89).
DONE_LEAST_KWH = 1.0
_LOGGER = logging.getLogger(__name__)
# The decisions that charge for the next departure, and so raise the car's own limit for its target (2.5.2b39).
# (Not a low price: an hour cheap in the morning before the car leaves is the stay before; a step over the limit raises
# it for its own level, as before.)
FOR_THIS_DEPARTURE = (REASON_PLANNED, REASON_CHARGE_NOW, REASON_LOW_SOC)

type EVPlannerConfigEntry = ConfigEntry[Household]

TICK = timedelta(minutes=1)
# Warmth from the grid (rule 26): a car within this of its own limit takes only the warmth, and a climate that cannot
# be read counts as running this long after its own start time.
PREHEAT_AT_LIMIT = 1.0
PREHEAT_AFTER_MINUTES = 10
# A car at its target that draws from its charger this close to its departure takes warmth (rule 30).
AROUND_DEPARTURE = timedelta(hours=1)
# A car held at 0 A that draws at least this (kW) by its charger's or its own reading charges after all.
DRAWS_KW = 0.5
# A charger's meter that has not moved for this long while the car charges is not waited for (2.5.1b7).
METER_STILL = timedelta(minutes=5)
ENFORCE_AFTER_PLUG_IN = timedelta(minutes=3)
# A car's report and another charger's within this of each other: the car is at that charger (2.5.2b35).
WRONG_CHARGER_WINDOW = timedelta(minutes=15)
# ... and shown only once it has stood this long: a charger that reports late has caught up by then.
WRONG_CHARGER_SETTLE = timedelta(minutes=10)
# The "plugged in" message waits this long for the car and the charger to find each other and the plan,
# and is given up after the second.
PLUG_NOTE_AFTER = timedelta(seconds=60)
PLUG_NOTE_WITHIN = timedelta(minutes=30)
# A car that says it is plugged in while its charger says nothing is, for this long, is at another charger.
ELSEWHERE_AFTER = timedelta(minutes=5)
# A car's limit that still reads what it was this soon after EV Planner set it is a late report, not a change.
LIMIT_REPORT_LAG = timedelta(minutes=15)
# A session without a charging sensor ends when the charge level has not risen for this long.
IDLE_END = timedelta(minutes=30)
# language: the language of notifications; "auto" follows Home Assistant's language.
# house: which picture of a house the Home tab shows.
# The evening status, unless the household changed it: every evening at 22, every car. Off for a new household since
# 2.5.0b112 (the owner's decision: fewer messages); a household from before keeps it on (OLD_EVENING_ON, written once).
EVENING_DEFAULT: dict[str, Any] = {
    "on": False,
    "at": "22:00",
    "days": [0, 1, 2, 3, 4, 5, 6],
    "cars": "all",
    "plugged": "all",
    "live": False,
}
SETTINGS_DEFAULTS: dict[str, Any] = {
    "bill_price": None,
    "payment_text": "",
    "language": "auto",
    "house": "classic",
    "houses": {},
    # Notifications: all on or off (a switch), and quiet hours with none (e.g. 22:00-06:00).
    # The calendars with the household's trips; each car finds its own by its word in them.
    "calendars": [],
    "notify_enabled": True,
    "quiet_enabled": False,
    # Guests at the household's chargers (GitHub #46; 2.5.1b4): off hides the guest everywhere and the "A guest"
    # answer to "which car?".
    "guests": True,
    # "Sparet" shown in the app (a user, #62; 2.5.2b41): off hides every amount saved.
    "show_savings": True,
    "quiet_from": "22:00",
    "quiet_to": "06:00",
    # What is held back in the quiet hours comes as one message when they end ("digest"), or not at all ("drop").
    "quiet_after": "digest",
    # How many steps "How careful" has (eleven since 2.5.0b32); an old choice is moved once.
    "insight_steps": 11,
    # Whether the afternoon departure (2.5.0b32) has been added to a household's own list.
    "afternoon_added": True,
    # The week plan (2.5.0b35) steers the charging by default: switched on once for a household that had it off.
    "weekplan_on": True,
    # The message centre: each kind of message's own choices, {kind: {on, cars, to, through, icon, color, live, at, days, plugged}}.
    "messages": {},
    # Holidays and special days (Hverdagsro's days): {day: {on, before, after, date}}, and the birthdays.
    "days": {},
    "day_people": [],
    # Who chooses the messages: the household, card by card ("self"), or Insight ("insight"), and the hours Insight
    # may send in (2.5.0b83).
    "messages_by": "self",
    "messages_from": "07:00",
    "messages_to": "21:30",
    "messages_fewer": [],
    # The house's meter counts the cars: "auto" (as learned), "yes" or "no" (2.5.0b77).
    "house_includes_cars": INCLUDES_AUTO,
    # The departures a car can be set to (None: the defaults; see departures.py).
    "departures": None,
    # The phones messages go to (None: those chosen in the integration's options before 2.5).
    "phones": None,
    # Added to every price (None: the integration's options before 2.5), and the widgets' refresh.
    "price_add": None,
    "update_widgets": None,
    # Each place's guard and sharing: {the place's id: {supply_guard, supply_wait, supply_share}}.
    "places": {},
    # The chargers that pause a car by their current instead of their switch (an Easee charger's option, 2.5.0b109).
    SET_PAUSE_BY_CURRENT: [],
    # The chargers that hold a car EV Planner does not know (2.5.2b28).
    SET_HOLD_UNKNOWN: [],
    # The new car recognition steers (2.5.2b32): off for everyone until the household turns it on.
    SET_RECOGNITION: False,
    # Insight: the log, the evening's message, the window the cars are not moved in, and the plan following it.
    **INSIGHT_SETTINGS,
}
# 2.5.0b112: the message settings whose defaults went off, as they were before. A household that existed before this
# version gets them written into its settings and each of its cars' settings once (where none was stored), so it
# keeps exactly the messages it had; a new household, and a car added later, have the new defaults.
OLD_CAR_MESSAGES: dict[str, bool] = {SET_NOTIFY_PLUG: True, SET_NOTIFY_RECEIPT: True, SET_NOTIFY_AWAY: True}
OLD_EVENING_ON = True
# The markers that the steps of 2.5.0b112 are done (kept with the household's settings): the old message defaults
# written, and learning switched on. Never taken again, so a household that turns learning off keeps it off.
SET_MESSAGES_KEPT = "messages_defaults_kept"
# Each car's and charger's status sensor got its "plugged in" list once (2.5.2b30).
SET_PLUG_STATES_ADDED = "plug_states_added"
# The house's forecast learned while a car was counted on one phase it did not charge on was cleared once (2.5.2b31).
SET_PHASES_FORECAST_CLEARED = "phases_forecast_cleared"
# The states a plug sensor has shown: this far back, for the list and for the checks.
PLUG_SEEN_FOR = timedelta(days=7)
# A plug sensor with only on and off: no list.
ON_OFF_DOMAINS = ("binary_sensor", "switch", "input_boolean")


async def async_states_seen(
    hass: HomeAssistant, entity_ids: list[str], start: datetime, end: datetime
) -> dict[str, set[str]] | None:
    """Each entity's states between ``start`` and ``end`` in the recorder; None when the recorder cannot say."""
    try:
        from homeassistant.components.recorder import get_instance, history

        result: dict[str, list[Any]] = await get_instance(hass).async_add_executor_job(
            lambda: history.get_significant_states(
                hass,
                start,
                end,
                entity_ids,
                include_start_time_state=True,
                significant_changes_only=False,
                minimal_response=True,
                no_attributes=True,
            )
        )
    except Exception as err:  # no recorder, or not yet: tried again at the next start
        _LOGGER.debug("No history of the plug sensors: %s", err)
        return None
    out: dict[str, set[str]] = {entity_id: set() for entity_id in entity_ids}
    for entity_id, rows in (result or {}).items():
        for row in rows:
            value = (
                row.state
                if isinstance(row, State)
                else row.get("state", row.get("s"))
                if isinstance(row, dict)
                else None
            )
            if value is not None:
                out.setdefault(entity_id, set()).add(str(value))
    return out


SET_LEARNING_ON = "learning_on"
# What 2.3.x stored (2.3.0 had no choice of pages; 2.5.0b111): the household's settings and the file's own keys. A
# household whose file has anything else, or a car with "late_target" (stored since 2.4.0b1), ran a 2.4/2.5 beta.
SETTINGS_23 = frozenset({"bill_price", "payment_text", "language", "house", "houses"})
STORED_23 = frozenset(
    {
        "actuators",
        "vehicles",
        "chargers",
        "sites",
        "guest",
        "supply_forecast",
        "solar",
        "settings",
        "images",
        "image_originals",
        "layout",
    }
)


def mode_default_of(stored: Any) -> str:
    """The mode a person who chose none lands on (2.5.0b111), from what the household had stored before this version.

    A new household (nothing stored) and one from 2.3.x get Classic: simple, manual planning. A household that ran a
    2.4/2.5 beta, where the newer pages were what one had without choosing, keeps Futuristic. Decided once: the
    answer is stored with the household, so what this version writes later does not change it.
    """
    if not isinstance(stored, dict):
        return PANEL_MODE_SIMPLE
    kept = stored.get("mode_default")
    if kept in PANEL_MODE_DEFAULTS:
        return str(kept)
    settings = stored.get("settings")
    vehicles = stored.get("vehicles")
    beta = (
        bool(set(stored) - STORED_23 - {"mode_default"})
        or (isinstance(settings, dict) and bool(set(settings) - SETTINGS_23))
        or (
            isinstance(vehicles, dict)
            and any(isinstance(car, dict) and "late_target" in car for car in vehicles.values())
        )
    )
    return PANEL_MODE_FUTURISTIC if beta else PANEL_MODE_SIMPLE


# A place where a car that is not the household's charges as soon as it is plugged in (a summer house let out).
PLACE_OPEN = "open_charging"
# "Vi lader også her på et ladepunkt, EV Planner ikke ser" (2.5.2b32): "sat i her" alone places no car in EV Planner's
# charger at this place; the car's own plug-in must fit the charger's (used by the new car recognition).
PLACE_OTHER_POINTS = "other_charge_points"
PLACE_SETTINGS = (CONF_SUPPLY_GUARD, CONF_SUPPLY_WAIT, CONF_SUPPLY_SHARE, PLACE_OPEN, PLACE_OTHER_POINTS)
# How long an open charger's switch is left after it was turned on, before it is tried again.
OPEN_RETRY = timedelta(minutes=2)
TRIP_TARGET = re.compile(r"(\d{2,3})\s*%")
# "fuld", "fuldt opladet", "full": the whole battery.
TRIP_FULL = re.compile(r"\b(fuld|fuldt|full|fully)\b", re.IGNORECASE)
# The climate: a word for it, and maybe a temperature ("klima 22°", "forvarm 21 grader", "preheat 20C").
TRIP_CLIMATE = re.compile(r"\b(klima\w*|climate|forvarm\w*|opvarm\w*|preheat\w*|precondition\w*)\b", re.IGNORECASE)
TRIP_DEGREES = re.compile(r"(\d{2}(?:[.,]\d)?)\s*(?:°|grader|grad|degrees|deg\b|c\b)", re.IGNORECASE)
# The temperature right after the word for the climate: "klima 21,5".
TRIP_CLIMATE_AT = re.compile(
    r"\b(?:klima\w*|climate|forvarm\w*|opvarm\w*|preheat\w*|precondition\w*)\s*(\d{2}(?:[.,]\d)?)(?![\d:])",
    re.IGNORECASE,
)
# A time in the text is the departure: "Elroq 7:15", "kl. 6.45" (not "21,5" or "80 %").
TRIP_TIME = re.compile(r"(?<![\d.,:])(\d{1,2})[:.](\d{2})(?![\d%])")
# A departure that is not the event's start ("afgang 7:30", "kører kl. 7.15", "leave 07:30").
TRIP_LEAVE = re.compile(
    r"\b(?:afgang|afg\.?|kører|køre|kør|leave|leaving|depart\w*)\s*(?:kl\.?|at)?\s*(\d{1,2})[:.](\d{2})\b",
    re.IGNORECASE,
)
TOGGLE_DOMAINS = ("switch", "input_boolean", "light", "fan")
# A charger's start and stop as a dropdown (GitHub #51: go-e's "Force state", Neutral/Off/On).
SELECT_DOMAINS = ("select", "input_select")
OPTION_OFF = ("off", "1", "dont_charge", "don't_charge", "do_not_charge", "force_off", "stop", "fra", "no_charge")
OPTION_ON = ("on", "2", "charge", "force_on", "start", "til")


def _option_key(option: str) -> str:
    return option.strip().lower().replace("\u2019", "'").replace(" ", "_").replace("-", "_")


def guess_option(options: Sequence[str], names: Sequence[str]) -> str | None:
    """The dropdown's option that is one of ``names`` (as the charger's integration calls it), or None."""
    for name in names:
        for option in options:
            if _option_key(option) == name:
                return option
    return None


@dataclass(slots=True)
class Charger:
    """A charge point, from a charger subentry."""

    charger_id: str
    name: str
    config: dict[str, Any]
    connected: bool | None = None
    meter_last: float | None = None
    guest_last_sent: str | None = None
    # Who is at the charger, when that was found or chosen: a car's id, or ``guest``.
    occupant: str | None = None
    # How it was found ("found", "only_charger" or "chosen"), and when the charger got its car
    # (None: before EV Planner saw it).
    found_by: str | None = None
    plugged_at: datetime | None = None
    # The household has a question about this charger on its phones.
    asked: bool = False
    # When the charger was last turned on for a car that is not the household's (an open place).
    opened_at: datetime | None = None
    # Held at 0 A to pause a car (2.5.0b109), and the current it had before (None: not known).
    held: bool = False
    held_before: float | None = None
    # "Hold laderen, til bilen er kendt" (2.5.2b28): switched off for a car nobody knows (or for no car), the car
    # allowed this time (until it is unplugged), since when a car nobody knows has been at it, when the switch was
    # last turned off for it, and whether the household was told this plug-in.
    hold_sent: bool = False
    allowed: bool = False
    unknown_since: datetime | None = None
    hold_tried_at: datetime | None = None
    hold_told: bool = False
    # Its switch was off for a car that has let go of it (unplugged, or set to Fra): switched on again once nothing
    # holds it off (2.5.2b28). A car controlled by its own switch at the same charger could not charge after it.
    hand_back: bool = False
    # When its energy meter last stood still while a car charged (2.5.1b7): the setup test says so for a while.
    meter_still_at: datetime | None = None
    # When its energy meter last went up: it draws, whatever its power says (2.5.1b7).
    meter_moved_at: datetime | None = None
    # When its own lever last paused a car (2.5.2b32): over its budget the car's own lever pauses (Zaptec).
    pause_log: list[datetime] = field(default_factory=list)
    # The new car recognition's conclusion while it steers (2.5.2b32): who is in it (a car's id, "foreign" for a car
    # that is not the household's, "allowed"), and whether it cannot tell ("Styres ikke nu").
    model_occupant: str | None = None
    hands_off: bool = False

    @property
    def power(self) -> float:
        return to_float(self.config.get(CONF_POWER)) or DEFAULT_CHARGE_POWER

    @property
    def switch_entity(self) -> str | None:
        return self.config.get(CONF_SWITCH_ENTITY) or None

    @property
    def energy_entity(self) -> str | None:
        return self.config.get(CONF_ENERGY_ENTITY) or None

    @property
    def connected_entity(self) -> str | None:
        return self.config.get(CONF_CONNECTED_ENTITY) or None

    @property
    def power_entity(self) -> str | None:
        return self.config.get(CONF_POWER_ENTITY) or None

    @property
    def unplugged_states(self) -> list[str]:
        return states_list(self.config.get(CONF_UNPLUGGED_STATES) or DEFAULT_UNPLUGGED_STATES)

    @property
    def plugged_states(self) -> list[str]:
        """The states that mean a car (2.5.2b30); empty: every state that is not "no car", as before."""
        return states_list(self.config.get(CONF_PLUGGED_STATES))

    def read_connected(self, state: str | None, known: Mapping[str, bool | None] | None = None) -> bool | None:
        """A car, no car, or not known (a fault, the charger offline, a state not on the lists): ``read_plug``."""
        return read_plug(state, self.plugged_states, self.unplugged_states, known)


def meter_value(state: State | None) -> float | None:
    """An energy meter reading in kWh."""
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    value = to_float(state.state)
    if value is None:
        return None
    unit = state.attributes.get("unit_of_measurement")
    if unit == UnitOfEnergy.WATT_HOUR:
        return value / 1000
    if unit == UnitOfEnergy.MEGA_WATT_HOUR:
        return value * 1000
    return value


def power_value(state: State | None) -> float | None:
    """A power reading in kW."""
    value = state_float(state)
    if value is None or state is None:
        return None
    unit = state.attributes.get("unit_of_measurement")
    if unit == UnitOfPower.WATT:
        return value / 1000
    if unit == UnitOfPower.MEGA_WATT:
        return value * 1000
    return value


def state_float(state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
        return None
    return to_float(state.state)


# A current limit (A) that caps a car's power (GitHub #59, 2.5.2b33): one outside this is no limit EV Planner trusts.
MIN_CAP_AMPS = 6.0
MAX_CAP_AMPS = 80.0
# A charge held below this share of what the car takes (by its charger or its own limit) teaches no power (2.5.2b33).
LIMITED_SHARE = 0.95


# Charging on after the ready-by time is for a car that was plugged in at least this long before it.
LATE_PLUGGED_BEFORE = timedelta(minutes=30)


def climate_sibling(hass: HomeAssistant, entity_id: str, word: str, domain: str | None = None) -> str | None:
    """The entity beside a climate start button: ``button.car_preclimate_start`` → ``..._stop`` or ``..._status``."""
    own_domain, name = entity_id.split(".", 1)
    for start in ("_start", "_on"):
        if name.endswith(start):
            sibling = f"{domain or own_domain}.{name.removesuffix(start)}_{word}"
            return sibling if hass.states.get(sibling) is not None else None
    return None


def device_climate(hass: HomeAssistant, vehicle: Vehicle) -> str | None:
    """The climate entity of the car's own device (the device its charge level comes from), when it has one."""
    registry = er.async_get(hass)
    for entity_id in (vehicle.soc_entity, vehicle.config.get(CONF_TARGET_ENTITY), vehicle.refresh_entity):
        entry = registry.async_get(entity_id) if isinstance(entity_id, str) else None
        if entry is None or entry.device_id is None:
            continue
        found = sorted(
            e.entity_id
            for e in er.async_entries_for_device(registry, entry.device_id)
            if e.domain == "climate" and not e.disabled_by
        )
        if found:
            return found[0]
    return None


# Words in a car's temperature sensors: inside the car, and outside it.
INSIDE_WORDS = ("inside", "interior", "cabin", "indoor", "inde", "innen")
OUTSIDE_WORDS = ("outside", "exterior", "ambient", "outdoor", "ude", "aussen", "außen")


def device_temperatures(hass: HomeAssistant, vehicle: Vehicle) -> tuple[str | None, str | None]:
    """The car's own inside and outside temperature sensors (on the device its charge level comes from)."""
    registry = er.async_get(hass)
    inside = outside = None
    for entity_id in (vehicle.soc_entity, vehicle.climate_entity):
        entry = registry.async_get(entity_id) if isinstance(entity_id, str) else None
        if entry is None or entry.device_id is None:
            continue
        for item in sorted(er.async_entries_for_device(registry, entry.device_id), key=lambda e: e.entity_id):
            if item.domain != "sensor" or item.disabled_by:
                continue
            if (item.device_class or item.original_device_class) != "temperature":
                continue
            text = f"{item.entity_id} {item.original_name or ''} {item.translation_key or ''}".lower()
            if inside is None and any(word in text for word in INSIDE_WORDS):
                inside = item.entity_id
            elif outside is None and any(word in text for word in OUTSIDE_WORDS):
                outside = item.entity_id
        if inside or outside:
            break
    return inside, outside


def climate_temperature(wanted: float, attributes: Mapping[str, Any]) -> float:
    """The temperature as the climate entity takes it: within its range, in its steps (a Skoda: 16-29.5 in halves)."""
    low = to_float(attributes.get("min_temp"))
    high = to_float(attributes.get("max_temp"))
    step = to_float(attributes.get("target_temp_step")) or 0.5
    value = round(wanted / step) * step
    if low is not None:
        value = max(low, value)
    if high is not None:
        value = min(high, value)
    return round(value, 1)


def read_trip(text: str, start: datetime) -> tuple[datetime, float | None, float | bool | None]:
    """What a calendar event says: when the car leaves, how full, and the climate.

    The event's start is the departure, unless the text has a time ("Elroq 7:15", "afgang 7:30").
    "80 %" is the target, "fuld" or "full" 100 %. A word for the climate ("klima", "forvarm",
    "preheat") starts it before the departure, at the number after it ("klima 21,5") if there is one.
    """
    departure = start
    if leave := TRIP_LEAVE.search(text) or TRIP_TIME.search(text):
        hour, minute = int(leave.group(1)), int(leave.group(2))
        if hour < 24 and minute < 60:
            departure = start.replace(hour=hour, minute=minute, second=0, microsecond=0)
    target = None
    if match := TRIP_TARGET.search(text):
        target = max(10.0, min(100.0, float(match.group(1))))
    elif TRIP_FULL.search(text):
        target = 100.0
    climate: float | bool | None = None
    if TRIP_CLIMATE.search(text):
        climate = True
        if degrees := TRIP_CLIMATE_AT.search(text) or TRIP_DEGREES.search(text):
            value = float(degrees.group(1).replace(",", "."))
            if 10 <= value <= 32:
                climate = value
    return departure, target, climate


# A "cannot reach" from a plan made while the guard's meter is silent waits for the meter, at most until this long
# before the departure (2.5.2b44).
SHORT_HOLD_BEFORE = timedelta(hours=1)


class Household(DataUpdateCoordinator[None]):
    """Central state of one EV Planner household."""

    config_entry: EVPlannerConfigEntry
    # The panel and the cards that follow the state: told when the household is made again, and the
    # state made once for all of them at each update (websocket.py).
    ws_reload: set[Callable[[], None]] | None = None
    ws_state: dict[str, Any] | None = None

    @callback
    def async_update_listeners(self) -> None:
        self.ws_state = None
        super().async_update_listeners()

    def __init__(self, hass: HomeAssistant, entry: EVPlannerConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN}_{entry.entry_id}", update_interval=None)
        self.vehicles: dict[str, Vehicle] = {}
        self.chargers: dict[str, Charger] = {}
        # The places: the home, and the others (a summer house). The home is always there and has
        # the id "home" here, whatever its subentry is called; a household from before places were
        # parts of their own has its home's settings among its own, and they are read from there.
        legacy = {key: value for key in MOVED_KEYS if (value := self.config.get(key)) not in (None, "", [])}
        self.sites: dict[str, Site] = {SITE_HOME: Site(SITE_HOME, "", legacy)}
        self._site_keys: dict[str, str] = {}
        for subentry_id, subentry in entry.subentries.items():
            if subentry.subentry_type == SUBENTRY_VEHICLE:
                car = Vehicle(subentry_id, subentry.title, dict(subentry.data))
                if not car.config.get(CONF_CLIMATE_ENTITY):
                    car.found_climate = device_climate(hass, car)
                self.vehicles[subentry_id] = car
            elif subentry.subentry_type == SUBENTRY_CHARGER:
                self.chargers[subentry_id] = Charger(subentry_id, subentry.title, dict(subentry.data))
            elif subentry.subentry_type == SUBENTRY_SITE:
                if subentry.data.get(CONF_HOME) and SITE_HOME not in self._site_keys.values():
                    self._site_keys[subentry_id] = SITE_HOME
                    self.sites[SITE_HOME] = Site(SITE_HOME, subentry.title, {**legacy, **subentry.data})
                else:
                    self.sites[subentry_id] = Site(subentry_id, subentry.title, dict(subentry.data))
        # The parts of a place (the sun, a home battery, a heat pump): one of each kind for a place.
        for subentry_id, subentry in entry.subentries.items():
            kind = subentry.subentry_type
            if kind not in PART_TYPES:
                continue
            site = self.sites[self.site_key(subentry.data.get(CONF_SITE))]
            if kind in site.parts:
                continue
            site.parts[kind] = subentry_id
            for key in PART_KEYS[kind]:
                if key in subentry.data:
                    site.data[key] = subentry.data[key]
                else:
                    site.data.pop(key, None)
        self.pairing = Pairing(self)
        # The new car recognition (2.5.2b32): always in the shadow; it steers only with "Ny bil-genkendelse" on.
        self.recognition = Recognition(self)
        self.guest = GuestSession(hass, self)
        self.settings: dict[str, Any] = dict(SETTINGS_DEFAULTS)
        # Photos of the cars and chargers: {car or charger id: image_upload id}.
        self.images: dict[str, str] = {}
        # Where the household has placed things in the house picture (see layout.py).
        self.layout: dict[str, Any] = {}
        # The photo as it was before its background was cut away, so the cut can be undone.
        self.originals: dict[str, str] = {}
        # What happened and why, for the support export.
        self.events = EventLog(hass, entry.entry_id)
        # When each car was last told the guard stopped it (GitHub #49): at most once an hour.
        self._guard_told: dict[str, datetime] = {}
        # The log of the cars' days, trips and prices, and what is expected from it (off until turned on).
        self.insight = Insight(self)
        # Test your setup: the last result, and the test that runs by itself after an update.
        self.selftest = SelfTest(self)
        # Settings checks: findings with a fix in one tap, and those the household hides.
        self.checks = Checks(self)
        # Få hjælp, phase B: the packages sent to EV Planner's help, and their answers (2.5.0b79).
        self.help = Help(self)
        # The guard over the plans: a card while a car's plan does not agree with the week plan (2.5.0b82).
        self.plan_guard = PlanGuard(self)
        self.checks.sources.append(self.plan_guard.findings)
        # Whether the house's meter counts the cars, learned from the chargers' steps (2.5.0b77).
        self.house_meter = MeterWatch()
        self.checks.sources.append(self._house_meter_findings)
        self.notifier = Notifier(
            hass,
            self.notify_services,
            lambda kind, **data: self.events.add(dt_util.now(), kind, **data),
            quiet=self.notifications_held,
            off=lambda: not self.settings.get("notify_enabled", True),
            rules=lambda: self.settings.get("messages") or {},
            digest=lambda: self.settings.get("quiet_after", "digest") == "digest",
            curate=lambda kind, key, title, message: self.curator.take(kind, key, title, message),
        )
        # Insight vælger beskederne (2.5.0b83): only when the household chose it in the message centre.
        self.curator = Curator(self)
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY.format(entry_id=entry.entry_id))
        self._unsub: list[CALLBACK_TYPE] = []
        self._recalc_timer: CALLBACK_TYPE | None = None
        self._recalc_since: float | None = None
        self._recalc_force = False
        # One evaluation at a time: two at once would send the same command twice.
        self._control_lock = asyncio.Lock()
        # This minute's decision for each car, made before any is carried out (supply_control._coming).
        self.coming: dict[str, Decision] = {}
        # The cars told to charge before this minute's decisions (the second review of 2.5.2b40): a car only switched
        # that was told before, and draws nothing yet, is not one that starts now.
        self.told_before: set[str] = set()
        self._save_due: float | None = None
        # The states each plug sensor has shown, and when last (2.5.2b30): a state EV Planner does not know is said.
        self.plug_seen: dict[str, dict[str, str]] = {}
        self._slots_cache: dict[str, tuple[State | None, date, float, list[PriceSlot], State | None]] = {}
        # The day the evening status went out.
        self._evening_sent: str | None = None
        self._verify_unknown: dict[str, int] = {}
        self._verify_timers: dict[str, CALLBACK_TYPE] = {}
        self._unplug_timers: dict[str, CALLBACK_TYPE] = {}
        self._away_timers: dict[str, CALLBACK_TYPE] = {}
        # A switch something else turns on again after EV Planner turned it off (2.5.2b28): when EV Planner last
        # turned each on, when something else did, and when the household was last told.
        self._sent_on: dict[str, datetime] = {}
        self._outside_on: dict[str, list[datetime]] = {}
        self._outside_told: dict[str, datetime] = {}
        self._ask_timers: dict[str, list[CALLBACK_TYPE]] = {}
        # A supply for each place; ``supply`` is the home's.
        self.supplies: dict[str, SupplyControl] = {
            site_id: SupplyControl(self, site) for site_id, site in self.sites.items()
        }
        self.supply = self.supplies[SITE_HOME]
        # The sun and what the place draws, for each place; ``solar`` and ``home`` are the home's.
        self.solars: dict[str, SolarControl] = {
            site_id: SolarControl(self, site) for site_id, site in self.sites.items()
        }
        self.homes: dict[str, HomeInfo] = {site_id: HomeInfo(self, site) for site_id, site in self.sites.items()}
        self.solar = self.solars[SITE_HOME]
        self.home = self.homes[SITE_HOME]
        self._widgets_sent: datetime | None = None
        # The status words in Danish and English, for the summary line widgets show.
        self._status_texts: dict[str, dict[str, str]] = {}
        self._widgets_timer: CALLBACK_TYPE | None = None
        self._last_status: dict[str, str] = {}
        self._started = False
        self._rehold = False
        self.data = None
        # The mode a person who chose none lands on in the panel (2.5.0b111): Classic until the stored file says else.
        self.mode_default = PANEL_MODE_SIMPLE

    # ------------------------------------------------------------------
    # Configuration

    @property
    def config(self) -> dict[str, Any]:
        return {**self.config_entry.data, **self.config_entry.options}

    @property
    def price_entity(self) -> str:
        return str(self.config[CONF_PRICE_ENTITY])

    def site_price_entity(self, site_id: str | None) -> str:
        """The price sensor of a place: its own, or the household's."""
        site = self.sites.get(site_id or SITE_HOME)
        own = site.data.get(CONF_SITE_PRICE_ENTITY) if site is not None else None
        return str(own) if own else self.price_entity

    @property
    def price_add(self) -> float:
        value = self.settings.get("price_add")
        return to_float(value if value is not None else self.config.get(CONF_PRICE_ADD)) or 0.0

    @property
    def update_widgets(self) -> bool:
        value = self.settings.get("update_widgets")
        return bool(value if value is not None else self.config.get("update_widgets"))

    def open_place(self, site_id: str | None) -> bool:
        """At this place a car that is not the household's charges at once (a summer house let out)."""
        return bool(self.place_settings(site_id or SITE_HOME).get(PLACE_OPEN))

    def other_points(self, site_id: str | None) -> bool:
        """The household also charges at this place on a charge point EV Planner does not see (2.5.2b32)."""
        return bool(self.place_settings(site_id or SITE_HOME).get(PLACE_OTHER_POINTS))

    def recognition_checks(self, now: datetime) -> list[dict[str, Any]]:
        """Test opsætning's lines from what EV Planner saw happen (2.5.2b32): a car plugged in at home that no charger of
        EV Planner showed, and (with the new recognition) what it could not tell and how it did in the shadow."""
        out: list[dict[str, Any]] = []
        week = now - timedelta(days=7)
        for vehicle in self.vehicles.values():
            times = [at for item in vehicle.other_charger_log if (at := dt_util.parse_datetime(item)) and at >= week]
            charger = self.chargers.get(vehicle.charger_id or "")
            site = self.pairing.site_of(charger).site_id if charger is not None else SITE_HOME
            if times and not self.other_points(site):
                out.append(
                    {"key": "other_charge_point", "state": "warn", "name": vehicle.name, "vars": {"n": len(times)}}
                )
        out.extend(self.recognition.checks(now))
        return out

    def charger_open(self, charger: Charger) -> bool:
        site = self.pairing.site_of(charger)
        return self.open_place(site.site_id if site else SITE_HOME)

    @property
    def house_includes_cars(self) -> bool:
        """The house's meter counts the cars at home: as chosen, else as learned (yes until then)."""
        return includes(self.settings.get("house_includes_cars"), self.house_meter.learned)

    def _watch_house_meter(self, now: datetime) -> None:
        """Once a minute: the chargers' steps against the house's meter; a change of mind is written down."""
        try:
            changed = self.house_meter.add(now, self.home.house_raw_kw(), self.home.chargers_kw())
        except Exception as err:  # learning must never cost the tick
            _LOGGER.debug("The house's meter could not be watched: %s", err)
            return
        if changed:
            self.events.add(now, "house_includes", value=self.house_meter.learned)
            self.async_save()

    def _house_meter_findings(self, now: datetime) -> list[dict[str, Any]]:
        """For the household's information: on auto, the house's meter turned out not to count the cars."""
        if (
            self.settings.get("house_includes_cars", INCLUDES_AUTO) != INCLUDES_AUTO
            or self.house_meter.learned is not False
        ):
            return []
        return [finding("house_meter", None, {"includes": False})]

    def place_settings(self, site_id: str) -> dict[str, Any]:
        """A place's guard and sharing as set in the panel (none: as in its setup before 2.5)."""
        places = self.settings.get("places") or {}
        own = places.get(site_id) if isinstance(places, dict) else None
        return {key: own[key] for key in PLACE_SETTINGS if isinstance(own, dict) and key in own}

    @property
    def currency(self) -> str:
        return str(self.config.get(CONF_CURRENCY) or self.hass.config.currency or DEFAULT_CURRENCY)

    @property
    def motorapi_key(self) -> str:
        """The key for looking up guest cars; none outside Denmark, where MotorAPI has no cars."""
        if self.country != COUNTRY_DENMARK:
            return ""
        return str(self.config.get(CONF_MOTORAPI_KEY) or "").strip()

    @property
    def country(self) -> str:
        return str(self.config.get(CONF_COUNTRY) or DEFAULT_COUNTRY)

    @property
    def plate_provider(self) -> str:
        return str(self.config.get(CONF_PLATE_PROVIDER) or DEFAULT_PLATE_PROVIDER)

    @property
    def notify_services(self) -> list[str]:
        phones = self.settings.get("phones")
        value = phones if isinstance(phones, list) else self.config.get(CONF_NOTIFY) or []
        return [str(item) for item in value] if isinstance(value, list) else [str(value)]

    # ------------------------------------------------------------------
    # Lifecycle

    async def async_initialize(self) -> None:
        await self.events.async_load()
        await self._async_load()
        await self.insight.async_load()
        # "Sparet" for a month from before 2.5.2b41, from its charges (with Insight's day prices for the oldest).
        day_mean = self.insight.day_mean if self.settings.get(SET_INSIGHT) else None  # as the History has them
        seeded = [vehicle.seed_saved(day_mean) for vehicle in self.vehicles.values()]  # every car
        if any(seeded):
            self.async_save()
        await self.selftest.async_load()
        await self.checks.async_load()
        await self._async_load_status_texts()
        # The new car recognition first (2.5.2b32): it has read a change before the household acts on it.
        await self.recognition.async_start()
        hass = self.hass
        start = dt_util.now()
        await self.home.async_refresh(start, force=True)  # the Energy dashboard is the home's
        for vehicle in self.vehicles.values():
            self._read_vehicle(vehicle)
            vehicle.last_soc_seen = vehicle.soc if vehicle.soc is not None else vehicle.last_soc_seen
            if vehicle.connected is False:
                vehicle.unplugged_at = start
            if entities := vehicle.watched_entities():
                self._unsub.append(
                    async_track_state_change_event(
                        hass, entities, partial(self._handle_vehicle_state, vehicle.vehicle_id)
                    )
                )
            if climate := self._climate_entities(vehicle):
                # Warmth from the grid (rule 26): the charger on as the climate starts, not at the next minute.
                self._unsub.append(
                    async_track_state_change_event(hass, climate, partial(self._handle_climate, vehicle.vehicle_id))
                )
        for charger in self.chargers.values():
            if charger.connected_entity:
                charger.connected = self._read_plug(charger, charger.connected_entity)
            if charger.energy_entity:
                charger.meter_last = self.meter_kwh(charger.energy_entity)
            entities = [entity for entity in (charger.connected_entity, charger.energy_entity) if entity]
            if entities:
                self._unsub.append(
                    async_track_state_change_event(
                        hass, entities, partial(self._handle_charger_state, charger.charger_id)
                    )
                )
        for vehicle in self.vehicles.values():
            if vehicle.connected is None and vehicle.unplugged_at is None and self._charger_says_out(vehicle):
                # The car's plug sensor does not know, its charger says no car is in it: a charge left open ends.
                vehicle.unplugged_at = start
        self.pairing.restore()
        if switches := self._control_switches():
            # Something else turning a switch on again that EV Planner turned off (2.5.2b28).
            self._unsub.append(async_track_state_change_event(hass, switches, self._handle_switch_on))
        self._unsub.append(async_track_state_change_event(hass, [self.price_entity], self._handle_price_update))
        self._unsub.append(async_track_time_interval(hass, self._handle_tick, TICK))
        self._unsub.append(async_track_time_interval(hass, self._handle_calendar_tick, CALENDAR_REFRESH))
        self._unsub.append(hass.bus.async_listen(EVENT_NOTIFICATION_ACTION, self._handle_notification_action))
        self._unsub.append(hass.bus.async_listen(EVENT_NOTIFICATION_CLEARED, self._handle_notification_cleared))
        self._unsub.append(async_at_started(hass, self._async_started))
        self.guest.async_start()
        await self.async_recalculate(apply=False)

    @callback
    def _async_started(self, _hass: HomeAssistant | None = None) -> None:
        """Once Home Assistant runs: check the price sensor, read calendars, and start acting."""
        self._check_price_entity()
        self._check_chargers()
        for supply in self.supplies.values():
            supply.async_start()
        self.config_entry.async_create_task(self.hass, self._async_after_start(), f"{DOMAIN} start")

    async def _async_after_start(self) -> None:
        # Nothing is sent to a car or charger until the calendars and the week plan are read: a car
        # changing state meanwhile is planned, not started on its plain target for a moment.
        try:
            await self._async_refresh_calendars()
            if self.insight.enabled:
                await self.insight.async_start(dt_util.now())
        finally:
            self._started = True
        await self.async_recalculate()
        self.selftest.async_schedule_auto()

    async def async_shutdown(self) -> None:
        self.recognition.stop()
        while self._unsub:
            self._unsub.pop()()
        if self._recalc_timer is not None:
            self._recalc_timer()
            self._recalc_timer = None
        if self._widgets_timer is not None:
            self._widgets_timer()
            self._widgets_timer = None
        for supply in self.supplies.values():
            supply.async_stop()
        for cancel in self._away_timers.values():
            cancel()
        self._away_timers.clear()
        for cancel in self._unplug_timers.values():
            cancel()
        self._unplug_timers.clear()
        for charger_id in list(self._ask_timers):
            self._cancel_asks(charger_id)
        for cancel in self._verify_timers.values():
            cancel()
        self._verify_timers.clear()
        self.guest.async_stop()
        self.selftest.async_stop()
        await self._store.async_save(self._data_to_store())
        await self.events.async_save()
        await self.insight.async_save()
        await super().async_shutdown()

    async def _async_update_data(self) -> None:
        return None

    def state_of(self, entity_id: str | None) -> str | None:
        """An entity's state, or None."""
        return self._state(entity_id)

    def is_charging(self, vehicle: Vehicle) -> bool:
        return self._is_charging(vehicle)

    def power_reading(self, vehicle: Vehicle) -> float | None:
        """The car's charging power now (kW), when it reports one."""
        return power_value(self.hass.states.get(vehicle.power_entity)) if vehicle.power_entity else None

    def _read_plug(self, owner: Vehicle | Charger, entity_id: str | None) -> bool | None:
        """A car's or a charger's plug, as its lists and its integration say (2.5.2b30); the state is kept as seen, so
        the checks can tell a state EV Planner does not know."""
        state = self._state(entity_id)
        if entity_id and state is not None:
            word = word_of(state)
            if not is_fault(word) and state not in (STATE_UNKNOWN, STATE_UNAVAILABLE):
                seen = self.plug_seen.setdefault(entity_id, {})
                if word not in seen:
                    self.async_save(60)
                seen[word] = dt_util.now().isoformat()
        return owner.read_connected(state, plug_map(self.hass, entity_id))

    def _state(self, entity_id: str | None) -> str | None:
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        value = state.state if state is not None else None
        if value in (STATE_ON, STATE_OFF) and inverted_switch(self.hass, entity_id):
            # V2C's "Pause session" is on while paused: read as the charge switch it is used as (2.5.2b30).
            return STATE_OFF if value == STATE_ON else STATE_ON
        if value is not None and entity_id.split(".", 1)[0] in SELECT_DOMAINS:
            # A charger's dropdown is on or off as its options say; another option (go-e's Neutral) is neither.
            options = self.select_options(entity_id)
            if options is not None:
                return "on" if value == options[0] else "off" if value == options[1] else value
        return value

    def select_options(self, entity_id: str) -> tuple[str, str] | None:
        """A charger started and stopped with a dropdown: the option that charges and the one that does not.

        As set up with the charger, else found among the dropdown's options (GitHub #51). None when it is no
        charger's, or the two cannot be told.
        """
        chargers = getattr(self, "chargers", None) or {}
        charger = next((c for c in chargers.values() if c.switch_entity == entity_id), None)
        if charger is None:
            return None
        state = self.hass.states.get(entity_id)
        options = [str(option) for option in (state.attributes.get("options") or [])] if state is not None else []
        off = charger.config.get(CONF_SWITCH_OFF) or guess_option(options, OPTION_OFF)
        on = charger.config.get(CONF_SWITCH_ON) or guess_option(
            [option for option in options if option != off], OPTION_ON
        )
        return (str(on), str(off)) if on and off and on != off else None

    @callback
    def _check_chargers(self) -> None:
        """A car set up with a charger that is no longer there has nothing that starts and stops it."""
        for vehicle in self.vehicles.values():
            issue_id = f"{ISSUE_CHARGER_MISSING}_{vehicle.vehicle_id}"
            chosen = vehicle.config.get(CONF_CHARGER)
            if chosen and chosen not in (NO_CHARGER, CHARGER_AUTO) and chosen not in self.chargers:
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    issue_id,
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key=ISSUE_CHARGER_MISSING,
                    translation_placeholders={"name": vehicle.name},
                )
            else:
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        # Two cars on one battery sensor are planned as one car: said, not refused (it may be meant).
        by_sensor: dict[str, list[str]] = {}
        for vehicle in self.vehicles.values():
            if sensor := vehicle.config.get(CONF_SOC_ENTITY):
                by_sensor.setdefault(str(sensor), []).append(vehicle.name)
        shared = {sensor: names for sensor, names in by_sensor.items() if len(names) > 1}
        issue_id = f"{ISSUE_SOC_SHARED}_{self.config_entry.entry_id}"
        if shared:
            sensor, names = next(iter(shared.items()))
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_SOC_SHARED,
                translation_placeholders={"entity_id": sensor, "names": ", ".join(names)},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    @callback
    def _check_price_entity(self) -> None:
        issue_id = f"{ISSUE_PRICE_ENTITY_MISSING}_{self.config_entry.entry_id}"
        if self.hass.states.get(self.price_entity) is None:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key=ISSUE_PRICE_ENTITY_MISSING,
                translation_placeholders={"entity_id": self.price_entity, "title": self.config_entry.title},
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    # ------------------------------------------------------------------
    # Persistence

    async def _async_load(self) -> None:
        stored = await self._store.async_load()
        # Decided from the file as the earlier version left it, before anything of this version is added to it.
        self.mode_default = mode_default_of(stored)
        # A new household, or one from 2.3 (Insight did not exist), lands in Classic without Insight steering: the
        # week plan does not steer until the household switches it on, also if learning comes on (2.5.0b111). Only
        # decided the first time; a household with Insight's settings stored keeps them.
        plain = self.mode_default == PANEL_MODE_SIMPLE and (
            not isinstance(stored, dict) or stored.get("mode_default") not in PANEL_MODE_DEFAULTS
        )
        if not isinstance(stored, dict):
            if plain:
                self.settings[SET_INSIGHT_USE] = False
            # A new household (2.5.0b112, the owner's decision) learns from the start (the week plan does not steer)
            # and has the new message defaults: both steps below are done for it.
            self.settings[SET_INSIGHT] = True
            self.settings[SET_LEARNING_ON] = True
            self.settings[SET_MESSAGES_KEPT] = True
            # Its cars and chargers have the lists from their setup.
            self.settings[SET_PLUG_STATES_ADDED] = True
            self.settings[SET_PHASES_FORECAST_CLEARED] = True
            return
        if stored.get("mode_default") != self.mode_default:
            self._store.async_delay_save(self._data_to_store, 5)
        vehicles = stored.get("vehicles") or {}
        for vehicle_id, vehicle in self.vehicles.items():
            vehicle.load(vehicles.get(vehicle_id))
        chargers = stored.get("chargers") or {}
        for charger_id, charger in self.chargers.items():
            data = chargers.get(charger_id) or {}
            last = data.get("guest_last_sent")
            charger.guest_last_sent = last if last in (CONTROL_CHARGE, CONTROL_PAUSE) else None
            who = data.get("occupant")
            charger.occupant = who if isinstance(who, str) else None
            charger.found_by = data.get("found_by") if isinstance(data.get("found_by"), str) else None
            charger.held = data.get("held") is True
            charger.held_before = to_float(data.get("held_before"))
            charger.hold_sent = data.get("hold_sent") is True
            charger.allowed = data.get("allowed") is True
            charger.hand_back = data.get("hand_back") is True
        self.guest.load(stored.get("guest"))
        self.supply.load(stored.get("supply_forecast"))
        self.supply.load_actuators(stored.get("actuators"))
        places = stored.get("sites") or {}
        for site_id, supply in self.supplies.items():
            if site_id != SITE_HOME and isinstance(place := places.get(site_id), dict):
                supply.load(place.get("forecast"))
                supply.load_actuators(place.get("actuators"))
                self.solars[site_id].load(place.get("solar"))
        self.solar.load(stored.get("solar"))
        # The day the evening status went out: a restart soon after it does not send it again.
        self.house_meter.load(stored.get("house_meter"))
        self.curator.load(stored.get("curator"))
        sent = stored.get("evening_sent")
        self._evening_sent = sent if isinstance(sent, str) else None
        self.settings = {**SETTINGS_DEFAULTS, **(stored.get("settings") or {})}
        # How careful had six steps before 2.5.0b32 and has eleven: an old step n is 2n now (once).
        kept = stored.get("settings") or {}
        if kept and kept.get("insight_steps") != 11 and isinstance(kept.get("insight_style"), int):
            self.settings["insight_style"] = min(10, kept["insight_style"] * 2)
        # The afternoon departure (since 2.5.0b32) is added once to a household's own list.
        if kept and not kept.get("afternoon_added"):
            self.settings["departures"] = with_afternoon(self.settings.get("departures"))
        self.settings["afternoon_added"] = True
        if kept and not kept.get("weekplan_on") and not plain:
            self.settings["insight_use"] = True
        if plain and SET_INSIGHT_USE not in kept:
            self.settings[SET_INSIGHT_USE] = False
        self._keep_messages(vehicles)
        self._learning_once()
        await self._async_plug_states_once()
        self._phases_forecast_once()
        self.plug_seen = self._known_plug_seen(stored.get("plug_seen"))
        self.recognition.load(stored.get("recognition"))
        # How hard a day (80/90/95) gave way to the steps of how careful long ago, and is gone (2.5.0b35).
        self.settings.pop("insight_level", None)
        self.settings["weekplan_on"] = True
        self._adopt_car_calendars()
        self._adopt_25()
        self.notifier.set_services(self.notify_services)
        self.images = self._known_images(stored.get("images"))
        self.layout = clean_layouts(stored.get("layout"))
        self.originals = {
            key: value for key, value in self._known_images(stored.get("image_originals")).items() if key in self.images
        }

    def _keep_messages(self, stored_vehicles: Mapping[str, Any]) -> None:
        """A household from before 2.5.0b112 keeps the messages it had, once (the owner's decision).

        Most messages are off by default for a new household since 2.5.0b112. Here, at the first start of this
        version, each message setting whose default changed is written with the value it had: into each stored car's
        settings (where the car had none stored, the old default) and the evening status into the household's. A car
        added later has nothing stored, and gets the new defaults.
        """
        if self.settings.get(SET_MESSAGES_KEPT):
            return
        for vehicle_id, vehicle in self.vehicles.items():
            data = stored_vehicles.get(vehicle_id) if isinstance(stored_vehicles, Mapping) else None
            if not isinstance(data, Mapping):
                continue
            own = data.get("settings")
            own = own if isinstance(own, Mapping) else {}
            for key, before in OLD_CAR_MESSAGES.items():
                if key not in own:
                    vehicle.settings[key] = before
        messages = self.settings.get("messages")
        messages = dict(messages) if isinstance(messages, Mapping) else {}
        evening = messages.get("evening")
        evening = dict(evening) if isinstance(evening, Mapping) else {}
        if "on" not in evening:
            messages["evening"] = {**evening, "on": OLD_EVENING_ON}
            self.settings["messages"] = messages
        self.settings[SET_MESSAGES_KEPT] = True
        self._store.async_delay_save(self._data_to_store, 5)

    def _learning_once(self) -> None:
        """Insight's learning ("Log og lær") is switched on once for a household from before 2.5.0b112.

        The owner's decision: learning on for everyone. Only learning: a household where it was off gets nothing more
        than before from it. The week plan does not steer (PLANREGLER.md, rule 0), Insight's evening message stays
        off and the messages stay the household's own choice, as they worked while learning was off. A household
        that had learning on keeps everything. The marker keeps it from being switched on again once turned off.
        """
        if self.settings.get(SET_LEARNING_ON):
            return
        if not self.settings.get(SET_INSIGHT):
            self.settings[SET_INSIGHT] = True
            self.settings[SET_INSIGHT_USE] = False
            self.settings[SET_INSIGHT_NOTIFY] = False
            if self.settings.get("messages_by") == BY_INSIGHT:
                self.settings["messages_by"] = BY_SELF
        self.settings[SET_LEARNING_ON] = True
        self._store.async_delay_save(self._data_to_store, 5)

    async def _async_plug_states_once(self) -> None:
        """Each car's and charger's status sensor (not one of on and off) gets its "plugged in" list, once (2.5.2b30).

        From the states the sensor can have (its options) and has had the last 7 days, without those that are "not
        plugged in" (its own list), a fault, or what its integration says is no car or not known: the states that were
        read as a car before stay a car, and a state never seen is not known. Only added: nothing in the setup is
        changed or taken away. Without the recorder nothing is done, and it is tried again at the next start.
        """
        if self.settings.get(SET_PLUG_STATES_ADDED):
            return
        owners: list[tuple[Vehicle | Charger, str, str]] = [
            *((v, v.vehicle_id, v.connected_entity) for v in self.vehicles.values() if v.connected_entity),
            *((c, c.charger_id, c.connected_entity) for c in self.chargers.values() if c.connected_entity),
        ]
        todo = [
            (owner, subentry_id, entity)
            for owner, subentry_id, entity in owners
            if entity.split(".", 1)[0] not in ON_OFF_DOMAINS and CONF_PLUGGED_STATES not in owner.config
        ]
        if todo:
            now = dt_util.now()
            seen = await async_states_seen(
                self.hass, sorted({entity for _o, _s, entity in todo}), now - PLUG_SEEN_FOR, now
            )
            if seen is None:
                return
            registry = er.async_get(self.hass)
            entry = self.config_entry
            for owner, subentry_id, entity in todo:
                registered = registry.async_get(entity)
                options = [str(o) for o in ((registered.capabilities or {}).get("options") or [] if registered else [])]
                state = self.hass.states.get(entity)
                words = [*options, *sorted(seen.get(entity, ())), *([state.state] if state is not None else [])]
                plugged = plugged_from(words, owner.unplugged_states, plug_map(self.hass, entity))
                subentry = entry.subentries.get(subentry_id)
                if subentry is None:
                    continue
                self.hass.config_entries.async_update_subentry(
                    entry, subentry, data={**subentry.data, CONF_PLUGGED_STATES: plugged}
                )
                owner.config[CONF_PLUGGED_STATES] = plugged
                self.events.add(now, "plug_states", name=owner.name, entity=entity, states=", ".join(plugged))
        self.settings[SET_PLUG_STATES_ADDED] = True
        self._store.async_delay_save(self._data_to_store, 5)

    def _phases_forecast_once(self) -> None:
        """The house's forecast learned while a car was counted on one phase, from what was seen before 2.5.2b31, is
        cleared once (rule 32, GitHub #60).

        Before 2.5.2b31 one step on the meters while the car said it charged made it one phase: the car's current on
        the two other phases was then counted as the house's, and learned for those hours. Where a car with the phases
        on Auto had one phase so seen, the forecast of each place with a meter on each of three phases (the only
        places it was seen at) is learned anew. Nothing else is cleared: the cars' settings, plans and what was seen
        are kept (what was seen is not believed until the charger's own starts show it three times).
        """
        if self.settings.get(SET_PHASES_FORECAST_CLEARED):
            return
        wrong = [
            vehicle.name
            for vehicle in self.vehicles.values()
            if str(vehicle.settings.get(SET_PHASES) or "auto") not in ("1", "3")
            and (seen := vehicle.phases_seen)
            and seen.get("by") != PHASES_BY
            and seen.get("phases") == 1
            and int(seen.get("count") or 0) >= 1
        ]
        if wrong:
            for supply in self.supplies.values():
                if supply.phases == 3 and len(supply.meters) == 3 and supply.forecast.samples:
                    supply.forecast = HouseForecast()
                    _LOGGER.info("The house's forecast is learned anew: %s was counted on one phase", ", ".join(wrong))
        self.settings[SET_PHASES_FORECAST_CLEARED] = True
        self._store.async_delay_save(self._data_to_store, 5)

    @staticmethod
    def _known_plug_seen(stored: Any) -> dict[str, dict[str, str]]:
        """The plug states seen, as kept: only the last 7 days'."""
        if not isinstance(stored, Mapping):
            return {}
        since = dt_util.now() - PLUG_SEEN_FOR
        out: dict[str, dict[str, str]] = {}
        for entity_id, words in stored.items():
            if not isinstance(words, Mapping):
                continue
            kept = {
                str(word): str(at)
                for word, at in words.items()
                if isinstance(at, str) and (moment := dt_util.parse_datetime(at)) is not None and moment >= since
            }
            if kept:
                out[str(entity_id)] = kept
        return out

    def _adopt_car_calendars(self) -> None:
        """A calendar from a car's setup (before 2.4) becomes one of the household's, with the car's word.

        A car's own calendar without a word was all that car's trips: its word becomes "*", every event.
        """
        calendars = [str(entity) for entity in self.settings.get("calendars") or [] if entity]
        for vehicle in self.vehicles.values():
            entity = vehicle.calendar_entity
            if not entity:
                continue
            if entity not in calendars:
                calendars.append(entity)
            if not str(vehicle.settings.get(SET_CALENDAR_KEYWORD) or "").strip():
                legacy = str(vehicle.config.get(CONF_CALENDAR_KEYWORD) or "").strip()
                vehicle.settings[SET_CALENDAR_KEYWORD] = legacy or "*"
        if calendars != self.settings.get("calendars"):
            self.settings["calendars"] = calendars
            self._store.async_delay_save(self._data_to_store, 5)

    def _adopt_25(self) -> None:
        """What moved into the panel in 2.5 is taken from where it was, once.

        The departures from the cars' own morning, midday and evening times; each place's guard and
        sharing from its setup; a car's climate from its setup.
        """
        changed = False
        if not isinstance(self.settings.get("departures"), list):
            self.settings["departures"] = departures_from_cars([v.settings for v in self.vehicles.values()])
            changed = True
        places = dict(self.settings.get("places") or {})
        for site_id, site in self.sites.items():
            if site_id in places:
                continue
            own = {key: site.data[key] for key in PLACE_SETTINGS if key in site.data}
            if own:
                places[site_id] = own
                changed = True
        self.settings["places"] = places
        for vehicle in self.vehicles.values():
            if not vehicle.settings.get(SET_CLIMATE_ENTITY) and (entity := vehicle.config.get(CONF_CLIMATE_ENTITY)):
                vehicle.settings[SET_CLIMATE_ENTITY] = entity
                changed = True
        if changed:
            self._store.async_delay_save(self._data_to_store, 5)

    def _known_images(self, images: Any) -> dict[str, str]:
        if not isinstance(images, dict):
            return {}
        return {
            key: value
            for key, value in images.items()
            if isinstance(value, str) and (key in self.vehicles or key in self.chargers)
        }

    @callback
    def async_save(self, delay: float = 1.0) -> None:
        """Write to disk soon. A save that is due sooner already is not put off by a slower one."""
        due = self.hass.loop.time() + delay
        if self._save_due is not None and self._save_due <= due:
            return
        self._save_due = due
        self._store.async_delay_save(self._data_to_store, delay)

    @callback
    def _data_to_store(self) -> dict[str, Any]:
        self._save_due = None
        return self.stored_data()

    def stored_data(self) -> dict[str, Any]:
        """What is kept on disk: settings, plans, history and what was learned."""
        return {
            "actuators": self.supply.actuators_to_store(),
            "vehicles": {vehicle_id: vehicle.to_store() for vehicle_id, vehicle in self.vehicles.items()},
            "chargers": {
                cid: {
                    "guest_last_sent": charger.guest_last_sent,
                    "occupant": charger.occupant,
                    "found_by": charger.found_by,
                    "held": charger.held,
                    "held_before": charger.held_before,
                    "hold_sent": charger.hold_sent,
                    "allowed": charger.allowed,
                    "hand_back": charger.hand_back,
                }
                for cid, charger in self.chargers.items()
            },
            "sites": {
                site_id: {
                    "forecast": supply.to_store(),
                    "actuators": supply.actuators_to_store(),
                    "solar": self.solars[site_id].to_store(),
                }
                for site_id, supply in self.supplies.items()
                if site_id != SITE_HOME
            },
            "guest": self.guest.to_store(),
            "supply_forecast": self.supply.to_store(),
            "solar": self.solar.to_store(),
            "settings": self.settings,
            "images": self.images,
            "image_originals": self.originals,
            "layout": self.layout,
            "evening_sent": self._evening_sent,
            "house_meter": self.house_meter.to_store(),
            "curator": self.curator.to_store(),
            "mode_default": self.mode_default,
            "plug_seen": self._known_plug_seen(self.plug_seen),
            "recognition": self.recognition.to_store(),
        }

    # ------------------------------------------------------------------
    # Prices

    def price_slots(self, now: datetime | None = None, site: str | None = None, week: bool = False) -> list[PriceSlot]:
        """The prices at a place (the home's by default), read once for each time the sensor changes.

        ``week``: for Insight's week plan, also Strømligning's forecasts for the days after tomorrow (2.5.2b3). The
        car's own planner does not get them, so a household without Insight plans as before (rule 0).
        """
        entity = self.site_price_entity(site)
        state = self.hass.states.get(entity)
        sibling = forecast_sibling(self.hass, entity) if week else None
        forecast = self.hass.states.get(sibling) if sibling else None
        day = dt_util.as_local(now or dt_util.now()).date()
        add = self.price_add
        key = f"{entity} week" if week else entity
        cache = self._slots_cache.get(key)
        if cache is None or cache[0] is not state or cache[1] != day or cache[2] != add or cache[4] is not forecast:
            slots = extract_price_slots(state, now or dt_util.now(), forecast)
            if add:
                slots = [replace(slot, price=slot.price + add) for slot in slots]
            cache = self._slots_cache[key] = (state, day, add, slots, forecast)
        return list(cache[3])

    def vehicle_prices(self, vehicle: Vehicle, now: datetime | None = None) -> list[PriceSlot]:
        """The prices where the car is (or charges): the place's own sensor, or the household's."""
        return self.price_slots(now, self.site_id_of(vehicle))

    def day_mean(self, vehicle: Vehicle, now: datetime) -> float | None:
        """The mean price of the day where the car charges, for the receipt in History (2.5.2b13): what a charge
        had cost at it. None while fewer than 20 of the day's hours have a published price."""
        day = dt_util.as_local(now).date()
        prices = [price for price in hourly(self.vehicle_prices(vehicle, now), day) if price is not None]
        return round(sum(prices) / len(prices), 4) if len(prices) >= 20 else None

    def plan_on_forecast(self, vehicle: Vehicle, now: datetime) -> bool:
        """Whether a car's plan has hours whose price is a forecast, not a published price."""
        plan = vehicle.plan
        if plan is None or not plan.segments:
            return False
        forecasts = [slot for slot in self.price_slots(now) if slot.forecast]
        return any(
            slot.start < segment["end"] and segment["start"] < slot.end
            for segment in plan.segments
            for slot in forecasts
        )

    def export_price(self, site_id: str = SITE_HOME) -> float:
        """What a kWh sent to the grid pays now at a place: the sensor, else the fixed price, else nothing."""
        config = self.sites.get(site_id, self.sites[SITE_HOME]).data
        if (entity := config.get(CONF_EXPORT_PRICE_ENTITY)) and (
            value := to_float(self._state(str(entity)))
        ) is not None:
            return max(0.0, value)
        return max(0.0, to_float(config.get(CONF_EXPORT_PRICE)) or 0.0)

    def site_key(self, raw: Any) -> str:
        """The id a place has here, from what a charger or a part has stored for it (none: the home)."""
        key = self._site_keys.get(str(raw), str(raw)) if raw else SITE_HOME
        return key if key in self.sites else SITE_HOME

    def site_id_of(self, vehicle: Vehicle) -> str:
        """The place the car is at (the home when it is at none)."""
        site = self.pairing.vehicle_site(vehicle)
        return site.site_id if site else SITE_HOME

    def solar_of(self, vehicle: Vehicle) -> SolarControl:
        """The sun of the place the car is at."""
        return self.solars[self.site_id_of(vehicle)]

    def shown_slots(self, now: datetime) -> list[tuple[PriceSlot, float | None]]:
        """The graphs' prices: today's and tomorrow's, then the forecast up to two days from now (2.5.2b3).

        A forecast price is the one Insight plans with, corrected by what it has learned (PLANREGLER.md, rule 19);
        the second value is Energi Data Service's own where that is different.
        """
        every = self.price_slots(now)
        visible = self.visible_slots(every)
        after = visible[-1].end if visible else now
        end = now + SHOWN_FORECAST
        raw = [*visible, *(slot for slot in every if slot.forecast and after <= slot.start < end)]
        fixed = self.insight.corrected(raw, now)
        return [
            (new, old.price if abs(new.price - old.price) > 1e-9 else None) for new, old in zip(fixed, raw, strict=True)
        ]

    def visible_slots(self, slots: list[PriceSlot]) -> list[PriceSlot]:
        """Today's and tomorrow's prices, for graphs."""
        if not slots:
            return []
        first = dt_util.start_of_local_day(slots[0].start)
        end = first + PLANNING_HORIZON
        return [slot for slot in slots if slot.start < end]

    def image_url(self, target_id: str, size: int = 512) -> str | None:
        """Where the photo of a car or charger is served, if it has one."""
        image_id = self.images.get(target_id)
        return f"/api/image/serve/{image_id}/{size}x{size}" if image_id else None

    def original_image_url(self, target_id: str) -> str | None:
        """The photo before its background was cut away, if it was."""
        image_id = self.originals.get(target_id)
        return f"/api/image/serve/{image_id}/original" if image_id else None

    def set_image(self, target_id: str, image_id: str | None, cutout: bool = False) -> list[str]:
        """Give a car or charger a photo (None removes it).

        A cut-out keeps the photo it was made from, so it can be undone. Returns
        the photos nothing uses any more, so they can be deleted.
        """
        self._check_target(target_id)
        old = self.images.pop(target_id, None)
        original = self.originals.pop(target_id, None)
        if image_id:
            self.images[target_id] = image_id
            source = original or old
            if cutout and source and source != image_id:
                self.originals[target_id] = source
        return self._images_changed(old, original)

    def restore_image(self, target_id: str) -> list[str]:
        """Undo a cut-out: the car or charger gets the photo it was made from back."""
        self._check_target(target_id)
        original = self.originals.pop(target_id, None)
        if original is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_original_image")
        old = self.images.get(target_id)
        self.images[target_id] = original
        return self._images_changed(old)

    def _check_target(self, target_id: str) -> None:
        if target_id not in self.vehicles and target_id not in self.chargers:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="car_not_found")

    def _images_changed(self, *dropped: str | None) -> list[str]:
        self.async_save()
        self.async_update_listeners()
        in_use = {*self.images.values(), *self.originals.values()}
        return [image_id for image_id in dict.fromkeys(dropped) if image_id and image_id not in in_use]

    def meter_kwh(self, entity_id: str) -> float | None:
        return meter_value(self.hass.states.get(entity_id))

    # ------------------------------------------------------------------
    # Chargers and the guest

    def charger_for_guest(self, charger_id: Any) -> Charger | None:
        if charger_id and charger_id in self.chargers:
            return self.chargers[str(charger_id)]
        return next(iter(self.chargers.values()), None)

    def blocked_for_guest(self, charger_id: str | None) -> list[Segment]:
        """The guest has priority on its charger, so nothing is blocked for it."""
        return []

    def guest_holds(self, charger_id: str | None, now: datetime) -> bool:
        return (
            charger_id is not None
            and self.guest.charger_id == charger_id
            and self.guest.charger_control(now) != CONTROL_RELEASED
        )

    def now(self) -> datetime:
        return dt_util.now()

    def text(self, key: str, **values: Any) -> str:
        """A text for a notification, in the household's language."""
        return self._text(key, **values)

    def _draws(self, vehicle: Vehicle) -> bool:
        """The car's charger, or the car, measures that it draws power now (False without a reading)."""
        charger = self.chargers.get(vehicle.charger_id or "")
        readings = (self.charger_power(charger) if charger is not None else None, self.power_reading(vehicle))
        return any(reading is not None and reading >= DRAWS_KW for reading in readings)

    def _charger_stopped(self, vehicle: Vehicle) -> bool:
        """The car's charger has its switch off, a power reading of nothing and a meter that does not go up.

        False without such a power reading. A meter that went up a moment ago draws, whatever the power says.
        """
        charger = self.chargers.get(vehicle.charger_id or "")
        if charger is None or not charger.switch_entity or self._state(charger.switch_entity) != "off":
            return False
        moved = charger.meter_moved_at
        if moved is not None and elapsed(dt_util.now(), moved) <= 2 * TICK:
            return False
        power = self.charger_power(charger)
        return power is not None and power < DRAWS_KW

    def charger_power(self, charger: Charger) -> float | None:
        """What the charger gives now (kW), when it has a power sensor."""
        return power_value(self.hass.states.get(charger.power_entity)) if charger.power_entity else None

    def supply_of(self, vehicle: Vehicle) -> SupplyControl:
        """The supply of the place the car is at (the home's when it is at none)."""
        return self.supplies[self.site_id_of(vehicle)]

    def at_home_site(self, vehicle: Vehicle) -> bool:
        """The car is at the home, not at another of the household's places (or away)."""
        site = self.pairing.vehicle_site(vehicle)
        return site is not None and site.home

    # ------------------------------------------------------------------
    # Reading the cars

    def climate_temps(self, vehicle: Vehicle) -> dict[str, float | None]:
        """Inside the car (its climate's own reading, else its inside sensor) and outside it (its sensor, else the place's)."""
        inside = outside = None
        if vehicle.climate_entity and vehicle.climate_entity.startswith("climate."):
            state = self.hass.states.get(vehicle.climate_entity)
            inside = to_float(state.attributes.get("current_temperature")) if state is not None else None
        inside_entity, outside_entity = device_temperatures(self.hass, vehicle)
        if inside is None and inside_entity:
            inside = state_float(self.hass.states.get(inside_entity))
        if outside_entity:
            outside = state_float(self.hass.states.get(outside_entity))
        if outside is None:
            outside = self.supply_of(vehicle).temperature_now()
        return {
            "inside": None if inside is None else round(inside, 1),
            "outside": None if outside is None else round(outside, 1),
        }

    def _pause_floor(self, vehicle: Vehicle) -> float | None:
        """The level under which the car's own switch cannot pause it (see ``Vehicle.pause_floor``).

        A Mercedes (mbapi2020) pauses by lowering its charge limit, which goes no lower than the
        ``maxSocLowerLimit`` it reports. With the charger as a backup that can pause it, there is none.
        """
        if vehicle.control != CONTROL_CAR or not vehicle.soc_entity:
            return None
        if (
            vehicle.control_backup
            and (charger := self.chargers.get(vehicle.charger_id or ""))
            and charger.switch_entity
        ):
            return None
        state = self.hass.states.get(vehicle.soc_entity)
        floor = to_float(state.attributes.get("maxSocLowerLimit")) if state is not None else None
        return floor if floor is not None and 0 < floor < 100 else None

    def _read_vehicle(self, vehicle: Vehicle) -> None:
        if vehicle.soc_entity:
            vehicle.soc = state_float(self.hass.states.get(vehicle.soc_entity))
        if vehicle.target_entity:
            vehicle.target_from_car = state_float(self.hass.states.get(vehicle.target_entity))
        vehicle.pause_floor = self._pause_floor(vehicle)
        if vehicle.target_entity:
            self._follow_car_limit(vehicle)
        if vehicle.capacity_entity:
            vehicle.capacity_from_car = meter_value(self.hass.states.get(vehicle.capacity_entity))
        if vehicle.connected_entity:
            vehicle.connected = self._read_plug(vehicle, vehicle.connected_entity)
        vehicle.connected_car = vehicle.connected
        if self.recognition.steers:
            # "Ny bil-genkendelse" (2.5.2b32): the model says whether the car is plugged in, where, and at which
            # charger; no sticky "elsewhere", no charger that makes the car plugged in, no two-minute "away".
            if vehicle.home_entity:
                vehicle.place = self._state(vehicle.home_entity)
                if vehicle.home is None or self.recognition.car(vehicle.vehicle_id).get("place") is None:
                    vehicle.home = self.pairing.at_a_site(vehicle.place)
            self.recognition.write_vehicle(vehicle)
            self._read_charging(vehicle)
            return
        if vehicle.home_entity:
            # At home, or at another of the household's places (a summer house with a charger).
            place = self._state(vehicle.home_entity)
            home = self.pairing.at_a_site(place)
            if self._away_held(vehicle, home):
                # Plugged in at home, and "away" for a moment only: still at home (2.5.2b28).
                pass
            else:
                vehicle.place, vehicle.home = place, home
        # Many cars report late (the car's cloud asks the car every few minutes): when its charger
        # says a car is plugged in, and it can only be this one, the car is plugged in, and there.
        vehicle.plugged_by_charger = vehicle.connected is not True and self._charger_holds(vehicle)
        if vehicle.plugged_by_charger:
            vehicle.connected = True
            vehicle.home = True
        self._read_charging(vehicle)
        self._check_elsewhere(vehicle, dt_util.now())

    def _away_held(self, vehicle: Vehicle, home: bool | None) -> bool:
        """A car plugged in at its charger at one of the household's places, whose place says "away" (or nothing):
        held at home for ``AWAY_CONFIRM`` (2.5.2b28). A Tesla's "located at home" fell off for 7 seconds 5-7 times a day; the
        charge was let go of and taken again each time. The cable going out counts at once."""
        now = dt_util.now()
        hold = (
            vehicle.home is True
            and home is not True
            and vehicle.connected is True
            and vehicle.charger_id in self.chargers
        )
        if not hold:
            vehicle.away_since = None
            if (cancel := self._away_timers.pop(vehicle.vehicle_id, None)) is not None:
                cancel()
            return False
        if vehicle.away_since is None:
            vehicle.away_since = now
            self.events.add(now, "away_wait", vehicle=vehicle.name, place=self._state(vehicle.home_entity or ""))
            self._away_timers[vehicle.vehicle_id] = async_call_later(
                self.hass, AWAY_CONFIRM + timedelta(seconds=1), partial(self._away_check, vehicle.vehicle_id)
            )
        return elapsed(now, vehicle.away_since) < AWAY_CONFIRM

    @callback
    def _away_check(self, vehicle_id: str, _now: datetime) -> None:
        """Still "away" after ``AWAY_CONFIRM``: away now."""
        self._away_timers.pop(vehicle_id, None)
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None:
            return
        self._read_vehicle(vehicle)
        self.schedule_recalculate()

    def _read_charging(self, vehicle: Vehicle) -> None:
        if not vehicle.charging_entity:
            return
        entity = vehicle.charging_entity
        state = self.hass.states.get(entity)
        charging = read_charging(
            self._state(entity),
            state.attributes.get("unit_of_measurement") if state is not None else None,
            charging_map(self.hass, entity),
        )
        if charging and vehicle.paused_by == PAUSED_BY_CURRENT and not self._draws(vehicle):
            # Held at 0 A by its charger, a car may go on saying it charges (a Škoda does, and takes up the
            # charge when the current comes back): it draws nothing, and is paused (2.5.0b109).
            charging = False
        elif charging and vehicle.paused_by == CONTROL_CHARGER and self._charger_stopped(vehicle):
            # Paused by its charger's switch, which is off and measures nothing: a car whose cloud is read every
            # few minutes goes on saying it charges. It is paused now, not when the car is read again (a tester,
            # 1/12: paused 33 s after the cable, "Pause ved 33 %" 5 minutes later; 2.5.1b7).
            charging = False
        if charging is not None and vehicle.charging is not None and charging != vehicle.charging:
            vehicle.charging_changed_at = dt_util.now()
        vehicle.charging = charging

    def _follow_car_limit(self, vehicle: Vehicle) -> None:
        """The car's own limit differs from what EV Planner set: with EV Planner's own steps, the car is followed.

        Set in the car or its app (before EV Planner started, or while it ran): the car's limit is the new
        target. A value EV Planner sent a moment ago is on its way, and a Mercedes paused by its limit is
        paused, not set to a new target. Without own steps the car's limit is the target already.
        """
        limit = vehicle.target_from_car
        if limit is None:
            return
        previous = vehicle.limit_seen
        vehicle.limit_seen = limit
        held = vehicle.settings.get(SET_PREHEAT_LIMIT_FROM)
        if isinstance(held, Mapping) and (to := to_float(held.get("to"))) is not None and abs(limit - to) < 0.5:
            # EV Planner set it to the car's level for the warmth (rule 26), also across a restart: not a new target.
            return
        sent = vehicle.limit_sent
        if sent is not None and abs(limit - sent) < 0.5:
            # The car has what EV Planner set.
            vehicle.limit_sent_at = None
            return
        step = vehicle.own_step
        target = to_float(vehicle.settings.get(SET_TARGET_SOC))
        if step is None or target is None:
            return
        now = dt_util.now()
        if vehicle.limit_sent_at is not None and elapsed(now, vehicle.limit_sent_at) < LIMIT_REPORT_LAG:
            return
        if vehicle.paused_by == "car" and vehicle.pause_floor is not None and abs(limit - vehicle.pause_floor) < 0.5:
            return
        changed = previous is not None and abs(limit - previous) >= 0.5
        if changed and self._limit_for_departure(vehicle, limit, step, now):
            return
        if abs(self.car_target_value(vehicle, target) - limit) < 0.5:
            return
        value = float(max(10.0, min(100.0, round(limit / step) * step)))
        if abs(value - target) < 0.5:
            return
        vehicle.settings[SET_TARGET_SOC] = value
        self.events.add(now, "settings", vehicle=vehicle.name, changes={SET_TARGET_SOC: value}, by="car")
        self.async_save()
        self.schedule_recalculate()

    def _limit_for_departure(self, vehicle: Vehicle, limit: float, step: float, now: datetime) -> bool:
        """The car's limit changed in its app, and the next departure has a target of its own: that departure's.

        PLANREGLER.md, rule 22 (a tester, support #9; the owner 12/12): the change is that date's target in the week plan
        (a change for that date only), and once its departure has passed the car's limit is set back to what the plan
        says then. A departure without a target of its own keeps the car's limit as the target, as before. True when
        it was taken so.
        """
        deadline = vehicle.deadline
        if deadline is None or vehicle.own_target or vehicle.mode == MODE_CHARGE_NOW:
            return False
        if vehicle.day_target is None and vehicle.week_target is None:
            return False
        if abs(self.car_target_value(vehicle, vehicle.target) - limit) < 0.5:
            return True
        value = float(max(10.0, min(100.0, round(limit / step) * step)))
        local = dt_util.as_local(deadline)
        day = local.date().isoformat()
        once = dict(vehicle.settings.get(SET_DAY_ONCE) or {})
        found = once.get(day)
        entry: Mapping[str, Any] = found if isinstance(found, Mapping) else {}
        once[day] = {"time": entry.get("time") or local.strftime("%H:%M"), "target": value}
        vehicle.settings[SET_DAY_ONCE] = once
        vehicle.limit_back = {"after": deadline.isoformat(), "value": limit}
        self.events.add(now, "settings", vehicle=vehicle.name, changes={SET_DAY_ONCE: {day: once[day]}}, by="car")
        self.async_save()
        self.config_entry.async_create_task(self.hass, self._async_car_choice(vehicle))
        return True

    async def _async_car_choice(self, vehicle: Vehicle) -> None:
        """A choice made in the car: the week plan and the plan again, as for a choice made here."""
        if self.insight.enabled:
            await self.insight.async_week(dt_util.now(), vehicle.vehicle_id)
        await self.async_recalculate(force=True)

    async def _async_limit_back(self, vehicle: Vehicle, now: datetime) -> None:
        """The departure a limit set in the car was for has passed: the car's limit as the plan says now (rule 22).

        Only while the car still has the limit that was set in it; changed again since, the new one counts.
        """
        back = vehicle.limit_back
        if not back:
            return
        after = dt_util.parse_datetime(str(back.get("after") or ""))
        if after is not None and now < after + timedelta(minutes=1):
            return
        vehicle.limit_back = None
        self.async_save()
        seen = vehicle.target_from_car
        value = to_float(back.get("value"))
        if after is None or seen is None or value is None or abs(seen - value) >= 0.5:
            return
        try:
            await self._async_set_car_target(vehicle, vehicle.target)
        except HomeAssistantError as err:
            _LOGGER.warning("Could not set %s's limit back: %s", vehicle.name, err)
            return
        self.events.add(now, "command", entity=vehicle.target_entity, name=vehicle.name, limit=vehicle.target_from_car)

    def _check_elsewhere(self, vehicle: Vehicle, now: datetime) -> bool:
        """Whether the car is plugged in at a charger EV Planner does not know; True when that changed.

        The car says it is plugged in, and its own charger has said for a while that no car is. It
        stays there until its cable comes out: a car plugged in at its charger later is another car.
        """
        charger = self.chargers.get(vehicle.charger_id or "")
        if (
            charger is not None
            and charger.connected is False
            and vehicle.connected_car is True
            and vehicle.home is not False
            and self._is_charging(vehicle)
        ):
            vehicle.other_charger_at = now  # charging at home, its charger with no car: another charger there
            since = vehicle.connected_since
            last = dt_util.parse_datetime(vehicle.other_charger_log[-1]) if vehicle.other_charger_log else None
            if (
                last is None
                or (since is not None and last < since)
                or (since is None and elapsed(now, last) > timedelta(hours=6))
            ):
                vehicle.other_charger_log = [*vehicle.other_charger_log[-19:], now.isoformat()]
        known = (
            charger is not None
            and charger.connected_entity is not None
            and not vehicle.plugged_by_charger
            and not self.pairing.floats(vehicle)
        )
        if not known or vehicle.connected_car is False:
            vehicle.odd_since, elsewhere = None, False
        elif charger is not None and self.charger_silent(charger) and self.located_at_charger(vehicle):
            # Its charger does not answer (its integration is down; what it last said is stale), and the
            # car's own location says it is at the charger's place: it is there, not at another charger.
            vehicle.odd_since, elsewhere = None, False
        elif vehicle.connected_car is None or (charger is not None and charger.connected is None):
            elsewhere = vehicle.elsewhere  # not known now (an integration starts): as it was
        elif charger is not None and (charger.connected is False or vehicle.elsewhere):
            if vehicle.odd_since is None:
                vehicle.odd_since = now
            elsewhere = vehicle.elsewhere or elapsed(now, vehicle.odd_since) >= ELSEWHERE_AFTER
        else:
            vehicle.odd_since, elsewhere = None, False
        if elsewhere is vehicle.elsewhere:
            return False
        vehicle.elsewhere = elsewhere
        self.events.add(now, "elsewhere" if elsewhere else "elsewhere_ended", vehicle=vehicle.name)
        return True

    def _note_found(self) -> None:
        """Each car whose charger is found each time: the charger it was found at, once for each plug-in (stored)."""
        added = [vehicle.note_found() for vehicle in self.vehicles.values()]  # each car, not the first only
        if any(added):
            self.async_save()

    def week_charger(self, vehicle: Vehicle) -> str | None:
        """The charger the car is at, for what the week plan and its messages ask of it: the one it is at now. Steered
        by the week plan, a car whose charger is found each time is at the one it uses also while it is not plugged in
        (30/12, 2.5.2b44; rule 2): the charger at home it was found at the most in its last plug-ins. Without the week
        plan steering the car, as before (rule 0)."""
        if vehicle.charger_id or not vehicle.finds_charger:
            return vehicle.charger_id
        if not self.insight.steers(vehicle):
            return None
        return self.usual_charger(vehicle)

    def usual_charger(self, vehicle: Vehicle) -> str | None:
        """The charger at home a car whose charger is found each time uses (rule 2): a summer house's chargers do not
        count, so a week there does not move it away from the one it shares at home (the review of 2.5.2b44)."""
        home = self.sites.get(SITE_HOME)
        chargers = {cid: charger for cid, charger in self.chargers.items() if self.pairing.site_of(charger) is home}
        return vehicle.usual_charger(chargers)

    def _other_charger_free(self, vehicle: Vehicle, charger_id: str) -> bool:
        """A car whose charger is found each time: another charger at home that no car of the household is in, and no
        guest has tonight, so its reminder can send it there (the review of 2.5.2b44)."""
        home = self.sites.get(SITE_HOME)
        for cid, charger in self.chargers.items():
            if cid == charger_id or self.pairing.site_of(charger) is not home:
                continue
            if any(other.charger_id == cid and other.connected is True for other in self.vehicles.values()):
                continue
            if self.guest.charger_id == cid and self.guest.session_active(self.now()):
                continue
            if charger.connected is True:
                continue  # something is in it
            return True
        return False

    def charger_silent(self, charger: Charger) -> bool:
        """The charger does not answer: the entities EV Planner starts and stops it with are unavailable."""
        for entity in (charger.switch_entity, charger.config.get(CONF_CURRENT_ENTITY)):
            if entity and self._state(entity) == STATE_UNAVAILABLE:
                return True
        return False

    def located_at_charger(self, vehicle: Vehicle) -> bool:
        """The car's own location entity says it is at the place of its charger."""
        charger = self.chargers.get(vehicle.charger_id or "")
        if charger is None or vehicle.home_entity is None:
            return False
        return self.pairing.here(vehicle, self.pairing.site_of(charger)) is True

    def charger_down(self, vehicle: Vehicle) -> bool:
        """The car is plugged in at its charger's place, and the charger does not answer."""
        charger = self.chargers.get(vehicle.charger_id or "")
        return (
            charger is not None
            and vehicle.connected is True
            and not vehicle.elsewhere
            and vehicle.home is not False
            and self.charger_silent(charger)
        )

    def charges_elsewhere(self, vehicle: Vehicle) -> bool:
        """The car charges away from the household's chargers: out, or at a charger at home EV Planner does not
        have (a Clever box) while its own has no car or another. Its charging is kept apart from the home's."""
        if vehicle.elsewhere or vehicle.at_home is False or vehicle.home is False:
            return True
        charger = self.chargers.get(vehicle.charger_id or "")
        if charger is None:
            return False  # no charger of EV Planner's: the car's charging at home is the household's
        if charger.connected is False:
            # A charger that does not answer says what it said last: at its place by the car's own location, home's.
            return not (self.charger_silent(charger) and self.located_at_charger(vehicle))
        occupant = self.pairing.occupant(charger)
        return occupant is not None and occupant != vehicle.vehicle_id

    def _charger_holds(self, vehicle: Vehicle) -> bool:
        """The car's charger says a car is plugged in, and no other car or a guest can be it."""
        cid = vehicle.charger_id
        charger = self.chargers.get(cid or "")
        if charger is None or charger.connected is not True or charger.connected_entity is None:
            return False
        if self.guest.charger_id == cid and self.guest.session_active(dt_util.now()):
            return False
        if charger.occupant is not None:
            return charger.occupant == vehicle.vehicle_id
        others = [other for other in self.vehicles.values() if other is not vehicle and other.charger_id == cid]
        # A car that is plugged in at another charger is not the one here.
        if any(not other.elsewhere for other in others):
            return False
        if others and vehicle.home_entity is not None and self.pairing.at_a_site(vehicle.place) is False:
            return False
        site = self.pairing.site_of(charger)
        # A car that finds its charger, and could be at this place, could be the one plugged in.
        return not any(
            other is not vehicle and self.pairing.here(other, site) is not False for other in self.pairing._free()
        )

    def _connection_changed(self, vehicle: Vehicle, was: bool | None, now: datetime) -> None:
        """A car plugged in or unplugged: what follows from it."""
        if vehicle.connected is was:
            return
        # Whatever went before belongs to the last time it was plugged in.
        vehicle.plan_done = False
        vehicle.refrained = False
        vehicle.late_target = None
        if vehicle.connected is True and was is False:
            vehicle.connected_since = now
            # Many cars start charging as soon as they are plugged in: for a few
            # minutes, make sure the car does what the plan says.
            vehicle.enforce_until = now + ENFORCE_AFTER_PLUG_IN
            self.config_entry.async_create_task(
                self.hass, self._async_clear_reminder(vehicle), f"{DOMAIN} clear reminder"
            )
            self.events.add(
                now,
                "plugged_in",
                vehicle=vehicle.name,
                by="charger" if vehicle.plugged_by_charger else "car",
                soc=vehicle.current_soc,
            )
            vehicle.wrong_charger = None
            self._note_wrong_charger(now)
        elif vehicle.connected is False:
            vehicle.connected_since = None
            vehicle.wrong_charger = None
            # Unplugged: whatever paused it has let go of it, and a charger switched off for it is handed back.
            self._let_go(vehicle)
            if vehicle.paused_by == CONTROL_CAR and self._lever_keeps(vehicle):
                # A car paused by its own limit keeps it after the cable is out: it is given back (2.5.2b32, regel 33).
                self.config_entry.async_create_task(
                    self.hass, self._async_give_back_car(vehicle), f"{DOMAIN} give the car its limit back"
                )
            vehicle.paused_by = None
            if was is True:
                self.events.add(now, "unplugged", vehicle=vehicle.name, soc=vehicle.current_soc)

    def _lever_keeps(self, vehicle: Vehicle) -> bool:
        """The car's own switch pauses it by lowering its limit (a Mercedes): the limit stays after the cable is out."""
        return vehicle.pause_floor is not None or entity_platform(self.hass, vehicle.car_control_entity) == "mbapi2020"

    async def _async_give_back_car(self, vehicle: Vehicle) -> None:
        """The car left while EV Planner held it by its own switch: the switch on again, so its limit is its own."""
        entity = vehicle.car_control_entity
        if entity and self._state(entity) == STATE_OFF:
            self.events.add(dt_util.now(), "give_back", vehicle=vehicle.name, entity=entity)
            await self._async_switch(entity, True, name=vehicle.name, soc=vehicle.current_soc)

    @callback
    def _handle_vehicle_state(self, vehicle_id: str, event: Event[EventStateChangedData]) -> None:
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None:
            return
        was_connected = vehicle.connected
        old_soc = vehicle.soc
        self._read_vehicle(vehicle)
        now = dt_util.now()
        entity_id = event.data["entity_id"]
        charging = vehicle.charging is True or vehicle_id in self._unplug_timers
        if (
            vehicle.connected is False
            and was_connected is True
            and charging
            and not self._unplug_confirmed(vehicle, now)
        ):
            # A plug that reads unplugged for a moment while the car charges is not an
            # unplug: the car stays plugged in (and its plan stands) until the plug has
            # read unplugged for two minutes.
            vehicle.connected = True
            if vehicle.unplugged_at is None:
                vehicle.unplugged_at = now
                self._unplug_timers[vehicle_id] = async_call_later(
                    self.hass, UNPLUG_CONFIRM + timedelta(seconds=1), partial(self._unplug_check, vehicle_id)
                )
        elif vehicle.connected is True:
            vehicle.unplugged_at = None
            if (cancel := self._unplug_timers.pop(vehicle_id, None)) is not None:
                cancel()
        elif vehicle.connected is False and vehicle.unplugged_at is None:
            vehicle.unplugged_at = now
        if entity_id == vehicle.soc_entity and vehicle.soc is not None:
            self._count_soc(vehicle, old_soc, vehicle.soc, now)
            self._soc_came(vehicle, now)
        if vehicle.connected is False and was_connected is True:
            vehicle.soc_guess.unplugged()
        if vehicle.connected is False and was_connected is True and vehicle.finish_measurement(unplugged=True):
            self.async_save()
        if vehicle.connected_car is False and entity_id == vehicle.connected_entity:
            self.recognition.note_unplug("car", vehicle_id)
        self._connection_changed(vehicle, was_connected, now)
        self.schedule_recalculate()

    def _climate_entities(self, vehicle: Vehicle) -> list[str]:
        """The car's climate, and the status beside a start button (Mercedes), when there is one."""
        entity = vehicle.climate_entity
        if not entity:
            return []
        status = (
            climate_sibling(self.hass, entity, "status", domain="binary_sensor")
            if entity.split(".", 1)[0] in ("button", "input_button")
            else None
        )
        return [entity, status] if status else [entity]

    @callback
    def _handle_climate(self, vehicle_id: str, event: Event[EventStateChangedData]) -> None:
        """The climate went on or off: with warmth from the grid, decided now (rule 26). Not for a temperature."""
        vehicle = self.vehicles.get(vehicle_id)
        old, new = event.data.get("old_state"), event.data.get("new_state")
        if vehicle is None:
            return
        if old is not None and new is not None and old.state == new.state:
            return
        self.schedule_recalculate()

    def _control_switches(self) -> list[str]:
        """Every switch EV Planner starts and pauses a car with: the chargers' and the cars' own."""
        found = {charger.switch_entity for charger in self.chargers.values() if charger.switch_entity}
        found |= {vehicle.car_control_entity for vehicle in self.vehicles.values() if vehicle.car_control_entity}
        return sorted(entity for entity in found if entity.split(".", 1)[0] in TOGGLE_DOMAINS)

    def _held_off_by(self, entity_id: str) -> str | None:
        """Who EV Planner holds a switch off for now: a car it has paused by it, or a charger held for a car nobody
        knows (2.5.2b28). None: nobody, and the switch may be on."""
        for vehicle in self.vehicles.values():
            if vehicle.decision.control != CONTROL_PAUSE or vehicle.connected is False:
                continue
            sources = self.control_sources(vehicle)
            if any(entity == entity_id and kind == vehicle.paused_by for kind, entity in sources):
                return vehicle.name
        for charger in self.chargers.values():
            if charger.switch_entity == entity_id and charger.hold_sent:
                return charger.name
        return None

    @callback
    def _handle_switch_on(self, event: Event[EventStateChangedData]) -> None:
        """A switch EV Planner holds off went on, and EV Planner did not do it (2.5.2b28, GitHub #57).

        An automation that keeps a charger on ("Hold lader tændt") and EV Planner's pause fight: the charger goes on
        and off. Each time goes in the timeline; the second within an hour, the household is told once a day.
        """
        old, new = event.data.get("old_state"), event.data.get("new_state")
        entity_id = event.data["entity_id"]
        # An inverted switch (V2C's "Pause session") charges while it is off (2.5.2b30).
        was_off, now_on = (STATE_ON, STATE_OFF) if inverted_switch(self.hass, entity_id) else (STATE_OFF, STATE_ON)
        if old is None or new is None or old.state != was_off or new.state != now_on:
            return
        now = dt_util.now()
        sent = self._sent_on.get(entity_id)
        if sent is not None and elapsed(now, sent) <= OUTSIDE_ON_OWN:
            return
        who = self._held_off_by(entity_id)
        if who is None:
            return
        times = [at for at in self._outside_on.get(entity_id, []) if elapsed(now, at) <= OUTSIDE_ON_WITHIN]
        times.append(now)
        self._outside_on[entity_id] = times
        self.events.add(now, "outside_on", entity=entity_id, name=who)
        told = self._outside_told.get(entity_id)
        if len(times) < OUTSIDE_ON_TIMES or (told is not None and elapsed(now, told) < OUTSIDE_ON_TOLD):
            return
        self._outside_told[entity_id] = now
        name = self._entity_name(entity_id)
        self.config_entry.async_create_task(
            self.hass,
            self.notifier.send(
                title=who,
                message=self._text("outside_on", name=name),
                tag=tag_for("outside_on", entity_id),
                icon="mdi:ev-plug-type2",
                color=COLOR_WARN,
            ),
            f"{DOMAIN} outside on",
        )

    def _entity_name(self, entity_id: str) -> str:
        state = self.hass.states.get(entity_id)
        return str(state.attributes.get("friendly_name") or entity_id) if state is not None else entity_id

    @staticmethod
    def _unplug_confirmed(vehicle: Vehicle, now: datetime) -> bool:
        return vehicle.unplugged_at is not None and elapsed(now, vehicle.unplugged_at) >= UNPLUG_CONFIRM

    @callback
    def _unplug_check(self, vehicle_id: str, _now: datetime) -> None:
        """The plug still reads unplugged: now the car is unplugged."""
        self._unplug_timers.pop(vehicle_id, None)
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None or vehicle.connected is not True or vehicle.connected_entity is None:
            return
        if vehicle.unplugged_at is None:
            return
        if self._read_plug(vehicle, vehicle.connected_entity) is not False:
            return
        vehicle.connected = False
        if vehicle.finish_measurement(unplugged=True):
            self.async_save()
        self.schedule_recalculate()

    def _count_soc(self, vehicle: Vehicle, old: float | None, new: float, now: datetime) -> None:
        """A rising charge level while plugged in at home is charging; count its energy."""
        previous = vehicle.last_soc_seen if vehicle.last_soc_seen is not None else old
        vehicle.last_soc_seen = new
        if vehicle.connected is False or self.charges_elsewhere(vehicle):
            return
        vehicle.meter.reading(new)
        power = self.vehicle_power(vehicle)
        speed, _source = vehicle.charge_speed(power)
        kwh = vehicle.soc_energy(previous, new, speed, power)
        if kwh > 0:
            vehicle.last_rise = now
            session = vehicle.session
            if not (vehicle.charging is False and session is not None and not session.charging):
                # A rise the car reports after its own sensor said it stopped is the end of that
                # charge, reported late: counted, but the charge is not taken up again (and not
                # reported as done a second time).
                vehicle.start_session(now, vehicle.decision.reason)
            # A car that reports its power has its energy counted by that, every minute.
            if not self._power_counted(vehicle, now):
                vehicle.add_energy(
                    now,
                    kwh,
                    current_price(self.vehicle_prices(vehicle, now), now),
                    "soc",
                    mean=self.day_mean(vehicle, now),
                )
                if vehicle.meter_at is not None and vehicle.meter_kwh is not None:
                    vehicle.meter_covered += kwh
            self.async_save()

    @callback
    def _handle_charger_state(self, charger_id: str, event: Event[EventStateChangedData]) -> None:
        charger = self.chargers.get(charger_id)
        if charger is None:
            return
        entity_id = event.data["entity_id"]
        new = event.data["new_state"]
        if entity_id == charger.connected_entity:
            was = charger.connected
            charger.connected = self._read_plug(charger, entity_id)
            if charger.connected is True and was is False:
                charger.plugged_at = dt_util.now()
                self.events.add(charger.plugged_at, "charger_plugged_in", charger=charger.name)
                for vehicle in self.vehicles.values():
                    if vehicle.fixed_charger == charger_id:
                        vehicle.wrong_charger = None  # its own charger has a car after all
                self._note_wrong_charger(charger.plugged_at)
                # Many chargers start as soon as a car is plugged in: the car there gets what its plan
                # says, though that was sent before (a pause sent while no car was there is forgotten).
                for vehicle in self.vehicles.values():
                    if vehicle.charger_id == charger_id:
                        vehicle.enforce_until = charger.plugged_at + ENFORCE_AFTER_PLUG_IN
                if not self.recognition.steers:
                    self._schedule_asks(charger_id)
            if charger.connected is False and was is True:
                self.recognition.note_unplug("charger", charger_id)
                # The car that was at it is asked to report, or its cloud may say it is plugged in for long.
                at_it = [
                    v.vehicle_id
                    for v in self.vehicles.values()
                    if v.charger_id == charger_id or v.fixed_charger == charger_id
                ]
                if not self.recognition.steers:
                    self._schedule_unplug_asks(charger_id, at_it)
            if charger.connected is not was:
                now = dt_util.now()
                for vehicle in self.vehicles.values():
                    if vehicle.charger_id == charger_id or vehicle.plugged_by_charger:
                        before = vehicle.connected
                        self._read_vehicle(vehicle)
                        if vehicle.connected is True:
                            vehicle.unplugged_at = None
                        elif before is True and vehicle.unplugged_at is None:
                            # The charger says the car is out: from now. The car's own handler may have run first,
                            # while the charger still held it, or its plug sensor may not know (GitHub #54, support #8).
                            vehicle.unplugged_at = now
                        if vehicle.connected is False and before is True and vehicle.finish_measurement(unplugged=True):
                            self.async_save()
                        self._connection_changed(vehicle, before, now)
            if charger.connected is False:
                charger.plugged_at = None
                self._cancel_asks(charger_id)
            if self.guest.charger_id == charger_id:
                self.guest.handle_connected(charger.connected)
        if entity_id == charger.energy_entity:
            reading = meter_value(new)
            if self.guest.charger_id == charger_id:
                self.guest.meter_step(reading)
            if reading is not None and charger.meter_last is not None and reading > charger.meter_last:
                charger.meter_moved_at = dt_util.now()
            charger.meter_last = reading
            if self.guest.charger_id != charger_id:
                # A meter counts every few seconds: no plan depends on it, so nothing is planned again.
                return
        self.schedule_recalculate()

    def _schedule_asks(self, charger_id: str) -> None:
        """Ask the car to report at the set moments after the plug went in, not only on the minute."""
        self._cancel_asks(charger_id)

        @callback
        def ask(_now: datetime) -> None:
            self.config_entry.async_create_task(
                self.hass, self.pairing.async_follow_up(dt_util.now()), f"{DOMAIN} ask the car"
            )

        self._ask_timers[charger_id] = [
            async_call_later(self.hass, delay.total_seconds() + 1, ask) for delay in PAIR_ASK_CAR_AT
        ]

    def _cancel_asks(self, charger_id: str) -> None:
        for cancel in self._ask_timers.pop(charger_id, []):
            cancel()

    def _schedule_unplug_asks(self, charger_id: str, vehicle_ids: list[str]) -> None:
        """The charger's plug came out: ask the car that was at it to report, after 30 s and 2 min."""
        if not vehicle_ids:
            return
        self._cancel_asks(f"{charger_id}:out")

        @callback
        def ask(_now: datetime) -> None:
            self.config_entry.async_create_task(
                self.hass,
                self.pairing.async_ask_unplugged(charger_id, vehicle_ids, dt_util.now()),
                f"{DOMAIN} ask the unplugged car",
            )

        self._ask_timers[f"{charger_id}:out"] = [
            async_call_later(self.hass, delay.total_seconds() + 1, ask) for delay in PAIR_ASK_CAR_AT[:2]
        ]

    # ------------------------------------------------------------------
    # Recalculation

    @callback
    def _handle_price_update(self, event: Event[EventStateChangedData]) -> None:
        if event.data["new_state"] is not None:
            self._check_price_entity()
        self.guest.handle_prices()
        self.schedule_recalculate()

    @callback
    def schedule_recalculate(self, force: bool = False) -> None:
        """Recalculate shortly; many entity updates arrive together."""
        clock = self.hass.loop.time()
        if self._recalc_timer is not None:
            waited = self._recalc_since is not None and clock - self._recalc_since >= RECALCULATE_MAX_WAIT
            if waited and (self._recalc_force or not force):
                # Updates that keep coming do not postpone it for ever.
                return
            self._recalc_timer()
        else:
            self._recalc_since = clock
        self._recalc_force = self._recalc_force or force

        @callback
        def run(_now: datetime) -> None:
            forced, self._recalc_force = self._recalc_force, False
            self._recalc_timer = None
            self._recalc_since = None
            self.config_entry.async_create_task(
                self.hass, self.async_recalculate(force=forced), f"{DOMAIN} recalculate"
            )

        self._recalc_timer = async_call_later(self.hass, RECALCULATE_DELAY, run)

    def _vehicle_order(self, now: datetime) -> list[Vehicle]:
        """Cars with the earliest deadline first: they get the charger first."""
        far = now + timedelta(days=30)

        def key(vehicle: Vehicle) -> tuple[datetime, str]:
            return (vehicle.next_deadline(now) or far, vehicle.name)

        return sorted(self.vehicles.values(), key=key)

    def reserved_for(self, vehicle: Vehicle) -> list[Segment]:
        """What the other cars plugged in on the same charger have planned.

        Finishing in one go (``join_within``) never takes these. A car that is
        not plugged in reserves nothing: on a charger with one cable the car
        that is plugged in charges in its own plan.
        """
        if not vehicle.charger_id:
            return []
        return [
            segment
            for other in self.vehicles.values()
            if other.vehicle_id != vehicle.vehicle_id
            and other.charger_id == vehicle.charger_id
            and other.plan is not None
            and other.connected is True
            for segment in other.plan.segments
        ]

    @staticmethod
    def _read_deadline(vehicle: Vehicle, now: datetime) -> None:
        """The ready-by time read again; one that has passed is kept as the last departure (rule 30)."""
        if vehicle.deadline is not None and vehicle.deadline <= now:
            vehicle.last_deadline = vehicle.deadline
        vehicle.deadline = vehicle.next_deadline(now)

    @staticmethod
    def _note_reached(vehicle: Vehicle) -> None:
        """The stay the car is at its target for while plugged in at home, kept until it is unplugged (rule 30)."""
        if vehicle.connected is not True or vehicle.at_home is False:
            vehicle.reached_for = None
            return
        soc = vehicle.current_soc
        if soc is not None and vehicle.deadline is not None and soc + FULL_WITHIN >= vehicle.target:
            vehicle.reached_for = vehicle.deadline

    def plan_one(self, vehicle: Vehicle, now: datetime, blocked: list[Segment], *, stable: bool = False) -> None:
        """Make the car's plan. A plan that is charging now is kept until its period ends.

        With ``stable`` (a new price or reading, not a changed setting) the plan
        from before is kept when the new one would hardly be cheaper.
        """
        trip = vehicle.trip
        if vehicle.settings.get(SET_TRIP) is not None and (trip is None or trip["at"] <= now):
            # The one-off trip is over: the week plan again.
            vehicle.settings[SET_TRIP] = None
            self.events.add(now, "trip_over", vehicle=vehicle.name)
            trip = None
            self.async_save()
        self._read_deadline(vehicle, now)
        vehicle.plan_restored = False
        if vehicle.deadline is None and vehicle.night is not None:
            vehicle.night = None
        soc = vehicle.current_soc
        if soc is None:
            if self.insight.steers(vehicle) and vehicle.plan is not None and vehicle.has_soc_sensor:
                # The sensor is gone for a moment: the week plan's periods stand (2.5.0b104), not a stop and a start.
                return
            vehicle.plan, vehicle.plan_error = None, None
            return
        if vehicle.elsewhere:
            # At a charger EV Planner does not know: nothing to plan there.
            vehicle.plan, vehicle.plan_error, vehicle.planned_at = None, "elsewhere", now
            return
        aim = self._aim(vehicle, now)
        if self.solar_of(vehicle).only(vehicle):
            # Only the sun: no plan from the grid.
            vehicle.plan, vehicle.plan_error, vehicle.planned_at = None, "solar_only", now
            return
        # The week plan steers, and knows this stay's departure: a trip set a moment ago is planned by the car's own
        # planner until the week plan is made again with it (it is, within the minute; PLANREGLER.md, rule 6).
        steered = (
            vehicle.week_target is not None
            and self.insight.steers(vehicle)
            and (not vehicle.own_target or vehicle.deadline == vehicle.week_deadline)
        )
        # Steered, the week plan is the one plan, and it counts on no sun: the expected sun neither trims its target
        # nor holds its periods back (PLANREGLER.md, rule 1; 2.5.0b105).
        sun = 0.0 if steered else self.solar_of(vehicle).expected_soc(vehicle, now, aim)
        if sun > 0 and soc + sun >= vehicle.target:
            # The forecast promises enough sun before the ready-by time; the plan waits for it.
            vehicle.plan, vehicle.plan_error, vehicle.planned_at = None, "solar_expected", now
            return
        held_kw = self.supply_of(vehicle).held_kw(vehicle)
        car = Car(
            soc=soc + sun,
            target=vehicle.target,
            capacity=vehicle.capacity,
            power=(power := min(full_kw := self.vehicle_power(vehicle), held_kw or full_kw)),
            # Held below its full current for the house: done when it is done at that.
            speed=vehicle.charge_speed(full_kw)[0] * (power / full_kw if full_kw > 0 else 1.0),
            curve=vehicle.speeds(full_kw),
        )
        every = self.vehicle_prices(vehicle, now)
        known = [slot for slot in every if not slot.forecast]
        # With only the published prices, the car is ready by the ready-by time, or by the end of
        # the prices there are when that comes first. Nothing is bet on a forecast.
        short = bool(known) and len(known) < len(every) and (aim is None or known[-1].end < aim)
        known_aim = known[-1].end if short and aim is not None else aim
        use_known = bool(vehicle.settings.get(SET_KNOWN_PRICES)) and bool(known)
        prices, other = (known, every) if use_known else (every, known)
        aim, other_aim = (known_aim, aim) if use_known else (aim, known_aim)

        rules = vehicle.rules()
        vehicle.trip_cap = None
        if trip is not None and vehicle.deadline == trip["at"]:
            # The weekend and a holiday charge only at the cheapest prices.
            kind = str(trip.get("kind"))
            departure = find_departure(self.settings.get("departures"), kind)
            cap = (
                departure_ceiling(departure, every, trip["at"])
                if departure is not None
                else cheap_ceiling(kind, every, trip["at"])
            )
            if cap is not None:
                vehicle.trip_cap = cap
                rules = replace(
                    rules, ceiling=cap if rules.ceiling is None else min(rules.ceiling, cap), ceiling_above=None
                )

        if steered:
            # The week plan kept the price ceiling already, and goes over it for the minimum and a Fast day: its
            # hours are not cut again by the car's own planner (PLANREGLER.md, rule 1; 2.5.0b86).
            rules = replace(rules, ceiling=None, ceiling_above=None)
            if car.target - car.soc < STEER_CLOSE and not vehicle.charging:
                # Less than 1 % short of the week's target: there, not a start for a minute and a stop
                # (PLANREGLER.md, rule 1; 2.5.0b89: 19.9 % of 20 % started and stopped the car twice).
                car = replace(car, target=car.soc)
        if (
            vehicle.reached_for is not None
            and vehicle.reached_for == vehicle.deadline
            and vehicle.connected is True
            and car.target - car.soc <= vehicle.restart_margin
        ):
            # At its target for this stay, and dropped no more than the margin since: no new plan before the next
            # stay (PLANREGLER.md, rule 30; 2.5.2b29).
            car = replace(car, target=min(car.target, car.soc))

        # The week plan steers: it is the one plan (PLANREGLER.md, rules 1-3; 2.5.0b82). The car's own planner only
        # lays the week's hours for this stay out in quarters: never another car's hours (it charges, or has the
        # night the cable is not moved in), and, for the week's own target, only the hours the week gave this car.
        own = list(blocked) + self.insight.not_for(vehicle, now, aim)

        def make(slots: list[PriceSlot], deadline: datetime | None) -> VehiclePlan:
            return plan_vehicle(
                slots,
                car,
                rules,
                now,
                deadline=deadline,
                earliest=vehicle.earliest_start,
                continuous=vehicle.plan_continuous,
                blocked=own,
                reserved=self.reserved_for(vehicle),
            )

        # What the same charge costs on the other prices, for the button that changes between them.
        vehicle.other_cost = None
        if short and not steered:
            try:
                vehicle.other_cost = make(other, other_aim).cost
            except PlanError:
                vehicle.other_cost = None
        self._lower_night(vehicle)
        try:
            # Steered, the week plan is the one planner (PLANREGLER.md, rule 1; 2.5.0b92): its hours for this stay,
            # laid out in quarters. A trip and a calendar's are in it too. Nothing is chosen again.
            if steered and car.target <= car.soc + 1e-9:
                raise PlanError(ERROR_LIMIT_NOT_ABOVE_SOC)
            plan = (
                self.insight.lay_out(vehicle, now, power, every, want=(car.target - car.soc) / 100 * vehicle.capacity)
                if steered
                else make(prices, aim)
            )
            if stable and not steered:
                plan = keep_previous(vehicle.plan, plan, prices, now, power=power, deadline=aim, blocked=own)
            vehicle.plan = plan
            vehicle.plan_error = None
            vehicle.plan_done = False
            self._note_night(vehicle, now)
        except PlanError as err:
            old = vehicle.plan
            if old is not None and old.end is not None and old.end <= now:
                vehicle.plan_done = self._plugged_through(vehicle, old.end)
            vehicle.plan, vehicle.plan_error = None, err.key
            if err.key in ("no_price_data", "not_enough_prices"):
                # Waiting for prices: in case they never come, charge just in time anyway.
                vehicle.plan = keep_fallback(old, fallback_plan(car, now, aim), now)
        vehicle.planned_at = now
        self._note_plan(vehicle, now, aim)

    def _note_plan(self, vehicle: Vehicle, now: datetime, aim: datetime | None) -> None:
        """A new or changed plan goes in the event log, with what it was made from."""
        plan = vehicle.plan
        segments = [[seg["start"].isoformat(), seg["end"].isoformat()] for seg in plan.segments] if plan else []
        same = segments
        if plan and plan.segments and plan.segments[0]["start"] <= now + timedelta(minutes=1) and not vehicle.charging:
            # A plan to charge from now that the car does not take up (not at the charger, or the charger does
            # not answer) moves on with the clock: one line for it, not one a minute (2.5.0b91).
            first = plan.segments[0]
            same = [["now", str(round((first["end"] - first["start"]).total_seconds() / 900))], *segments[1:]]
        self.events.changed(
            now,
            "plan",
            vehicle.vehicle_id,
            (tuple(map(tuple, same)), vehicle.plan_error, vehicle.deadline),
            vehicle=vehicle.name,
            soc=vehicle.current_soc,
            target=vehicle.target,
            deadline=vehicle.deadline,
            aim=aim,
            segments=segments,
            cost=plan.cost if plan else None,
            energy=plan.energy if plan else None,
            other_cost=vehicle.other_cost,
            error=vehicle.plan_error,
            mode=vehicle.settings.get(SET_MODE),
        )

    @staticmethod
    def _aim(vehicle: Vehicle, now: datetime) -> datetime | None:
        """The time a plan aims to be done by: the ready-by time, less what the car has taught."""
        deadline = vehicle.deadline
        margin = timedelta(minutes=vehicle.learned.margin)
        if deadline is None or not margin or deadline - margin <= now:
            return deadline
        return deadline - margin

    @staticmethod
    def _lower_night(vehicle: Vehicle) -> None:
        """A target lowered after the promise for the ready-by time was made takes the promise down with it.

        Lowered to where the car already is, nothing is left to plan. Left standing, the promise made the
        morning say "not quite ready" of a car that was, and taught the car a margin it had not earned.
        """
        night, deadline = vehicle.night, vehicle.deadline
        if not night or deadline is None or night.get("deadline") != deadline.isoformat():
            return
        target = round(vehicle.target, 1)
        if target < (to_float(night.get("target")) or 0.0):
            vehicle.night = {
                **night,
                "target": target,
                "planned_soc": min(to_float(night.get("planned_soc")) or 0.0, target),
            }

    @staticmethod
    def _note_night(vehicle: Vehicle, now: datetime) -> None:
        """Remember what the plan for the ready-by time promises, for the morning receipt."""
        plan, deadline = vehicle.plan, vehicle.deadline
        if plan is None or deadline is None or not plan.segments:
            return
        earlier = dt_util.parse_datetime(str(vehicle.night.get("deadline"))) if vehicle.night else None
        if earlier is not None and earlier <= now and earlier != deadline:
            # The last ready-by time has passed and its receipt is still to go out.
            return
        vehicle.night = {
            "deadline": deadline.isoformat(),
            "planned_soc": round(plan.end_soc, 1),
            "target": round(vehicle.target, 1),
            "speed": plan.speed,
            # A plan that cannot reach the target is no lesson about the car.
            "short": plan.short or plan.limited or plan.min_only,
        }

    async def _async_receipts(self, now: datetime) -> None:
        """At the ready-by time: how it went."""
        for vehicle in self.vehicles.values():
            night = vehicle.night
            deadline = dt_util.parse_datetime(str(night.get("deadline"))) if night else None
            if night is not None and (deadline is None or now >= deadline):
                vehicle.night = None
                self.async_save()
                if deadline is not None:
                    await self._async_receipt(vehicle, night, deadline)

    async def _async_receipt(self, vehicle: Vehicle, night: Mapping[str, Any], deadline: datetime) -> None:
        soc = vehicle.current_soc
        if soc is None or vehicle.connected is False or vehicle.at_home is False:
            # Driven off before the ready-by time, or not known: nothing to tell or learn.
            return
        planned = to_float(night.get("planned_soc")) or 0.0
        if vehicle.target_entity and vehicle.target_from_car is not None:
            # A car stops at its own limit: a plan that promised more is not late there, and teaches no buffer
            # (2.5.0b92; a tester's car learned 60 minutes).
            planned = min(planned, vehicle.target_from_car)
        target = to_float(night.get("target")) or vehicle.target
        speed = to_float(night.get("speed")) or 0.0
        late = 0.0
        if not night.get("short") and speed > 0 and soc < planned - 2:
            late = (planned - soc) / speed * 60
        changed = False if night.get("short") else vehicle.learned.morning(late)
        session = vehicle.session
        energy = session.energy if session is not None else 0.0
        cost = session.cost if session is not None else 0.0
        vehicle.last_receipt = {
            "at": deadline.isoformat(),
            "soc": round(soc, 1),
            "planned_soc": planned,
            "target": target,
            "energy": round(energy, 2),
            "cost": round(cost, 2),
            "late": late > 1,
            "margin": vehicle.learned.margin,
        }
        self.async_save()
        self.async_update_listeners()
        if not vehicle.settings.get(SET_NOTIFY_RECEIPT) or not self.notifier.enabled:
            return
        key = "receipt" if soc >= min(planned, target) - 2 else "receipt_short"
        if key == "receipt" and energy < 0.05:
            # Nothing charged: it had enough, it was not made "klar" (2.5.0b115).
            key = "receipt_none"
        message = self._text(
            key,
            time=self._time(deadline),
            soc=self._num(soc, 0),
            target=self._num(target, 0),
            planned=self._num(planned, 0),
            energy=self._num(round(energy, 2), 1),
            cost=self._money(round(cost, 2)),
        )
        if changed and late > 1:
            message = f"{message} " + self._text("receipt_margin", minutes=vehicle.learned.margin)
        await self.notifier.send(
            title=vehicle.name,
            message=message,
            tag=tag_for("receipt", vehicle.vehicle_id),
            to=vehicle.notify_to,
            icon="mdi:receipt-text-outline",
            color=COLOR_CHARGE if key == "receipt" else COLOR_WARN,
        )

    @property
    def guests_on(self) -> bool:
        """Guests at the household's chargers: on unless the household turned them off (GitHub #46; 2.5.1b4)."""
        return self.settings.get("guests") is not False

    def _live_here(self, vehicle: Vehicle) -> bool:
        """The live message, where the car is: away from the household's places only if the Live card allows it.

        The message centre's Live card, "Også når bilen er ude" (on unless turned off; 12/12). The other messages
        away follow the car's own "Beskeder når bilen er ude".
        """
        rule = (self.settings.get("messages") or {}).get("live") or {}
        return rule.get("away") is not False or self.pairing.vehicle_site(vehicle) is not None

    def notify_muted(self, vehicle: Vehicle) -> bool:
        """The car is away from all the household's places, and its messages are turned off for that."""
        return vehicle.settings.get(SET_NOTIFY_AWAY) is False and self.pairing.vehicle_site(vehicle) is None

    async def _async_warn_short(self, vehicle: Vehicle) -> None:
        """Once per ready-by time: the plugged-in car cannot reach its target in time."""
        plan, deadline = vehicle.plan, vehicle.deadline
        if plan is None or deadline is None or not plan.short or vehicle.connected is not True:
            return
        if round(plan.end_soc) >= round(vehicle.target) or plan.end_soc >= vehicle.target - 2:
            # "cannot reach 80 %: about 80 %" says nothing, and nor does a point or two: a full car that
            # warms its cabin before it leaves drops to 99 %, and the morning's message counts that as reached too.
            return
        key = deadline.isoformat()
        if vehicle.warned_for == key:
            return
        now = self.now()
        if (
            self.insight.steers(vehicle)
            and deadline - now > SHORT_HOLD_BEFORE
            and self.supply_of(vehicle).meter_gone(now)
        ):
            # Steered, and the guard's meter is silent: the guard holds the charger at its least current, and the
            # plan counts the car at that until the meter is back (rule 41). A plan made so is no shortfall to tell at
            # 02.00: the warning waits for the meter, and it goes when the plan made with it is still short, or an
            # hour before the departure (30/12: a meter that reports every quarter gave five at night, two of them for
            # cars that left at their target). Without Insight as before (rule 0).
            return
        vehicle.warned_for = key
        self.async_save()
        # Its own card in the message centre since 2.5.0b31 (before, it came with the morning receipt).
        if not self.notifier.enabled or self.notify_muted(vehicle):
            return
        await self.notifier.send(
            title=vehicle.name,
            message=self._text(
                "short_warning",
                name=vehicle.name,
                target=self._num(vehicle.target, 0),
                time=self._time(deadline),
                soc=self._num(plan.end_soc, 0),
            ),
            tag=tag_for("short", vehicle.vehicle_id),
            to=vehicle.notify_to,
            icon="mdi:clock-alert-outline",
            color=COLOR_WARN,
            actions=[
                {"action": f"{ACTION_CHARGE_NOW}_{vehicle.vehicle_id}", "title": self._text("action_charge_now")},
            ],
        )

    def vehicle_power(self, vehicle: Vehicle) -> float:
        """The car's charging power: what it has shown, else its setting, at most what its charger can give."""
        return self.vehicle_power_source(vehicle)[0]

    def charging_figures(self, vehicle: Vehicle) -> dict[str, Any]:
        """The speed and power the car is planned with, and where they come from."""
        power, power_source = self.vehicle_power_source(vehicle)
        speed, speed_source = vehicle.charge_speed(power)
        return {
            "charge_speed": round(speed, 1),
            "charge_speed_source": speed_source,
            "charge_speed_learned_from": vehicle.learned.speed_count,
            "charge_power": round(power, 2),
            "charge_power_source": power_source,
            "measured_rise": round(vehicle.meter.rise, 1),
        }

    def vehicle_power_source(self, vehicle: Vehicle) -> tuple[float, str]:
        """The car's charging power (kW), and whether it was "learned" or "configured": at most what its charger and
        the car's own limit give (GitHub #59, 2.5.2b33: a learned power was not capped by the charger)."""
        if vehicle.learned.power is not None:
            power, source = vehicle.learned.power, "learned"
        else:
            power, source = vehicle.configured_power, "configured"
        cap = self.power_cap(vehicle)
        # The learned speed in proportion to what the car can be given now against what it could be given when the
        # speed was learned (GitHub #59, 2.5.2b33): 10 A instead of 16 is 10/16 of the speed.
        nominal = self.nominal_power(vehicle, cap)
        learned = vehicle.learned
        taught = learned.speed is not None or bool(learned.curve)
        if taught and learned.speed_at is None:
            # Learned before 2.5.2b33: at its own charger's power, as it was planned then (only added, kept).
            own = self.chargers.get(str(vehicle.config.get(CONF_CHARGER) or "")) or self.chargers.get(
                vehicle.charger_id or ""
            )
            learned.speed_at = min(vehicle.configured_power, own.power) if own is not None else vehicle.configured_power
        vehicle.speed_ratio = nominal / learned.speed_at if taught and learned.speed_at else 1.0
        return (power if cap is None else min(power, cap)), source

    def nominal_power(self, vehicle: Vehicle, cap: float | None = None) -> float:
        """What the car can be given where it is (kW) by its setup and its limits, not by what it has shown: the power a
        speed is learned at and planned in proportion to (GitHub #59, 2.5.2b33)."""
        cap = self.power_cap(vehicle) if cap is None else cap
        return vehicle.configured_power if cap is None else min(vehicle.configured_power, cap)

    def power_cap(self, vehicle: Vehicle) -> float | None:
        """The most the car can be given where it is (kW), or None: its charger's power, the most its charger's current
        can be set to on the phases it has, and the car's own current limit on the phases it charges on (GitHub #59,
        2.5.2b33: a dé charger whose current goes to 10 A gave a Micra 2.1 kW, planned at 3.7 kW; a Volvo set to 10 A
        in its app drew 6.9 kW, planned at the 9.35 kW it had learned)."""
        caps: list[float] = []
        supply = self.supply_of(vehicle)
        if (charger := self.chargers.get(vehicle.charger_id or "")) is not None:
            caps.append(charger.power)
            if (top := self._most_amps(charger.config.get(CONF_CURRENT_ENTITY))) is not None:
                caps.append(kw(top, supply.charger_phases(vehicle)))
        if (amps := self.car_current_limit(vehicle)) is not None:
            caps.append(kw(amps, supply.car_phases(vehicle)))
        return min(caps) if caps else None

    def _most_amps(self, entity_id: Any) -> float | None:
        """The most a current setting can be set to (A): its ``max``, when it has a sensible one."""
        state = self.hass.states.get(entity_id) if isinstance(entity_id, str) and entity_id else None
        top = to_float(state.attributes.get("max")) if state is not None else None
        return top if top is not None and MIN_CAP_AMPS <= top <= MAX_CAP_AMPS else None

    def car_current_limit(self, vehicle: Vehicle) -> float | None:
        """The car's own charging current limit (A), from its "max charging current" sensor (GitHub #59), or None."""
        entity = vehicle.config.get(CONF_CAR_CURRENT_LIMIT)
        if not entity:
            return None
        amps = to_float(self._state(str(entity)))
        return amps if amps is not None and MIN_CAP_AMPS <= amps <= MAX_CAP_AMPS else None

    def blocked_for(self, vehicle: Vehicle, now: datetime) -> list[Segment]:
        """Periods others have on the car's charger: the guest, and plugged-in cars planned before it."""
        charger_id = vehicle.charger_id
        if not charger_id:
            return []
        blocked: list[Segment] = []
        if self.guest.charger_id == charger_id and self.guest.session_active(now):
            blocked.extend(self.guest.segments)
        for other in self._vehicle_order(now):
            if other.vehicle_id == vehicle.vehicle_id:
                break
            if other.charger_id == charger_id and other.plan is not None and other.connected is True:
                blocked.extend(other.plan.segments)
        return blocked

    async def async_recalculate(self, *, force: bool = False, apply: bool = True) -> None:
        """Plan every car (earliest deadline first, sharing chargers) and act on it."""
        now = dt_util.now()
        if (
            self._started
            and not self._rehold
            and self.insight.enabled
            and (
                any(v.week_deadline is not None and v.week_deadline <= now for v in self.vehicles.values())
                # A car's periods are used and it has not reached its target: the plan is made again (2.5.0b104).
                or self.insight.ran_out(now)
            )
        ):
            # The week's part for a stay has run out: its next part first, so the car is not stopped at the hour
            # and started again a moment later (2.5.0b89).
            self._rehold = True
            try:
                await self.insight._async_hold(now)
            finally:
                self._rehold = False
        if self.recognition.steers:
            self._recognition_write()
        elif self.pairing.resolve(now):
            self.async_save()
        self._note_found()
        if (car := self.guest.yield_to_household(now, self.vehicles.values())) is not None:
            self.events.add(now, "guest_released", reason="household_car", vehicle=car)
        for vehicle in self.vehicles.values():
            await self._async_trip_limit(vehicle, now)
        taken: dict[str, list[Segment]] = {}
        for vehicle in self._vehicle_order(now):
            charger_id = vehicle.charger_id
            blocked = list(taken.get(charger_id, [])) if charger_id else []
            if charger_id and self.guest.charger_id == charger_id and self.guest.session_active(now):
                blocked.extend(self.guest.segments)
            # A plan made without prices gives way as soon as there are prices.
            active = vehicle.plan is not None and not vehicle.plan.fallback and in_segments(vehicle.plan.segments, now)
            # A plan charging now is kept; after a restart, the stored plan the car was charging in.
            charging_in_plan = vehicle.decision.control == CONTROL_CHARGE or (
                vehicle.plan_restored and vehicle.last_sent == CONTROL_CHARGE
            )
            # Steered, the week plan is the plan also while the car charges (2.5.0b94): a plan from before it steered
            # (or from before a restart) is not charged on beside it.
            # (One period is kept while it charges: it is laid where it is cheapest, and is not moved under the car.)
            steered = self.insight.steers(vehicle) and not vehicle.plan_continuous
            if force or not active or not charging_in_plan or steered:
                self.plan_one(vehicle, now, blocked, stable=not force)
            else:
                # The plan is kept, but the ready-by time is read again: after a restart it is not known
                # yet, and without it a trip's target gave way to the week plan's and stopped the charge.
                self._read_deadline(vehicle, now)
            if charger_id and vehicle.plan is not None and vehicle.connected is True:
                taken.setdefault(charger_id, []).extend(vehicle.plan.segments)
        # On a shared supply the plugged-in cars are planned together, under the limit: each place its own.
        for supply in self.supplies.values():
            supply.replan(now)
        # The guard: with the week plan steering, every car's plan agrees with it (PLANREGLER.md; 2.5.0b82).
        self.plan_guard.check(now)
        await self.async_evaluate(now, apply=apply)

    # ------------------------------------------------------------------
    # Deciding and acting

    @callback
    def _handle_tick(self, now: datetime) -> None:
        self.config_entry.async_create_task(self.hass, self._async_tick(now), f"{DOMAIN} tick")

    async def _async_tick(self, now: datetime) -> None:
        now = dt_util.now()
        self.recognition.tick(now)
        replan = False
        for vehicle in self.vehicles.values():
            # A plan that has just ended: plan again from the new charge level.
            if vehicle.plan is not None and vehicle.plan.end is not None and vehicle.plan.end <= now:
                vehicle.plan_done = self._plugged_through(vehicle, vehicle.plan.end)
                replan = True
            if vehicle.deadline is not None and vehicle.deadline <= now:
                replan = True
                self._check_late(vehicle, now)
            if vehicle.paused_by == CONTROL_CHARGER and vehicle.charging:
                # A car paused by its charger's switch may still say it charges: the charger is looked at each
                # minute, as its power is not followed (2.5.1b7).
                self._read_charging(vehicle)
            self._count_time(vehicle, now)
            if not self.recognition.steers and self._check_elsewhere(vehicle, now):
                replan = True
        for vehicle in self.vehicles.values():
            await self._async_auto_climate(vehicle, now)
        if self._started and any(charger.held for charger in self.chargers.values()):
            # A charger held at 0 A: renewed before Easee lets go of it, or given back (2.5.0b109).
            async with self._control_lock:
                await self._async_watch_held(now)
        if self.guest.finished_long_ago(now):
            # The guest has driven off and the charge is in the history: the guest page starts empty again.
            self.events.add(now, "guest_cleared")
            await self.guest.async_new_guest()
        for supply in self.supplies.values():
            if supply.sample(now):
                self.async_save()
            # The guard acts when the meter moves; a meter that stays too high is looked at again here.
            supply.async_check()
            await supply.async_release_heat_pump(now)
            if self._started:
                await supply.async_idle(now)
            if await supply.async_refresh_weather(now):
                replan = True
        await self.home.async_refresh(now)
        self._watch_house_meter(now)
        await self.insight.async_tick(now)
        # Cars and chargers found each other, or lost each other: the plans follow.
        if self.recognition.steers:
            # The new car recognition decides which car is where; nobody is asked (D12).
            self._recognition_write()
        elif self.pairing.resolve(now):
            self.async_save()
            replan = True
        self._note_found()
        if not self.recognition.steers:
            await self.pairing.async_follow_up(now)
        if await self.solar.async_refresh_forecast(now):  # the forecast is the home's
            replan = True
        # How the morning went, before the plan moves on to the next ready-by time.
        await self._async_receipts(now)
        if replan:
            # Planned again before acting, so a car that goes on charging (finishing in
            # one go) is not paused and started again in between.
            await self.async_recalculate(force=True)
        else:
            await self.async_evaluate(now)
        await self._async_reminders(now)
        await self._async_evening(now)
        await self.curator.async_tick(now)
        for vehicle in self.vehicles.values():
            await self._async_warn_short(vehicle)
        # The quiet hours are over: what was held back, as one message.
        await self.notifier.async_flush(self._text("digest_title"), self._text("digest_intro"))

    def _late(self, vehicle: Vehicle) -> bool:
        """Charging on past the ready-by time, until the target it had then is reached."""
        target = vehicle.late_target
        if target is None:
            return False
        soc = vehicle.current_soc
        if vehicle.mode != MODE_SMART or vehicle.connected is not True or (soc is not None and soc >= target - 0.5):
            vehicle.late_target = None
            return False
        return True

    @staticmethod
    def _plugged_through(vehicle: Vehicle, end: datetime) -> bool:
        """The car was plugged in when its plan ended, and still is: the plan was its own charge."""
        if vehicle.connected is not True:
            return False
        return vehicle.connected_since is None or vehicle.connected_since < end

    def _check_late(self, vehicle: Vehicle, now: datetime) -> None:
        """The ready-by time has come: a car still plugged in short of its target charges on to it."""
        soc = vehicle.current_soc
        if (
            vehicle.late_target is None
            and vehicle.settings.get(SET_CHARGE_ON_LATE, True)
            and vehicle.mode == MODE_SMART
            and vehicle.connected is True
            and vehicle.at_home is not False
            and soc is not None
            # Steered, a car full at 99 % of 100 has reached it: it is not started again and again (2.5.0b96).
            and soc < vehicle.target - (2 if vehicle.target >= 99.5 and self.insight.steers(vehicle) else 1)
            # A car left to the sun, that was waiting for it, waits for it still.
            and vehicle.plan_error not in ("solar_only", "solar_expected")
            # Only a car that was plugged in well before: one plugged in at the ready-by time had no plan to keep.
            and vehicle.deadline is not None
            and (vehicle.connected_since is None or vehicle.connected_since <= vehicle.deadline - LATE_PLUGGED_BEFORE)
            and not self.solar_of(vehicle).only(vehicle)
        ):
            vehicle.late_target = vehicle.target
            self.events.add(now, "late", vehicle=vehicle.name, soc=soc, target=vehicle.target)
            self.async_save()

    def _count_time(self, vehicle: Vehicle, now: datetime) -> None:
        """A minute of charging: for the measurement, and for the energy when nothing else counts it.

        A car that reports its charging power is counted by that. Without a
        power reading, the rising charge level counts the energy; without a
        charge level sensor, the charging time at the charging power does,
        and moves the manual charge level on at the charging speed.
        """
        # Away from the household's chargers the charge is kept as charged elsewhere, not counted here.
        charging = self._is_charging(vehicle) and not self.charges_elsewhere(vehicle)
        reading = power_value(self.hass.states.get(vehicle.power_entity)) if vehicle.power_entity else None
        vehicle.power_from_car = reading
        if not charging:
            vehicle.counted_at = None
            vehicle.meter_kwh = vehicle.meter_at = None
            vehicle.meter_covered = 0.0
            return
        since = self._counted_since(vehicle)
        vehicle.counted_at = now
        metered = self._metered_kwh(vehicle, now)
        if since is None:
            # The first sign of charging: counted from now on.
            return
        seconds = min(max(0.0, elapsed(now, since).total_seconds()), 2 * TICK.total_seconds())
        vehicle.meter.tick(seconds, True, reading)
        if self.supply_of(vehicle).throttled(vehicle):
            vehicle.meter.throttled = True
        # The power the plan has for it, and whether its charger or its own limit holds it below what it takes: its
        # speed is then learned at that power, and its power is not learned (GitHub #59, 2.5.2b33).
        cap = self.power_cap(vehicle)
        vehicle.meter.planned(seconds, self.nominal_power(vehicle, cap))
        if cap is not None and cap < vehicle.own_power * LIMITED_SHARE:
            vehicle.meter.limited = True
        if vehicle.session is not None and (charger := self.chargers.get(vehicle.charger_id or "")) is not None:
            vehicle.session.charger = charger.name
        self._count_energy(vehicle, now, seconds, reading, metered)
        self._guess_soc(vehicle, now, seconds, reading, metered)

    def _guess_soc(
        self, vehicle: Vehicle, now: datetime, seconds: float, reading: float | None, metered: float | None
    ) -> None:
        """What the charger gave this minute, for the level between late readings (rule 40, GitHub #52): its meter,
        else its power, else the car's power. The plan is made again when the estimate passes a whole per cent."""
        if not vehicle.has_soc_sensor or seconds <= 0:
            return
        if vehicle.preheat_climate or vehicle.decision.reason == REASON_PREHEAT:
            return  # the warmth takes it, not the battery (rules 26 and 30)
        charger = self.chargers.get(vehicle.charger_id or "")
        given: float | None = metered
        if given is None and charger is not None and self.pairing.occupant(charger) in (None, vehicle.vehicle_id):
            power = self.charger_power(charger)
            given = power * seconds / 3600 if power is not None and power >= MIN_POWER_KW else None
        if given is None and reading is not None and reading >= MIN_POWER_KW:
            given = reading * seconds / 3600
        if given is None:
            return
        guess = vehicle.soc_guess
        if guess.ref is None and vehicle.soc is not None and vehicle.soc_entity:
            # The level the charge rises from: the last reading, from when it came.
            state = self.hass.states.get(vehicle.soc_entity)
            came = state.last_updated if state is not None else now
            moment = soc_reading_time(state, came)
            guess.reading(
                vehicle.soc,
                came.timestamp(),
                moment.timestamp() if moment is not None else None,
                self._soc_lag(vehicle),
                vehicle.capacity,
                CHARGE_EFFICIENCY,
            )
        before = guess.value
        t = now.timestamp()
        guess.add(t, given, since=t - seconds)
        after = guess.estimate(
            t,
            vehicle.capacity,
            CHARGE_EFFICIENCY,
            self._soc_lag(vehicle),
            vehicle.target_from_car,
            late=self._soc_late(vehicle),
        )
        if (before is None) != (after is None) or (
            before is not None and after is not None and int(before) != int(after)
        ):
            self.schedule_recalculate()

    def _soc_lag(self, vehicle: Vehicle) -> float:
        """The car's level sensor's delay as its integration has it (s)."""
        return entity_lag(self.hass, vehicle.soc_entity)[0] if vehicle.soc_entity else 0.0

    def _soc_came(self, vehicle: Vehicle, now: datetime) -> None:
        """A new level from the car: the estimate starts from it (at the moment it refers to; rule 40)."""
        if vehicle.soc is None or not vehicle.soc_entity:
            return
        state = self.hass.states.get(vehicle.soc_entity)
        moment = soc_reading_time(state, now)
        guess = vehicle.soc_guess
        guess.reading(
            vehicle.soc,
            now.timestamp(),
            moment.timestamp() if moment is not None else None,
            self._soc_lag(vehicle),
            vehicle.capacity,
            CHARGE_EFFICIENCY,
        )
        guess.estimate(
            now.timestamp(),
            vehicle.capacity,
            CHARGE_EFFICIENCY,
            self._soc_lag(vehicle),
            vehicle.target_from_car,
            late=self._soc_late(vehicle),
        )

    def _soc_late(self, vehicle: Vehicle) -> bool:
        """The car's level comes late enough to be estimated (10 minutes or more, as learned or by its integration)."""
        return bool(vehicle.soc_entity) and vehicle.soc_guess.late(
            self._soc_lag(vehicle), entity_platform(self.hass, vehicle.soc_entity)
        )

    def _metered_kwh(self, vehicle: Vehicle, now: datetime) -> float | None:
        """The energy the car's charger's meter counted since the last minute (None without one).

        A meter in front of the charger counts what is paid for, the losses on the way included.
        Only the car at the charger is counted by it: not a guest's, and not when two cars could be there.
        A meter that reports every few minutes counts nothing in between and the lot when it reports.
        One that has stood still for longer (a cloud's meter that reports now and then) is not waited for: the power
        counts, and when the meter catches up, what it counted more than that is added (support #7, 2.5.1b7: such
        a meter counted 0.5 kWh of a 6 kWh night, as it stood still and its catch-up was thrown away as too big).
        """
        charger = self.chargers.get(vehicle.charger_id or "")
        usable = (
            charger is not None
            and bool(charger.energy_entity)
            and not self.guest_holds(charger.charger_id, now)
            and self.pairing.occupant(charger) in (None, vehicle.vehicle_id)
            and not any(
                other is not vehicle and other.charger_id == charger.charger_id and self._is_charging(other)
                for other in self.vehicles.values()
            )
        )
        energy = charger.energy_entity if usable and charger is not None else None
        value = self.meter_kwh(energy) if energy else None
        previous, since = vehicle.meter_kwh, vehicle.meter_at
        if value is None or previous is None or since is None or value < previous:
            # Without a meter, its first reading, or a meter that was reset: the power counts this minute.
            vehicle.meter_kwh, vehicle.meter_at = value, (now if value is not None else None)
            return None
        hours = max(0.0, elapsed(now, since).total_seconds()) / 3600
        if value == previous:
            if elapsed(now, since) <= METER_STILL:
                return 0.0
            if charger is not None and (charger.meter_still_at is None or charger.meter_still_at < since):
                # Once for each time it stands still.
                self.events.add(now, "meter_still", vehicle=vehicle.name, charger=charger.name)
                charger.meter_still_at = now
            return None
        covered = vehicle.meter_covered
        vehicle.meter_kwh, vehicle.meter_at, vehicle.meter_covered = value, now, 0.0
        most = charger.power * max(hours, TICK.total_seconds() / 3600) * 1.5 + 0.05 if charger else 0.0
        return max(0.0, value - previous - covered) if value - previous <= most else None

    @staticmethod
    def _counted_since(vehicle: Vehicle) -> datetime | None:
        """Since when the charging has not been counted: the last count, or the start of the period."""
        opened = vehicle.session.open_since if vehicle.session is not None else None
        moments = [moment for moment in (vehicle.counted_at, opened) if moment is not None]
        return max(moments, key=lambda moment: moment.astimezone(UTC)) if moments else None

    def _count_energy(
        self, vehicle: Vehicle, now: datetime, seconds: float, reading: float | None, metered: float | None = None
    ) -> None:
        """Energy for ``seconds`` of charging up to ``now``: the reported power, else the charging power.

        A car with a charge level sensor but no power reading is counted by
        its rising level instead (``_count_soc``).
        """
        if seconds <= 0:
            return
        hours = seconds / 3600
        if metered is not None:
            vehicle.power_counted_at = now
            kwh, source = metered, "meter"
        elif reading is not None and reading >= MIN_POWER_KW:
            vehicle.power_counted_at = now
            kwh, source = reading * hours, "power"
        elif vehicle.has_soc_sensor:
            self.async_save(SAVE_COUNTERS)
            return
        else:
            kwh, source = self.vehicle_power(vehicle) * hours, "time"
        if metered is None and vehicle.meter_at is not None and vehicle.meter_kwh is not None:
            # Counted while the meter stands still: taken off what it counts when it moves.
            vehicle.meter_covered += kwh
        vehicle.start_session(now, vehicle.decision.reason)
        vehicle.add_energy(
            now,
            kwh,
            current_price(self.vehicle_prices(vehicle, now), now),
            source,
            solar=kwh * self.solar_of(vehicle).share_now(vehicle),
            solar_price=self.export_price(self.site_id_of(vehicle)),
            mean=self.day_mean(vehicle, now),
        )
        if not vehicle.has_soc_sensor:
            speed, _source = vehicle.charge_speed(self.vehicle_power(vehicle))
            soc = to_float(vehicle.settings.get(SET_MANUAL_SOC)) or 0.0
            vehicle.settings[SET_MANUAL_SOC] = round(min(100.0, soc + speed * hours), 2)
        # A minute's energy: written with the next save, or after a while.
        self.async_save(SAVE_COUNTERS)

    def _count_tail(self, vehicle: Vehicle, now: datetime) -> None:
        """Charging stopped: count the part since the last minute, up to when it stopped."""
        since = self._counted_since(vehicle)
        vehicle.counted_at = None
        if since is None:
            return
        changed = vehicle.charging_changed_at
        stop = now
        if changed is not None and elapsed(changed, since) > timedelta(0) and elapsed(now, changed) >= timedelta(0):
            stop = changed
        seconds = min(max(0.0, elapsed(stop, since).total_seconds()), TICK.total_seconds())
        reading = vehicle.power_from_car
        if vehicle.power_entity:
            current = power_value(self.hass.states.get(vehicle.power_entity))
            if current is not None and current >= MIN_POWER_KW:
                reading = current
        vehicle.meter.tick(seconds, True, reading)
        self._count_energy(vehicle, stop, seconds, reading)

    @staticmethod
    def _power_counted(vehicle: Vehicle, now: datetime) -> bool:
        """Whether the car's power reading counts its energy right now."""
        return vehicle.power_counted_at is not None and elapsed(now, vehicle.power_counted_at) <= 2 * TICK

    def _is_charging(self, vehicle: Vehicle) -> bool:
        if vehicle.connected is False:
            return False
        if vehicle.charging is not None:
            return vehicle.charging
        return vehicle.control != CONTROL_NONE and vehicle.decision.control == CONTROL_CHARGE

    def _decision(self, vehicle: Vehicle, now: datetime, price_now: float | None) -> Decision:
        """What the car should do now, before it is carried out."""
        decision = decide(
            now,
            mode=vehicle.mode,
            connected=vehicle.connected,
            home=vehicle.at_home,
            soc=vehicle.current_soc,
            target=vehicle.target,
            segments=vehicle.plan.segments if vehicle.plan else [],
            rules=vehicle.rules(),
            price_now=price_now,
            plan_done=vehicle.plan_done,
            charger_free=not self.guest_holds(vehicle.charger_id, now),
            late=self._late(vehicle),
            preheat=self._preheat(vehicle, now),
            warming=vehicle.preheat_climate,
        )
        # Warmth from the grid, also while the supply holds it off a moment: the limit stays set (rule 26).
        vehicle.preheating = decision.reason == REASON_PREHEAT
        if (
            self.solar_of(vehicle).wants(vehicle)
            and decision.control == CONTROL_PAUSE
            and decision.reason == REASON_WAITING
        ):
            # The sun shines on it: charge on the surplus.
            decision = Decision(CONTROL_CHARGE, REASON_SOLAR)
        if decision.control == CONTROL_CHARGE and self.supply_of(vehicle).holds_off(vehicle, now):
            # No room on the supply now (or the guard stopped it): it starts when the meter shows the room.
            decision = Decision(CONTROL_PAUSE, REASON_NO_ROOM)
        return decision

    async def async_evaluate(self, now: datetime | None = None, *, apply: bool = True) -> None:
        """Decide what each charger should do now, and do it. One at a time."""
        async with self._control_lock:
            await self._async_evaluate(now, apply=apply)

    async def _async_evaluate(self, now: datetime | None = None, *, apply: bool = True) -> None:
        now = now or dt_util.now()
        prices = self.price_slots(now)
        # Only a published price counts for "Lad ved lav pris", never the forecast (rule 18; the owner, 28/11).
        price_now = current_price([slot for slot in prices if not slot.forecast], now)
        if apply and self._started:
            for solar in self.solars.values():
                solar.update(now)
        for vehicle in self.vehicles.values():
            if (mode := vehicle.mode_after_charge_now()) is not None:
                vehicle.settings[SET_MODE] = mode
                vehicle.settings[SET_NOW_TARGET] = None
                self.async_save()
        # Every car's decision first, then each is carried out: a car that starts knows which others start in the same
        # minute, and leaves them their share (2.5.2b39: the first was started at 16 A and turned down a moment later).
        # One at a time, so a car decided later sees the earlier ones start (with room for only one, the second waits:
        # the review of 2.5.2b40).
        self.told_before = {
            vid
            for vid, vehicle in self.vehicles.items()
            if vehicle.decision and vehicle.decision.control == CONTROL_CHARGE
        }
        self.coming = {}
        for vehicle in self.vehicles.values():
            self.coming[vehicle.vehicle_id] = self._decision(vehicle, now, price_now)
        for vehicle in self.vehicles.values():
            decision = self.coming[vehicle.vehicle_id]
            changed = decision != vehicle.decision
            vehicle.decision = decision
            # What the plan wants, for the new car recognition to act on (only while it steers).
            self.recognition.plan(vehicle.vehicle_id, decision.control)
            # After the decision: a car that reaches its target this minute was not at it before (rule 30).
            self._note_reached(vehicle)
            # The step it charges at, for the screens and the live message (rule 18; 2.5.0b110).
            step = vehicle.low_price_step(price_now) if decision.reason == REASON_LOW_PRICE else None
            vehicle.low_step = (step[0], step[1], price_now) if step is not None and price_now is not None else None
            self.events.changed(
                now,
                "decision",
                vehicle.vehicle_id,
                (decision.control, decision.reason),
                vehicle=vehicle.name,
                control=decision.control,
                reason=decision.reason,
                soc=vehicle.current_soc,
                target=vehicle.target,
                connected=vehicle.connected,
                home=vehicle.at_home,
                charging=vehicle.charging,
                charger=vehicle.charger_id,
                price=current_price(self.vehicle_prices(vehicle, now), now),
            )
            if apply and self._started:
                # A low-price step over the car's own limit raises the limit while it charges, and puts it back
                # afterwards, as for a trip (rules 11 and 18; 2.5.0b110). This minute's decision (2.5.2b39).
                await self._async_trip_limit(vehicle, now, fresh=True)
                # A limit set in the car for one departure goes back after it (rule 22; 12/12).
                await self._async_limit_back(vehicle, now)
                # The car's own limit at its level while it preconditions on the grid, and back after (rule 26).
                await self._async_preheat_limit(vehicle, now)
                await self._async_apply(vehicle, force=False)
                if changed:
                    self._watch_verify(vehicle)
                await self._async_session(vehicle, now)
                if not self._states_unknown(vehicle):
                    # Acted on with what the car says: from now on the plan is an ordinary one.
                    vehicle.plan_restored = False
        if apply and self._started:
            for vehicle in self.vehicles.values():
                await self._async_notify_plugged(vehicle, now)
            await self._async_watch_held(now)
            for supply in self.supplies.values():
                await supply.async_apply(now)
            for solar in self.solars.values():
                await solar.async_apply(now)
            await self._async_apply_guest(now)
            await self._async_apply_open(now)
            await self._async_apply_hold(now)
            self._maybe_refresh_widgets(now)
        self.async_update_listeners()

    async def async_pause_for_house(self, vehicle: Vehicle, why: Mapping[str, Any] | None = None) -> bool:
        """The guard: stop this car now, as the house needs the current. True when it was stopped.

        ``why`` has the numbers (GitHub #49): the phase over the limit, the house on it and the car's amps; they go in
        the timeline, and a message says it (at most once an hour for each car, the night's in the morning).
        """
        vehicle.decision = Decision(CONTROL_PAUSE, REASON_NO_ROOM)
        stopped = await self._async_apply(vehicle, force=True, urgent=True)
        now = dt_util.now()
        self.events.add(now, "guard_pause", vehicle=vehicle.name, stopped=stopped, **dict(why or {}))
        if stopped and why:
            told = self._guard_told.get(vehicle.vehicle_id)
            if told is None or now - told >= timedelta(hours=1):
                self._guard_told[vehicle.vehicle_id] = now
                await self._async_notify_guard(vehicle, why)
        self.async_update_listeners()
        return stopped

    async def _async_notify_guard(self, vehicle: Vehicle, why: Mapping[str, Any]) -> None:
        """The guard stopped the car: the phase was over the limit (the message centre's "guard" card)."""
        if not self.notifier.enabled:
            return
        reading, house, car = why.get("reading"), why.get("house"), why.get("car_amps")
        if reading is None:
            return
        await self.notifier.send(
            title=self._text("guard_title", name=vehicle.name),
            message=self._text(
                "guard_phase" if why.get("phase") else "guard_plain",
                phase=why.get("phase") or "",
                reading=self._num(reading, 1),
                limit=self._num(why.get("limit"), 0),
                house=self._num(house, 1) if house is not None else "?",
                car=self._num(car, 1) if car is not None else "?",
            ),
            tag=tag_for("guard", vehicle.vehicle_id),
            icon="mdi:fuse-alert",
            color=COLOR_WARN,
            to=vehicle.notify_to,
        )

    def control_sources(self, vehicle: Vehicle) -> list[tuple[str, str]]:
        """What can start and pause the car, the chosen one first: ("car" or "charger", its switch).

        With a backup, the other of the two comes second, when the car has it:
        its own switch, or a switch on the charger it is at.
        """
        if vehicle.control == CONTROL_NONE:
            return []
        charger = self.chargers.get(vehicle.charger_id or "")
        entities = {
            CONTROL_CAR: vehicle.car_control_entity,
            CONTROL_CHARGER: charger.switch_entity if charger else None,
        }
        other = CONTROL_CHARGER if vehicle.control == CONTROL_CAR else CONTROL_CAR
        order = [vehicle.control, other] if vehicle.control_backup else [vehicle.control]
        return [(kind, entity) for kind in order if (entity := entities[kind])]

    def control_entity(self, vehicle: Vehicle) -> str | None:
        """The switch EV Planner starts and pauses the car with first."""
        sources = self.control_sources(vehicle)
        return sources[0][1] if sources else None

    async def _async_send(self, vehicle: Vehicle, want_on: bool, *, force: bool) -> str | None:
        """Start or pause the car through what controls it; an error text, or None when it is done.

        A pause takes one of them: the first, and the backup when that does
        not answer (or first, when the car went on charging after the first
        said yes). A start takes all of them: the one that paused the car
        must let go of it, and the other must not hold it either.
        """
        sources = self.control_sources(vehicle)
        if (by_current := await self._async_send_by_current(vehicle, want_on, sources)) is not False:
            return by_current
        if not want_on:
            sources = self._pause_sources(vehicle, sources)
            if not sources:
                # Nothing can pause it and let it start again (PLANREGLER regel 33): it is not stopped at all.
                if not vehicle.refrained:
                    vehicle.refrained = True
                    self.events.add(dt_util.now(), "refrain", vehicle=vehicle.name, why="no_resumable_lever")
                return None
            if vehicle.verify_attempts >= 2 and len(sources) > 1:
                # Told twice, and still charging: the other one this time.
                sources = sources[::-1]
            error: str | None = "no_control_entity"
            for kind, entity in sources:
                error = await self._async_switch(entity, False, name=vehicle.name, soc=vehicle.current_soc)
                if error is None:
                    vehicle.paused_by = kind
                    if kind == CONTROL_CHARGER and (charger := self.chargers.get(vehicle.charger_id or "")):
                        charger.pause_log = [*charger.pause_log[-9:], dt_util.now()]
                    return None
            return error
        own = vehicle.car_control_entity
        if vehicle.paused_by == CONTROL_CAR and own and all(entity != own for _kind, entity in sources):
            # Paused by its own switch where the charger could not (2.5.2b32): that switch starts it again.
            sources = [*sources, (CONTROL_CAR, own)]
        errors: list[tuple[bool, str]] = []
        done = False
        ordered = sorted(sources, key=lambda source: source[0] != vehicle.paused_by)
        for kind, entity in ordered:
            holds = kind == vehicle.paused_by or self._state(entity) == "off"
            if not holds and done and not (force and vehicle.verify_attempts >= 2):
                # It does not hold the car back: left alone, so a car is not woken for nothing.
                continue
            error = await self._async_switch(entity, True, name=vehicle.name, soc=vehicle.current_soc)
            if error is None:
                done = True
            else:
                errors.append((holds, error))
        if held := [error for holds, error in errors if holds]:
            # The one that holds the car back did not let go: the car does not charge.
            return held[0]
        if not done:
            return errors[0][1] if errors else "no_control_entity"
        vehicle.paused_by = None
        return None

    # ------------------------------------------------------------------
    # Pausing by an Easee charger's current (2.5.0b109, GitHub #43; off by default)

    def pause_current_entity(self, charger: Charger) -> str | None:
        """What sets an Easee charger's current, when it can pause a car by it (None: not an Easee one, or none)."""
        raw = charger.config.get(CONF_CURRENT_ENTITY)
        if not raw:
            return None
        supply = self.supplies[self.pairing.site_of(charger).site_id]
        entity = supply.knob(str(raw))
        return entity if supply.easee(entity) else None

    def ends_current_entity(self, charger: Charger) -> str | None:
        """What pauses a charger at 0 A whose switch ends the session (OCPP, Monta, Zaptec; 2.5.2b32, PLANREGLER regel
        33): its current, when it has one (None: it has none, or its switch pauses)."""
        raw = charger.config.get(CONF_CURRENT_ENTITY)
        if not raw or stop_kind(self.hass, charger.switch_entity) != STOP_ENDS_KIND:
            return None
        return self.supplies[self.pairing.site_of(charger).site_id].knob(str(raw))

    def zero_amp_entity(self, charger: Charger) -> str | None:
        """What a pause sets to 0 A at this charger: an Easee's current with the option on, or the current of a charger
        whose switch ends the session (None: its switch pauses)."""
        if charger.charger_id in (self.settings.get(SET_PAUSE_BY_CURRENT) or []) and (
            entity := self.pause_current_entity(charger)
        ):
            return entity
        return self.ends_current_entity(charger)

    def pauses_by_current(self, vehicle: Vehicle) -> tuple[Charger, str] | None:
        """The charger that pauses this car by its current, and what sets it: the car's charger has the option on,
        and its switch is what pauses the car (Škoda cars on Easee did not start again after a switch pause), or its
        switch ends the session and it has a current (2.5.2b32)."""
        if vehicle.control != CONTROL_CHARGER:
            return None
        charger = self.chargers.get(vehicle.charger_id or "")
        if charger is None:
            return None
        entity = self.zero_amp_entity(charger)
        return (charger, entity) if entity else None

    def _over_budget(self, charger: Charger, entity: str | None) -> bool:
        """The charger's own lever has had as many pauses as it takes in its window (Zaptec: one in 15 minutes)."""
        budget = pause_budget(self.hass, entity) or pause_budget(self.hass, charger.switch_entity)
        if budget is None:
            return False
        now = dt_util.now()
        return sum(1 for at in charger.pause_log if elapsed(now, at).total_seconds() < budget[1]) >= budget[0]

    def _pause_sources(self, vehicle: Vehicle, sources: list[tuple[str, str]]) -> list[tuple[str, str]]:
        """What may pause the car (PLANREGLER regel 33, 2.5.2b32): never a charger's switch that ends the session; a
        charger over its pause budget after the car's own switch; the car's own switch where the charger cannot."""
        charger = self.chargers.get(vehicle.charger_id or "")
        own = vehicle.car_control_entity
        out: list[tuple[str, str]] = []
        later: list[tuple[str, str]] = []
        dropped = False
        for kind, entity in sources:
            if kind != CONTROL_CHARGER or charger is None:
                out.append((kind, entity))
                continue
            if stop_kind(self.hass, entity) == STOP_ENDS_KIND:
                dropped = True
                continue
            if self._over_budget(charger, entity):
                later.append((kind, entity))
                dropped = True
                continue
            out.append((kind, entity))
        if dropped and own and all(entity != own for _kind, entity in out):
            out.append((CONTROL_CAR, own))
        return out + later

    async def _async_send_by_current(
        self, vehicle: Vehicle, want_on: bool, sources: list[tuple[str, str]]
    ) -> str | Literal[False] | None:
        """A pause sets the charger to 0 A and leaves its switch; a start after it gives the current back (what the
        supply sets is kept), and turns on only a switch that is off. False: not paused this way, as before."""
        found = self.pauses_by_current(vehicle)
        now = dt_util.now()
        if not want_on:
            if found is None:
                return False
            charger, entity = found
            if not charger.held and vehicle.car_control_entity and self._over_budget(charger, entity):
                # Over the charger's pause budget: the car's own switch pauses it this time (2.5.2b32).
                return False
            supply = self.supply_of(vehicle)
            if not charger.held:
                before = supply.setting(entity, now)
                charger.held_before = before if before is not None and before >= 0.5 else None
            if not await supply.async_hold(entity, now, vehicle.name):
                return "current_failed"
            if not charger.held:
                charger.pause_log = [*charger.pause_log[-9:], now]
            charger.held = True
            vehicle.paused_by = PAUSED_BY_CURRENT
            # Its charging sensor may not change (it goes on saying it charges): read as paused now.
            self._read_charging(vehicle)
            return None
        if vehicle.paused_by != PAUSED_BY_CURRENT:
            return False
        at = self.chargers.get(vehicle.charger_id or "")
        knob = (self.pause_current_entity(at) or self.ends_current_entity(at)) if at is not None else None
        if at is not None and knob is not None:
            if not await self.supply_of(vehicle).async_resume(vehicle, knob, at.held_before, now):
                return "current_failed"
            at.held, at.held_before = False, None
        vehicle.paused_by = None
        self._read_charging(vehicle)
        for _kind, switch in sources:
            if self._state(switch) == "off" and (
                error := await self._async_switch(switch, True, name=vehicle.name, soc=vehicle.current_soc)
            ):
                return error
        return None

    async def _async_watch_held(self, now: datetime) -> None:
        """Chargers held at 0 A: renewed before Easee's time limit lets go while their car is paused by them, and
        given their current back when it is not any more (unplugged, let go of, another car, the option off)."""
        if self.recognition.steers:
            await self._async_recognition_renew(now)
            return
        for charger in self.chargers.values():
            if not charger.held:
                continue
            entity = self.pause_current_entity(charger) or self.ends_current_entity(charger)
            if entity is None:
                charger.held, charger.held_before = False, None
                continue
            supply = self.supplies[self.pairing.site_of(charger).site_id]
            paused = [
                vehicle
                for vehicle in self.vehicles.values()
                if vehicle.charger_id == charger.charger_id
                and vehicle.paused_by == PAUSED_BY_CURRENT
                and vehicle.connected is not False
                and vehicle.decision.control in (CONTROL_PAUSE, CONTROL_CHARGE)
                and self.pauses_by_current(vehicle) is not None
            ]
            if paused:
                await supply.async_hold(entity, now, paused[0].name)
                continue
            for vehicle in self.vehicles.values():
                if vehicle.charger_id != charger.charger_id or vehicle.paused_by != PAUSED_BY_CURRENT:
                    continue
                vehicle.paused_by = None
                self._read_charging(vehicle)
                if vehicle.connected is not False and vehicle.decision.control == CONTROL_PAUSE:
                    # The option turned off while the car is paused: paused by the switch now, before the current
                    # comes back, as without the option.
                    vehicle.last_sent = None
                    await self._async_apply(vehicle, force=True)
            if await supply.async_release(charger, entity, charger.held_before, now):
                charger.held, charger.held_before = False, None
            self.async_save()

    async def _async_switch(
        self, entity_id: str, on: bool, *, name: str | None = None, soc: float | None = None
    ) -> str | None:
        """Turn a switch on or off; returns an error text, or None. ``name`` is whose it is, for the timeline."""
        domain = entity_id.split(".", 1)[0]
        service_domain = domain if domain in TOGGLE_DOMAINS else "homeassistant"
        service, data = "turn_on" if on else "turn_off", {"entity_id": entity_id}
        if domain in SELECT_DOMAINS:
            # A charger's dropdown (go-e's "Force state"): the option that charges, or the one that does not.
            options = self.select_options(entity_id)
            if options is None:
                self.events.add(dt_util.now(), "command", entity=entity_id, on=on, name=name, soc=soc, error="options")
                return "options"
            service_domain, service, data = domain, "select_option", {**data, "option": options[0 if on else 1]}
        elif inverted_switch(self.hass, entity_id):
            # V2C's "Pause session": on pauses, off lets the car charge (2.5.2b30).
            service = "turn_off" if on else "turn_on"
        try:
            async with asyncio.timeout(COMMAND_TIMEOUT):
                await self.hass.services.async_call(service_domain, service, data, blocking=True)
        except TimeoutError:
            _LOGGER.warning("No answer when turning %s %s", "on" if on else "off", entity_id)
            self.events.add(dt_util.now(), "command", entity=entity_id, on=on, name=name, soc=soc, error="timeout")
            return "timeout"
        except Exception as err:  # whatever the car's or charger's integration raises
            _LOGGER.warning("Could not turn %s %s: %s", "on" if on else "off", entity_id, err)
            self.events.add(
                dt_util.now(),
                "command",
                entity=entity_id,
                on=on,
                name=name,
                soc=soc,
                error=str(err) or type(err).__name__,
            )
            return str(err) or type(err).__name__
        self.events.add(dt_util.now(), "command", entity=entity_id, on=on, name=name, soc=soc)
        if on:
            self._sent_on[entity_id] = dt_util.now()
        return None

    async def _async_apply(self, vehicle: Vehicle, *, force: bool, urgent: bool = False) -> bool:
        """Send the decision to the car or the charger, when it changed. True when it is as decided.

        ``force`` sends it though it was sent before (the check that it took); ``urgent`` (the guard)
        also does not wait after a command that failed.
        """
        desired = vehicle.decision.control
        if self.recognition.steers:
            # The new car recognition pauses by the lever it chooses (A1, a pause that can be taken up again, K4). A car
            # it may act for is started as today (a car that does not charge is started when its plan says charge);
            # one it cannot tell is left alone ("Styres ikke nu").
            route, _why = self.recognition.route(vehicle.vehicle_id)
            if route is None or desired != CONTROL_CHARGE:
                self._control_worked(vehicle)
                return route is not None
        if vehicle.control == CONTROL_NONE or desired == CONTROL_RELEASED:
            # Let go of: a command that failed before is no longer anything to report.
            self._control_worked(vehicle)
            if desired == CONTROL_RELEASED:
                self._let_go(vehicle)
            return False
        if vehicle.control == CONTROL_CHARGER and self.guest_holds(vehicle.charger_id, dt_util.now()):
            self._control_worked(vehicle)
            return False
        now = dt_util.now()
        enforcing = vehicle.enforce_until is not None and now < vehicle.enforce_until
        if not force and desired == vehicle.last_sent:
            recent = vehicle.last_sent_at is not None and elapsed(now, vehicle.last_sent_at) < COMMAND_REPEAT
            if not enforcing or recent:
                return True
        entity_id = self.control_entity(vehicle)
        if not entity_id:
            # A car whose charger is found each time, and has not been found yet, waits for it.
            waiting = vehicle.control == CONTROL_CHARGER and self.pairing.floats(vehicle)
            vehicle.control_error = "finding_charger" if waiting else "no_control_entity"
            return False
        want_on = desired == CONTROL_CHARGE
        current = self._state(entity_id)
        if want_on and vehicle.paused_by is not None and vehicle.paused_by != self.control_sources(vehicle)[0][0]:
            # The backup paused it: the first one's switch does not say whether it charges.
            current = None
        if not force and current in ("on", "off") and (current == "on") == want_on:
            # Already there; do not wake the car for nothing. A command that failed before no longer matters.
            vehicle.last_sent = desired
            self._control_worked(vehicle)
            return True
        if not urgent and vehicle.retry_after is not None and now < vehicle.retry_after:
            # The last command failed: wait a little longer each time before the next.
            return False
        if want_on and not force and vehicle.paused_at is not None and elapsed(now, vehicle.paused_at) < MIN_REST:
            # Just paused: a start right after it is what a flickering sensor asks for. Wait a moment.
            return False
        if not vehicle.count_command(now, stop=not want_on):
            # A car or charger that does not listen is not flooded; the check tries again later.
            # A stop always goes out: it is never the one too many.
            vehicle.control_error = "rate_limited"
            return False
        if want_on:
            # The current first, then the start: a car never starts at more than there is room for.
            await self.supply_of(vehicle).async_before_start(vehicle, now)
        error = await self._async_send(vehicle, want_on, force=force)
        vehicle.control_error = error
        if error is not None:
            self._control_failed(vehicle, entity_id, error, now)
            return False
        vehicle.last_sent = desired
        vehicle.last_sent_at = now
        vehicle.paused_at = None if want_on else now
        self._control_worked(vehicle)
        self.async_save()
        return True

    def _control_issue(self, vehicle: Vehicle) -> str:
        return f"{ISSUE_CONTROL_FAILED}_{vehicle.vehicle_id}"

    def _control_failed(self, vehicle: Vehicle, entity_id: str, error: str, now: datetime) -> None:
        """A command did not get through: the next waits longer, and after a few it is reported as a repair."""
        vehicle.fail_count += 1
        vehicle.retry_after = now + CONTROL_BACKOFF[min(vehicle.fail_count, len(CONTROL_BACKOFF)) - 1]
        if vehicle.fail_count == CONTROL_FAILS_ISSUE:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._control_issue(vehicle),
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_CONTROL_FAILED,
                translation_placeholders={"name": vehicle.name, "entity_id": entity_id, "error": error},
            )

    def _control_worked(self, vehicle: Vehicle) -> None:
        """The car or charger is as decided, or EV Planner lets go of it: what failed before is forgotten."""
        vehicle.control_error = None
        if vehicle.fail_count >= CONTROL_FAILS_ISSUE:
            ir.async_delete_issue(self.hass, DOMAIN, self._control_issue(vehicle))
        vehicle.fail_count = 0
        vehicle.retry_after = None

    async def _async_apply_guest(self, now: datetime) -> None:
        """Start, pause and hand back the guest's charger when it has a switch."""
        charger = self.guest.charger
        if charger is None or not charger.switch_entity:
            return
        desired = self.guest.charger_control(now)
        if desired == CONTROL_RELEASED:
            if charger.guest_last_sent is None:
                return
            if self.holds_unknown(charger, now):
                # Held for the next car nobody knows (2.5.2b28): not handed back on, only let go of.
                charger.guest_last_sent = None
                self.async_save()
                return
            # Hand the charger back: let it charge again, as before the guest.
            if await self._async_switch(charger.switch_entity, True, name=charger.name) is None:
                charger.guest_last_sent = None
                self.async_save()
            return
        supply = self.supplies[self.pairing.site_of(charger).site_id]
        if desired == CONTROL_CHARGE and charger.guest_last_sent != CONTROL_CHARGE and supply.guest_waits(charger, now):
            desired = CONTROL_PAUSE  # no room on the supply now: it starts when the meter shows it
        if desired == charger.guest_last_sent:
            return
        if desired == CONTROL_CHARGE:
            await supply.async_before_guest_start(charger, now)
        if await self._async_switch(charger.switch_entity, desired == CONTROL_CHARGE, name=charger.name) is None:
            charger.guest_last_sent = desired
            self.async_save()

    async def _async_apply_open(self, now: datetime) -> None:
        """At an open place, a charger no car of the household has is left on, so any car charges at once.

        A renter cannot use Home Assistant: their car charges when it is plugged in, and nobody is
        asked which car it is. A car of the household is still found and follows its own plan.
        """
        for charger in self.chargers.values():
            entity = charger.switch_entity
            if not entity or not self.charger_open(charger):
                continue
            control, _who = self.charger_control(charger.charger_id)
            if control != CONTROL_RELEASED or self.pairing.occupant(charger) not in (None, OCCUPANT_GUEST):
                continue  # a car of the household (or a guest's session) has it
            if self._state(entity) != STATE_OFF:
                continue
            if charger.opened_at is not None and elapsed(now, charger.opened_at) < OPEN_RETRY:
                continue
            charger.opened_at = now
            self.events.add(now, "open_charger", charger=charger.name, connected=charger.connected)
            await self._async_switch(entity, True)

    def _let_go(self, vehicle: Vehicle) -> None:
        """A car EV Planner paused by its charger's switch is let go of: the charger is handed back (2.5.2b28)."""
        if vehicle.paused_by != CONTROL_CHARGER:
            return
        charger = self.chargers.get(vehicle.charger_id or "")
        if charger is None or not charger.switch_entity or charger.hand_back:
            return
        # Only where another car of the household charges at it and is not started by that switch (by its own, or
        # not at all): with none, the charger stays as it was, as before.
        entity = charger.switch_entity
        others = [
            other
            for other in self.vehicles.values()
            if other is not vehicle
            and (other.fixed_charger == charger.charger_id or self.pairing.floats(other))
            and not any(source == entity for _kind, source in self.control_sources(other))
        ]
        if others:
            charger.hand_back = True
            self.async_save()

    async def _async_hand_back(self, charger: Charger, now: datetime) -> None:
        """Switch a charger on again that was off for a car that has let go of it, once nothing holds it off: a car
        paused by it, a charger held for a car nobody knows (2.5.2b28), or the guest (2.5.2b28, GitHub #43).

        A tester (14/12): one Easee for a BMW i3s (paused by the charger) and a Tesla (by its own switch). The BMW
        unplugged left the Easee off, and the Tesla could not charge at it, whatever its plan said.
        """
        entity = charger.switch_entity
        if not charger.hand_back or entity is None:
            return
        if (
            self.holds_unknown(charger, now)
            or self.guest_holds(charger.charger_id, now)
            or self._held_off_by(entity) is not None
        ):
            charger.hand_back = False
            self.async_save()
            return
        charger.hand_back = False
        self.async_save()
        if self._state(entity) == STATE_OFF:
            self.events.add(now, "hand_back", charger=charger.name)
            await self._async_switch(entity, True, name=charger.name)

    # ------------------------------------------------------------------
    # The new car recognition's levers (2.5.2b32, "Ny bil-genkendelse" on)

    def _recognition_write(self) -> None:
        """The model's conclusions into the cars and chargers (while it steers)."""
        for charger in self.chargers.values():
            self.recognition.write_charger(charger)
        for vehicle in self.vehicles.values():
            self._read_vehicle(vehicle)

    async def async_recognition_act(self, action: Mapping[str, Any]) -> None:
        """One command of the model: a charger's pause (by 0 A or its switch: a pause that can be taken up again,
        regel 33), a car's own lever, or a refresh. A re-send is the model's (K4): sent as it comes."""
        kind = action.get("kind")
        if kind == "refresh":
            vehicle = self.vehicles.get(str(action.get("car") or ""))
            if vehicle is not None and vehicle.refresh_entity:
                vehicle.refreshed_at = dt_util.now()
                self.events.add(dt_util.now(), "asked_car", vehicle=vehicle.name, entity=vehicle.refresh_entity)
                await self.pairing._async_refresh(vehicle)
            return
        if kind != "command":
            return
        target, lever, value = str(action.get("target") or ""), action.get("lever"), action.get("value")
        car = self.vehicles.get(str(action.get("car") or ""))
        now = dt_util.now()
        async with self._control_lock:
            if lever == "car" and (vehicle := self.vehicles.get(target)) is not None:
                entity = vehicle.car_control_entity
                if not entity:
                    return
                if self._state(entity) == value:
                    # Already there: the car is not woken for nothing (as today).
                    vehicle.paused_by = (
                        CONTROL_CAR if value == "off" and vehicle.paused_by is None else vehicle.paused_by
                    )
                    return
                error = await self._async_switch(entity, value == "on", name=vehicle.name, soc=vehicle.current_soc)
                if error is None:
                    vehicle.paused_by = CONTROL_CAR if value == "off" else None
                return
            charger = self.chargers.get(target)
            if lever != "pause" or charger is None:
                return
            off = value == "off"
            zero = self.zero_amp_entity(charger)
            supply = self.supplies[self.pairing.site_of(charger).site_id]
            if zero:
                if off:
                    if not charger.held:
                        before = supply.setting(zero, now)
                        charger.held_before = before if before is not None and before >= 0.5 else None
                    if await supply.async_hold(zero, now, car.name if car else charger.name, own=True):
                        charger.held = True
                        charger.pause_log = [*charger.pause_log[-9:], now]
                        if car is not None:
                            car.paused_by = PAUSED_BY_CURRENT
                elif charger.held and await supply.async_release(charger, zero, charger.held_before, now, own=True):
                    charger.held, charger.held_before = False, None
                    if car is not None and car.paused_by == PAUSED_BY_CURRENT:
                        car.paused_by = None
                self.async_save()
                return
            if charger.switch_entity and stop_kind(self.hass, charger.switch_entity) != STOP_ENDS_KIND:
                shown = self._state(charger.switch_entity)
                if inverted_switch(self.hass, charger.switch_entity) and shown in (STATE_ON, STATE_OFF):
                    shown = STATE_OFF if shown == STATE_ON else STATE_ON
                if shown == (STATE_OFF if off else STATE_ON) and action.get("reason") != "reissue":
                    return  # already there
                error = await self._async_switch(charger.switch_entity, not off, name=car.name if car else charger.name)
                if error is None:
                    if off:
                        charger.pause_log = [*charger.pause_log[-9:], now]
                    if car is not None:
                        car.paused_by = CONTROL_CHARGER if off else None

    async def _async_recognition_renew(self, now: datetime) -> None:
        """A charger the model holds at 0 A: renewed before Easee's time limit lets go of it. One held that the model
        no longer pauses (its pause was not kept over a restart, or giving the current back failed) gets it back,
        tried again each round (2.5.2b35: the supply's rest no longer does it for a held charger)."""
        model = self.recognition.model
        for charger in self.chargers.values():
            zero = (
                self.zero_amp_entity(charger) or self.pause_current_entity(charger) or self.ends_current_entity(charger)
            )
            if not charger.held or zero is None or model is None:
                continue
            supply = self.supplies[self.pairing.site_of(charger).site_id]
            if model.sent.get((charger.charger_id, "pause")) == "off":
                await supply.async_hold(zero, now, charger.name, own=True)
            elif self._hold_orphaned(charger) and await supply.async_release(
                charger, zero, charger.held_before, now, own=True
            ):
                charger.held, charger.held_before = False, None
                self.async_save()

    def _hold_orphaned(self, charger: Charger) -> bool:
        """A held charger the model does not pause, with no car of the household that may be in it: given back. With
        a car that may be there the model decides (after a restart it pauses again by itself)."""
        if charger.connected is False:
            return True
        if self.guest.charger_id == charger.charger_id:
            return False  # a guest may be there: its own session decides
        site = self.pairing.site_of(charger)
        for vehicle in self.vehicles.values():
            if vehicle.connected is not True:
                continue
            fixed = vehicle.fixed_charger
            if fixed is not None and fixed != charger.charger_id:
                continue  # set to another charger
            place = self.pairing.place_site(vehicle)
            if fixed is None and vehicle.charger_id not in (None, charger.charger_id):
                continue  # found at another charger
            if fixed is None and place is not None and place is not site:
                continue  # at another place
            return False
        return True

    def hold_live(self, charger: Charger) -> bool:
        """The charger is held at 0 A for a pause that still stands (2.5.2b35): the model's own pause when the new
        recognition steers; else a car of the household at it, paused by its current, plugged in and not let go."""
        if not charger.held:
            return False
        if self.recognition.steers:
            model = self.recognition.model
            return model is not None and model.sent.get((charger.charger_id, "pause")) == "off"
        return any(
            vehicle.charger_id == charger.charger_id
            and vehicle.paused_by == PAUSED_BY_CURRENT
            and vehicle.connected is not False
            and vehicle.decision.control in (CONTROL_PAUSE, CONTROL_CHARGE)
            and self.pauses_by_current(vehicle) is not None
            for vehicle in self.vehicles.values()
        )

    def hold_on(self, charger: Charger) -> bool:
        """The charger holds a car EV Planner does not know: the option is on, and it can (a switch, a plug sensor)."""
        return (
            charger.charger_id in (self.settings.get(SET_HOLD_UNKNOWN) or [])
            and charger.switch_entity is not None
            and charger.connected_entity is not None
        )

    def holds_unknown(self, charger: Charger, now: datetime) -> bool:
        """Whether the charger is to be off now for a car nobody knows, or for no car (2.5.2b28, GitHub #45, #57).

        With the option on, a charger nobody holds is switched off: when the car is unplugged (no automation is
        needed to switch it off), and when a car EV Planner cannot tell is plugged in, after ``HOLD_UNKNOWN_AFTER``.
        Never at an open place, for a car of the household (also one EV Planner lets go of, set to Fra), the guest,
        or a car allowed this time. While the charger's plug sensor cannot be read, it stays as it is.
        """
        if not self.hold_on(charger) or self.charger_open(charger) or charger.allowed:
            return False
        if self.charger_control(charger.charger_id)[0] != CONTROL_RELEASED:
            return False
        if self.pairing.occupant(charger) is not None:
            return False
        if charger.connected is None:
            return charger.hold_sent
        if charger.connected is False:
            return True
        return charger.hold_sent or (
            charger.unknown_since is not None and elapsed(now, charger.unknown_since) >= HOLD_UNKNOWN_AFTER
        )

    async def _async_apply_hold(self, now: datetime) -> None:
        """Switch a charger off for a car nobody knows, and back for the car that is found or allowed (2.5.2b28)."""
        if self.recognition.steers:
            return  # the new car recognition holds from the plug-in, and lets go (rule 27 with it)
        for charger in self.chargers.values():
            await self._async_hand_back(charger, now)
            if charger.connected is False and (charger.allowed or charger.hold_told):
                # Unplugged: the next car is asked about again, and is not allowed until it is.
                charger.allowed = charger.hold_told = False
                self.async_save()
            unknown = (
                self.hold_on(charger)
                and charger.connected is True
                and not charger.allowed
                and self.pairing.occupant(charger) is None
                and self.charger_control(charger.charger_id)[0] == CONTROL_RELEASED
            )
            if not unknown:
                charger.unknown_since = None
            elif charger.unknown_since is None:
                charger.unknown_since = now
            entity = charger.switch_entity
            if entity is None:
                continue
            if self.holds_unknown(charger, now):
                off = self._state(entity) == STATE_OFF and charger.hold_sent
                if not off and (charger.hold_tried_at is None or elapsed(now, charger.hold_tried_at) >= OPEN_RETRY):
                    charger.hold_tried_at = now
                    if await self._async_switch(entity, False, name=charger.name) is None and not charger.hold_sent:
                        charger.hold_sent = True
                        self.events.add(now, "hold_unknown", charger=charger.name, connected=charger.connected)
                        self.async_save()
                if (
                    charger.connected is True
                    and not charger.hold_told
                    and charger.unknown_since is not None
                    and elapsed(now, charger.unknown_since) >= PAIR_ASK_AFTER
                ):
                    # As long as the question "which car?" waits: a car that reports slowly is not asked about.
                    charger.hold_told = True
                    await self.pairing.async_ask_held(charger, now)
                continue
            if not charger.hold_sent:
                continue
            # Let go of: a car of the household found (its own start switches it on where it controls by it),
            # the guest, a car allowed, or the option off.
            charger.hold_sent = False
            charger.hold_tried_at = None
            self.async_save()
            self.events.add(now, "hold_over", charger=charger.name, allowed=charger.allowed)
            if charger.hold_told and not charger.asked:
                await self.notifier.clear(tag_for("pair", charger.charger_id))
            owner = self.vehicles.get(str(self.pairing.occupant(charger) or ""))
            if owner is not None and any(source == entity for _kind, source in self.control_sources(owner)):
                owner.last_sent = None
                await self._async_apply(owner, force=False)
                continue
            if self.guest.charger_id == charger.charger_id and self.guest_holds(charger.charger_id, now):
                charger.guest_last_sent = None
                await self._async_apply_guest(now)
                continue
            await self._async_switch(entity, True, name=charger.name)

    # ------------------------------------------------------------------
    # Checking that charging started

    def _watch_verify(self, vehicle: Vehicle) -> None:
        vid = vehicle.vehicle_id
        if self.recognition.steers:
            return  # the model sends again what may not have arrived (K4)
        if (cancel := self._verify_timers.pop(vid, None)) is not None:
            cancel()
        vehicle.verify_attempts = 0
        self._verify_unknown.pop(vid, None)
        if vehicle.decision.control not in (CONTROL_CHARGE, CONTROL_PAUSE) or vehicle.control == CONTROL_NONE:
            if vehicle.problem:
                vehicle.problem = False
                self.config_entry.async_create_task(
                    self.hass,
                    self.notifier.clear(tag_for("problem", vid), to=vehicle.notify_to),
                    f"{DOMAIN} clear problem",
                )
            return
        self._verify_timers[vid] = async_call_later(self.hass, VERIFY_DELAY, partial(self._verify_soon, vid))

    @callback
    def _verify_soon(self, vehicle_id: str, _now: datetime) -> None:
        self._verify_timers.pop(vehicle_id, None)
        self.config_entry.async_create_task(self.hass, self._async_verify(vehicle_id), f"{DOMAIN} verify charging")

    async def _async_verify(self, vehicle_id: str) -> None:
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None or vehicle.connected is False or vehicle.control == CONTROL_NONE or self.recognition.steers:
            return
        desired = vehicle.decision.control
        charging = vehicle.charging
        if desired not in (CONTROL_CHARGE, CONTROL_PAUSE):
            return
        if charging is None:
            # No charging sensor: nothing to check against. One that does not answer right now is
            # asked again a few times, so a car that did not start is still found when it is back.
            tries = self._verify_unknown.get(vehicle_id, 0)
            if vehicle.charging_entity and tries < VERIFY_UNKNOWN_TRIES:
                self._verify_unknown[vehicle_id] = tries + 1
                self._verify_timers[vehicle_id] = async_call_later(
                    self.hass, VERIFY_DELAY, partial(self._verify_soon, vehicle_id)
                )
            return
        self._verify_unknown.pop(vehicle_id, None)
        want = desired == CONTROL_CHARGE
        soc = vehicle.current_soc
        if want and (
            vehicle.decision.reason in ("keep_on", REASON_PREHEAT) or (soc is not None and soc >= vehicle.target - 1)
        ):
            # A full car does not draw power, and that is fine.
            want = charging
        if charging == want:
            vehicle.problem_seen = None
            vehicle.problem_tries = 0
            if vehicle.problem:
                vehicle.problem = False
                await self.notifier.clear(tag_for("problem", vehicle_id), to=vehicle.notify_to)
                self.async_update_listeners()
            return
        attempt = vehicle.verify_attempts
        if attempt < len(VERIFY_BACKOFF):
            # Not what it was told: tell it again, and look again a little later each time.
            vehicle.verify_attempts += 1
            await self._async_apply(vehicle, force=True)
            self._verify_timers[vehicle_id] = async_call_later(
                self.hass, VERIFY_BACKOFF[attempt], partial(self._verify_soon, vehicle_id)
            )
            return
        seen = self._problem_state(vehicle)
        if not vehicle.problem:
            vehicle.problem = True
            vehicle.problem_seen = seen
            key = "problem" if want else "problem_pause"
            if want and self._after_pause(vehicle):
                key = "problem_resume_learned" if vehicle.learned.did_not_resume() else "problem_resume"
                self.async_save()
                if key == "problem_resume_learned":
                    self.schedule_recalculate(force=True)
            if self.notify_muted(vehicle):
                return
            await self.notifier.send(
                title=vehicle.name,
                message=self._text(key, name=vehicle.name),
                tag=tag_for("problem", vehicle_id),
                to=vehicle.notify_to,
                icon="mdi:alert-circle-outline",
                color=COLOR_ERROR,
            )
        elif seen != vehicle.problem_seen:
            # Still wrong, and something has changed (plugged in again, its level, target or limit, why it is to
            # charge): tried again, as at first.
            vehicle.problem_seen = seen
            vehicle.problem_tries = 0
            await self._async_apply(vehicle, force=True)
        elif vehicle.problem_tries < len(PROBLEM_BACKOFF):
            # Still wrong with nothing changed (a car asleep, a command lost): a few more tries, further apart each
            # time, then no more until something changes (2.5.2b38, a tester: a car held at 80 % by the car itself
            # got "start" 24 times in a night). It is still looked at, and the problem ends when it does.
            await self._async_apply(vehicle, force=True)
            vehicle.problem_tries += 1
        wait = (
            PROBLEM_BACKOFF[min(vehicle.problem_tries, len(PROBLEM_BACKOFF)) - 1]
            if vehicle.problem_tries
            else PROBLEM_RECHECK
        )
        self._verify_timers[vehicle_id] = async_call_later(
            self.hass, max(wait, PROBLEM_RECHECK), partial(self._verify_soon, vehicle_id)
        )
        self.async_update_listeners()

    @staticmethod
    def _problem_state(vehicle: Vehicle) -> tuple[Any, ...]:
        """What, changed, is worth one more command to a car that does not do what it is told."""
        soc = vehicle.current_soc
        return (
            vehicle.connected_since,
            None if soc is None else round(soc),
            vehicle.target,
            vehicle.target_from_car,
            vehicle.decision.control,
            vehicle.decision.reason,
            vehicle.mode,
        )

    @staticmethod
    def _after_pause(vehicle: Vehicle) -> bool:
        """Whether the car should take up a planned charge after a pause it has charged before."""
        session = vehicle.session
        return (
            vehicle.decision.reason == "planned"
            and session is not None
            and not session.charging
            and bool(session.periods)
            and session.energy >= BLIP_KWH
        )

    # ------------------------------------------------------------------
    # Sessions, live notifications and widgets

    @staticmethod
    def _states_unknown(vehicle: Vehicle) -> bool:
        """Whether the car's own sensors are unavailable, e.g. while its integration starts."""
        return (
            (vehicle.charging_entity is not None and vehicle.charging is None)
            or (vehicle.connected_entity is not None and vehicle.connected is None)
            or (vehicle.home_entity is not None and vehicle.home is None)
        )

    def _charger_says_out(self, vehicle: Vehicle) -> bool:
        """The car's charger has a plug sensor, and it says no car is plugged in."""
        charger = self.chargers.get(vehicle.charger_id or "")
        return charger is not None and charger.connected_entity is not None and charger.connected is False

    def _session_unknown(self, vehicle: Vehicle) -> bool:
        """Whether too little is known to start or end a charge.

        A car whose plug sensor does not know (a cloud that says "unknown" when the car is not plugged in) is out
        when its charger says so (Frederik, support #8: one charge from 3/12, 333 kWh, never ended).
        """
        if vehicle.connected is None and vehicle.connected_entity is not None and self._charger_says_out(vehicle):
            return (vehicle.charging_entity is not None and vehicle.charging is None) or (
                vehicle.home_entity is not None and vehicle.home is None
            )
        return self._states_unknown(vehicle)

    async def _async_session(self, vehicle: Vehicle, now: datetime) -> None:
        if self._session_unknown(vehicle):
            # Not known whether it charges: a charge going on is neither ended nor reported.
            return
        if vehicle.charging is not None or vehicle.control != CONTROL_NONE:
            charging = self._is_charging(vehicle)
        else:
            # Without a charging sensor or control, a rising charge level is the only sign of charging.
            rising = vehicle.last_rise is not None and elapsed(now, vehicle.last_rise) < IDLE_END
            charging = rising and vehicle.connected is not False
        if charging:
            resumed = vehicle.start_session(now, vehicle.decision.reason)
            session = vehicle.session
            if (
                session is not None
                and not session.elsewhere
                and session.energy < 0.1
                and self.charges_elsewhere(vehicle)
            ):
                session.elsewhere = True  # a charge that began away: kept apart from the home's
                self.events.add(now, "charging_elsewhere", vehicle=vehicle.name)
            if resumed and vehicle.decision.reason == "planned" and vehicle.learned.resumes is not True:
                # Charging again after a pause in the plan: the car does that.
                vehicle.learned.resumed()
                self.async_save()
            if vehicle.pause_notice:
                # Charging again: the "paused" message is no longer true.
                vehicle.pause_notice = False
                self.async_save()
                if self.notifier.enabled:
                    await self.notifier.clear(tag_for("done", vehicle.vehicle_id), to=vehicle.notify_to)
            if (
                vehicle.settings.get(SET_LIVE)
                and self.notifier.enabled
                and not self.notify_muted(vehicle)
                and self._live_here(vehicle)
            ):
                await self._async_live(vehicle, now)
            elif vehicle.live_active:
                # Not updated any more (the car is out, and its messages are off away; or live is turned off): the
                # one on the phone goes, rather than stand still (a tester, 2/12: 58 % all day, the car at 80 %; 2.5.1b5).
                await self._async_end_live(vehicle)
            return
        if vehicle.live_active:
            await self._async_end_live(vehicle)
        if vehicle.session is None:
            return
        if vehicle.session.charging:
            self._count_tail(vehicle, now)
            vehicle.stop_charging(now)
            # A charge that rose enough teaches the car's speed; a smaller one is measured on.
            vehicle.finish_measurement()
            self.async_save()
            if vehicle.session.last_period_energy >= 0.1 and not vehicle.session.elsewhere:
                await self._async_notify_stopped(vehicle, now)
        if self._session_over(vehicle, now):
            blip = vehicle.session_is_blip() and not vehicle.plug_sessions
            away = vehicle.session is not None and vehicle.session.elsewhere
            entry = vehicle.end_session(
                now, min_energy=BLIP_KWH if blip else 0.1, place=self.insight.place_now(vehicle) if away else None
            )
            self.async_save()
            if entry is not None and entry.get("elsewhere"):
                await self._async_notify_outside(vehicle, entry)

    def _session_over(self, vehicle: Vehicle, now: datetime) -> bool:
        """Whether the stopped charge goes to the history now.

        With a plug sensor: once the car has been unplugged for a little
        while (or has left home). Without one: right away, except a blip,
        which waits for a charge to join.
        """
        session = vehicle.session
        if session is None or session.charging:
            return False
        if vehicle.plug_sessions:
            if vehicle.at_home is False:
                return True
            out = vehicle.connected is False or (vehicle.connected is None and self._charger_says_out(vehicle))
            unplugged = vehicle.unplugged_at
            return out and unplugged is not None and elapsed(now, unplugged) >= UNPLUG_CONFIRM
        if not vehicle.session_is_blip():
            return True
        last = session.periods[-1].end if session.periods else session.start
        return last is None or elapsed(now, last) >= BLIP_HOLD

    async def _async_notify_plugged(self, vehicle: Vehicle, now: datetime) -> None:
        """Once a plug-in: which charger the car is at, when it is to be ready and how it charges.

        Sent when the car and the charger have found each other for sure and the plan is made, so a quick
        look at the phone says it is all connected; given up when that does not happen within a while.
        """
        since = vehicle.connected_since
        if since is None or vehicle.plug_noted == since or elapsed(now, since) < PLUG_NOTE_AFTER:
            return
        if elapsed(now, since) > PLUG_NOTE_WITHIN:
            vehicle.plug_noted = since
            return
        charger = self.chargers.get(vehicle.charger_id or "")
        if (
            vehicle.connected is not True
            or vehicle.at_home is False
            or vehicle.elsewhere
            or vehicle.odd_since is not None
            or charger is None
            or self.pairing.occupant(charger) != vehicle.vehicle_id
        ):
            return
        charge_now = vehicle.decision.control == CONTROL_CHARGE and vehicle.mode == MODE_CHARGE_NOW
        if not charge_now and vehicle.plan is None and vehicle.plan_error is None:
            return  # the plan is not made yet
        if vehicle.planned_at is not None and vehicle.planned_at < since and not charge_now:
            return
        vehicle.plug_noted = since
        if not vehicle.settings.get(SET_NOTIFY_PLUG) or not self.notifier.enabled or self.notify_muted(vehicle):
            return
        message = self._plugged_text(vehicle, now, charge_now)
        self.events.add(now, "plugged_note", vehicle=vehicle.name, charger=charger.name, message=message)
        await self.notifier.send(
            title=f"{vehicle.name} · {charger.name}",
            message=message,
            tag=tag_for("plug", vehicle.vehicle_id),
            to=vehicle.notify_to,
            icon="mdi:ev-plug-type2",
            color=COLOR_CHARGE,
        )

    def _plugged_text(self, vehicle: Vehicle, now: datetime, charge_now: bool) -> str:
        """``Ugeplan, i morgen kl. 07.00 · 80 %. Lader i nat 01.00-03.30, ca. 12,40 kr.``"""
        deadline = vehicle.deadline
        target = f"{self._num(vehicle.target, 0)} %"
        if deadline is not None and not charge_now:
            trip = vehicle.trip
            if vehicle.calendar_event is not None and deadline == vehicle.calendar_event:
                source = self._text("src_calendar")
            elif trip is not None and deadline == trip["at"]:
                source = self._departure_name(str(trip.get("kind") or ""))
            else:
                source = self._text("src_week")
            head = self._text("plug_when", source=source, day=self._day(deadline, now), time=self._time(deadline))
            head = f"{head} · {target}"
        else:
            head = target
        plan = vehicle.plan
        soc = vehicle.current_soc
        if charge_now:
            tail = self._text("plug_now")
        elif soc is not None and soc >= vehicle.target - 0.5:
            tail = self._text("plug_full")
        elif plan is not None and plan.segments:
            tail = self._text("plug_plan", window=self._plan_windows(plan), cost=self._money(round(plan.cost, 2)))
        elif vehicle.plan_error in ("no_price_data", "not_enough_prices"):
            tail = self._text("plug_prices")
        else:
            tail = ""
        return f"{head}. {tail}".strip()

    def _departure_name(self, kind: str) -> str:
        """A departure's name, as the household calls it."""
        found = find_departure(self.settings.get("departures"), kind)
        if found is not None and found.get("name"):
            return str(found["name"])
        key = f"dep_{kind}"
        table = TEXT_DA if self._danish else TEXT_EN
        return table.get(key, kind)

    @staticmethod
    def stop_notice(full: bool, resumes: bool, paused_by_hand: bool, steered: bool) -> str | None:
        """The message a charge that stopped sends, if any.

        Insight steers (PLANREGLER.md, rule 7; 2.5.0b100): a stop between two of the plan's periods sends nothing.
        The stay has one message when the car is plugged in (the plan) and one when it is charged. A stop the plan
        does not go on after is still said.
        """
        if full:
            return "done"
        if paused_by_hand:
            return None  # paused by someone in the panel: they know
        if resumes:
            return None if steered else "paused_until"
        return "paused"

    async def _async_notify_stopped(self, vehicle: Vehicle, now: datetime) -> None:
        """Charging stopped: done, or paused until the plan goes on."""
        session = vehicle.session
        if session is None or not vehicle.settings.get(SET_NOTIFY_DONE) or not self.notifier.enabled:
            return
        if self.notify_muted(vehicle):
            return
        soc = vehicle.current_soc
        # Stopped short of the target: say so, and when it goes on.
        full = soc is None or soc >= vehicle.target - 1 or vehicle.connected is False
        if (
            full
            and vehicle.week_target is not None
            and session.energy < DONE_LEAST_KWH
            and vehicle.connected is not False
        ):
            return  # with the week plan steering, a top-up of a few minutes is not "Ladet" (2.5.0b89)
        plan = vehicle.plan
        resume = plan.start if plan is not None and plan.start is not None and plan.start > now else None
        key = self.stop_notice(
            full,
            resume is not None,
            vehicle.settings.get(SET_MODE) == MODE_PAUSE,
            self.insight.steers(vehicle),
        )
        if key is None:
            return
        vehicle.pause_notice = key != "done"
        await self.notifier.send(
            title=vehicle.name,
            message=self._text(
                key,
                soc=self._num(soc, 0) if soc is not None else "?",
                energy=self._num(round(session.energy, 2), 1),
                cost=self._money(round(session.cost, 2)),
                target=self._num(vehicle.target, 0),
                window=self._plan_windows(plan) if resume is not None and plan is not None else "-",
            ),
            tag=tag_for("done", vehicle.vehicle_id),
            to=vehicle.notify_to,
            icon=battery_icon(soc, full=full),
            color=COLOR_CHARGE,
        )

    async def _async_end_live(self, vehicle: Vehicle) -> None:
        """The live notification ends."""
        vehicle.live_active = False
        vehicle.live_sent_at = None
        await self.notifier.clear(tag_for("live", vehicle.vehicle_id), to=vehicle.notify_to)

    async def _async_live(self, vehicle: Vehicle, now: datetime) -> None:
        soc = vehicle.current_soc
        first = not vehicle.live_active
        if not first and vehicle.live_sent_at is not None:
            soc_moved = soc is not None and (vehicle.live_sent_soc is None or abs(soc - vehicle.live_sent_soc) >= 1)
            reason_moved = vehicle.live_sent_reason != vehicle.decision.reason
            if not reason_moved and (not soc_moved or elapsed(now, vehicle.live_sent_at) < LIVE_MIN_INTERVAL):
                return
        plan = vehicle.plan
        until = None
        if vehicle.decision.reason == "planned" and plan is not None:
            until = next((seg["end"] for seg in plan.segments if seg["start"] <= now < seg["end"]), None)
        target = vehicle.target
        step = vehicle.low_step if vehicle.decision.reason == REASON_LOW_PRICE else None
        if step is not None:
            # A low-price step charges to its own level: the message names the price and the step, as every screen
            # does (PLANREGLER.md, rules 5 and 18; 2.5.0b110).
            target = max(target, step[1])
        message = self._text(
            f"live_{vehicle.decision.reason}"
            if vehicle.decision.reason in ("planned", "low_soc")
            else "live_low_price"
            if step is not None
            else "live_charging",
            target=self._num(target, 0),
            deadline=self._time(vehicle.deadline) if vehicle.deadline else "-",
            **self._low_step_values(step),
        )
        await self.notifier.live(
            tag=tag_for("live", vehicle.vehicle_id),
            to=vehicle.notify_to,
            title=vehicle.name,
            message=message,
            critical_text=f"{self._num(soc, 0)} %" if soc is not None else None,
            progress=round(soc) if soc is not None else None,
            progress_max=round(target),
            until=until,
            icon=battery_icon(soc, charging=True),
            first=first,
        )
        vehicle.live_active = True
        vehicle.live_sent_at = now
        vehicle.live_sent_soc = soc
        vehicle.live_sent_reason = vehicle.decision.reason
        self.async_save()

    def _maybe_refresh_widgets(self, now: datetime) -> None:
        """Refresh iOS widgets when a car's status changes (at most every 15 minutes)."""
        statuses = {vid: vehicle.status() for vid, vehicle in self.vehicles.items()}
        if statuses == self._last_status:
            return
        first_run = not self._last_status
        self._last_status = statuses
        if first_run or not self.update_widgets or not self.notifier.enabled:
            return
        if self._widgets_sent is not None and elapsed(now, self._widgets_sent) < WIDGET_MIN_INTERVAL:
            if self._widgets_timer is None:
                delay = WIDGET_MIN_INTERVAL - (now - self._widgets_sent)

                @callback
                def later(_now: datetime) -> None:
                    self._widgets_timer = None
                    self._widgets_sent = dt_util.now()
                    self.config_entry.async_create_task(self.hass, self.notifier.update_widgets(), f"{DOMAIN} widgets")

                self._widgets_timer = async_call_later(self.hass, delay, later)
            return
        self._widgets_sent = now
        self.config_entry.async_create_task(self.hass, self.notifier.update_widgets(), f"{DOMAIN} widgets")

    # ------------------------------------------------------------------
    # Reminders

    async def _async_reminders(self, now: datetime) -> None:
        for vehicle in self.vehicles.values():
            if self.notifier.enabled and self._reminder_due(vehicle, now):
                await self._async_remind(vehicle, now)

    def _reminder_due(self, vehicle: Vehicle, now: datetime) -> bool:
        """Whether a plug-in reminder (or a repeat of it) should go out now."""
        s = vehicle.settings
        if not s.get(SET_REMINDER):
            return False
        moment = parse_hhmm(s.get(SET_REMINDER_TIME))
        if moment is None or now.time() < moment:
            return False
        days = s.get(SET_REMINDER_DAYS)
        if isinstance(days, list) and WEEKDAYS[now.weekday()] not in days:
            return False
        if vehicle.reminded_on == now.date().isoformat():
            # Already reminded (or skipped for the price) today: only repeat it.
            repeat = to_float(s.get(SET_REMINDER_REPEAT)) or 0.0
            if repeat <= 0 or not 0 < vehicle.reminders_sent <= REMINDER_MAX_REPEATS or vehicle.reminded_at is None:
                return False
            if elapsed(now, vehicle.reminded_at) < timedelta(minutes=repeat):
                return False
        if vehicle.connected is not False or vehicle.at_home is False:
            return False
        return self.plug_needed(vehicle, now)

    def plug_needed(self, vehicle: Vehicle, now: datetime) -> bool:
        """Whether the car should be put in the charger tonight (2.5.2b42; one answer for the reminder, the evening,
        "I aften", Insight's evening and the morning's "remember tonight"): below "remind below" (with the reminder
        on), or the week plan charges it within a day or cannot reach its target before the car next leaves without
        tonight. Not a car that is plugged in, away, has what it aims for, or whose charger a guest has tonight
        (before, the week plan asked for a car at 100 % whenever it had a departure ahead; and the evening asked for
        any car below its target)."""
        if vehicle.connected is True or vehicle.at_home is False or self._guest_has_its_charger(vehicle, now):
            return False
        charger_id = self.week_charger(vehicle)
        if (
            charger_id
            and any(
                other is not vehicle and other.charger_id == charger_id and other.connected is True
                for other in self.vehicles.values()
            )
            and not (
                vehicle.charger_id is None and vehicle.finds_charger and self._other_charger_free(vehicle, charger_id)
            )
        ):
            # Another car of the household is in its charger: Insight's evening asks about the swap. Steered, a car
            # whose charger is found each time is at the one it uses (30/12, 2.5.2b44): not reminded each evening to
            # take the cable from the car in it.
            return False
        soc = vehicle.current_soc
        below = (to_float(vehicle.settings.get(SET_REMINDER_SOC)) or 0.0) if vehicle.settings.get(SET_REMINDER) else 0.0
        if soc is not None and soc < below:
            return True
        if vehicle.week_target is None:
            return False
        if soc is not None and soc >= vehicle.week_target - 0.5:
            return False
        # The week plan lays a charge for it within a day (tonight's cheap night: lost if it is not plugged in), or
        # it must have tonight before it next leaves. A level not known: as the week plan has it.
        nxt = self.insight.next_charge(vehicle.vehicle_id, now)
        start = dt_util.parse_datetime(str(nxt.get("start"))) if nxt else None
        if start is not None and start - now < timedelta(hours=24):
            return True
        deadline = vehicle.week_deadline
        return deadline is not None and deadline - now <= timedelta(hours=24)

    def _guest_has_its_charger(self, vehicle: Vehicle, now: datetime) -> bool:
        """A guest charges at this car's charger tonight: the car is not asked to be plugged in there (2.5.2b42)."""
        if self.settings.get("guests") is False:
            return False
        charger, start = self.guest.charger, self.guest.plan_start
        if charger is None or charger.charger_id != self.week_charger(vehicle):
            return False
        if self.guest.status(now) not in (GUEST_PLANNED, GUEST_CHARGING, GUEST_STOPPED):
            return False
        return start is None or start - now <= timedelta(hours=18)

    async def _async_remind(self, vehicle: Vehicle, now: datetime) -> None:
        s = vehicle.settings
        today = now.date().isoformat()
        if vehicle.reminded_on != today:
            vehicle.reminded_on, vehicle.reminders_sent = today, 0
        hours = to_float(s.get(SET_REMINDER_HORIZON)) or 24.0
        cheapest = self._cheapest_slot(now, timedelta(hours=hours))
        # Only at a low price also when the week plan steers (2.5.2b42: the choice was passed over).
        if s.get(SET_REMINDER_PRICE_ENABLED) and vehicle.reminders_sent == 0:
            limit = to_float(s.get(SET_REMINDER_PRICE))
            if cheapest is None or (limit is not None and cheapest.price > limit):
                # Not cheap enough: no reminder today.
                self.async_save()
                return
        vehicle.reminders_sent += 1
        vehicle.reminded_at = now
        self.async_save()
        soc = vehicle.current_soc
        plan = vehicle.plan
        planned = plan is not None and bool(plan.segments) and not plan.fallback
        if planned and plan is not None:
            # When it charges and about what it costs, as the plug-in message says it (2.5.2b43).
            text = self._text(
                "reminder_plan",
                name=vehicle.name,
                soc=self._num(soc, 0),
                window=self._plan_windows(plan),
                cost=self._money(plan.cost),
            )
        else:
            text = self._text("reminder", name=vehicle.name, soc=self._num(soc, 0))
            if plan is not None and plan.fallback:
                text = f"{text} " + self._text("plug_prices")  # no prices yet: no hours or kroner to give
        # The cheapest quarter only without a plan: with one it may lie outside the hours the plan charges in, and the
        # two times read as a contradiction (2.5.2b43: "02.00-04.30" and "Billigste pris … 00.45-01.00").
        if cheapest is not None and not planned and not (plan is not None and plan.fallback):
            text = f"{text} " + self._text(
                "reminder_cheapest",
                price=self._money(cheapest.price),
                when=self._window(cheapest.start, cheapest.end),
            )
        await self.notifier.send(
            title=self._text("reminder_title", name=vehicle.name),
            message=text,
            tag=tag_for("reminder", vehicle.vehicle_id),
            icon=battery_icon(soc),
            color=COLOR_WARN,
            actions=[
                {"action": f"{ACTION_CHARGE_NOW}_{vehicle.vehicle_id}", "title": self._text("action_charge_now")},
                {"action": f"{ACTION_FOLLOW_PLAN}_{vehicle.vehicle_id}", "title": self._text("action_follow")},
            ],
            to=vehicle.notify_to,
        )

    def evening_rule(self) -> dict[str, Any]:
        """The evening status: each car's level and plan at a set time, also when it is plugged in."""
        return {**EVENING_DEFAULT, **((self.settings.get("messages") or {}).get("evening") or {})}

    async def _async_evening(self, now: datetime) -> None:
        rule = self.evening_rule()
        if not rule.get("on") or not self.notifier.enabled:
            return
        if self.curator.active:
            return  # Insight says the evening for the whole household, when the cars are home (curator.py)
        moment = parse_hhmm(rule.get("at")) or time(22)
        today = now.date().isoformat()
        if now.time() < moment or self._evening_sent == today:
            return
        if not (now - now.replace(hour=moment.hour, minute=moment.minute, second=0, microsecond=0)) < timedelta(
            minutes=30
        ):
            # Started long after the time (a restart): not today.
            self._evening_sent = today
            self.async_save()
            return
        self._evening_sent = today
        self.async_save()
        days = rule.get("days")
        if isinstance(days, list) and now.weekday() not in days:
            return
        cars = rule.get("cars")
        for vehicle in self.vehicles.values():
            if isinstance(cars, list) and vehicle.vehicle_id not in cars:
                continue
            plugged = vehicle.connected is True
            if (rule.get("plugged") == "in" and not plugged) or (rule.get("plugged") == "out" and plugged):
                continue
            if rule.get("plugged") != "in" and not self.plug_needed(vehicle, now):
                continue  # nothing to do for it tonight: no message (2.5.2b42); "plugged in" asked for still comes
            await self.notifier.send(
                title=self._text("evening_title", name=vehicle.name),
                message=self._evening_text(vehicle),
                tag=tag_for("evening", vehicle.vehicle_id),
                icon=battery_icon(vehicle.current_soc, charging=vehicle.connected is True),
                color="#5B5BD6",
                to=vehicle.notify_to,
                progress=(round(vehicle.current_soc), 100)
                if rule.get("live") and vehicle.current_soc is not None
                else None,
            )

    def curated_evening_lines(self, now: datetime) -> list[str]:
        """Insight's evening message: one line for each car at home, from the one plan (PLANREGLER.md, rule 5)."""
        lines = []
        for vehicle in self.vehicles.values():
            if self.notify_muted(vehicle) or not self.plug_needed(vehicle, now):
                continue  # only a car to put in the charger tonight (2.5.2b42): nothing to do, no message
            lines.append(f"{vehicle.name}: {self._evening_text(vehicle)}")
        if lines and (guest := self._guest_tonight(now)):
            lines.append(guest)
        return lines

    def _guest_tonight(self, now: datetime) -> str | None:
        """``Gæst: lader i Carport 01.00-04.00``: a guest who charges tonight, said with the evening (2.5.2b42)."""
        if self.settings.get("guests") is False or self.guest.status(now) not in (
            GUEST_PLANNED,
            GUEST_CHARGING,
            GUEST_STOPPED,
        ):
            return None
        charger, start, end = self.guest.charger, self.guest.plan_start, self.guest.plan_end
        if charger is None or start is None or end is None or start - now > timedelta(hours=18):
            return None
        return self._text("evening_guest", charger=charger.name, start=self._time(start), end=self._time(end))

    def curated_tomorrow_lines(self, now: datetime) -> list[str]:
        """The morning's message ends with what is to do today: a car the plan charges tonight, not plugged in."""
        lines = []
        for vehicle in self.vehicles.values():
            # The same answer as the evening's (2.5.2b42): the morning does not ask for what the evening will not.
            if vehicle.week_target is None or not self.plug_needed(vehicle, now):
                continue
            nxt = self.insight.next_charge(vehicle.vehicle_id, now)
            start = dt_util.parse_datetime(str(nxt.get("start"))) if nxt else None
            if nxt and start is not None and start - now < timedelta(hours=24):
                lines.append(self._text("summary_plug_tonight", name=vehicle.name, when=self._when(nxt)))
        return lines

    def _evening_text(self, vehicle: Vehicle) -> str:
        """``54 % · sidder i · lader 01.00-03.30, ca. 12,40 kr. · klar kl. 07.00``"""
        soc = vehicle.current_soc
        level = f"{self._num(soc, 0)} %" if soc is not None else "?"
        if vehicle.connected is not True:
            now = dt_util.now()
            if self.plug_needed(vehicle, now):
                return self._text("evening_out", level=level) + self._text("evening_low")
            if vehicle.week_target is not None:
                nxt = self.insight.next_charge(vehicle.vehicle_id, now)
                tail = self._text("evening_next", when=self._when(nxt)) if nxt else self._text("evening_none")
                return self._text("evening_out", level=level) + tail
            return self._text("evening_out", level=level)
        text = self._text("evening_in", level=level)
        plan = vehicle.plan
        if soc is not None and soc >= vehicle.target - 0.5:
            # It has what it aims for: "nok til" its departure, not "fuld" and "klar" (the owner, 29/11; 2.5.0b115).
            if vehicle.deadline is not None:
                return text + self._text("evening_enough", time=self._time(vehicle.deadline))
            text += self._text("evening_full")
        elif plan is not None and plan.segments:
            text += self._text("evening_plan", window=self._plan_windows(plan), cost=self._money(round(plan.cost, 2)))
        elif vehicle.plan_error in ("no_price_data", "not_enough_prices"):
            text += self._text("evening_prices")
        if vehicle.deadline is not None:
            text += self._text("evening_ready", time=self._time(vehicle.deadline))
        return text

    def _when(self, charge: Mapping[str, Any]) -> str:
        """A charge of the week plan as it is said: ``fre 11.00-14.00``."""
        start = dt_util.parse_datetime(str(charge.get("start")))
        end = dt_util.parse_datetime(str(charge.get("end")))
        if start is None or end is None:
            return ""
        days = (
            ["man", "tir", "ons", "tor", "fre", "lør", "søn"]
            if self._danish
            else ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        )
        return f"{days[dt_util.as_local(start).weekday()]} {self._time(start)}-{self._time(end)}"

    def _cheapest_slot(self, now: datetime, ahead: timedelta = timedelta(hours=24)) -> PriceSlot | None:
        """The cheapest price from now until ``ahead``."""
        horizon = now + ahead
        upcoming = [slot for slot in self.price_slots(now) if slot.end > now and slot.start < horizon]
        return min(upcoming, key=lambda slot: (slot.price, slot.start), default=None)

    async def _async_clear_reminder(self, vehicle: Vehicle) -> None:
        if vehicle.reminded_on and self.notifier.enabled:
            await self.notifier.clear(tag_for("reminder", vehicle.vehicle_id), to=vehicle.notify_to)

    @callback
    def _handle_notification_cleared(self, event: Event) -> None:
        """A message swiped away (Android): Insight counts its summaries (2.5.0b85)."""
        tag = event.data.get("tag")
        if isinstance(tag, str):
            self.curator.swipe(tag, dt_util.now())

    async def _async_notify_outside(self, vehicle: Vehicle, entry: Mapping[str, Any]) -> None:
        """A charge away has ended: what did it cost? Answered in the message, or in EV Planner (2.5.2b8)."""
        if not self.notifier.enabled:
            return
        place = entry.get("place")
        await self.notifier.send(
            title=self._text("outside_title", name=vehicle.name),
            message=self._text(
                "outside",
                energy=self._num(entry.get("energy"), 0),
                start=self._num(entry.get("start_soc"), 0),
                end=self._num(entry.get("end_soc"), 0),
                place=f" \u00b7 {place}" if place else "",
            ),
            tag=tag_for("outside", vehicle.vehicle_id),
            icon="mdi:ev-station",
            color=COLOR_WARN,
            actions=[
                {
                    "action": f"{ACTION_OUTSIDE}_{vehicle.vehicle_id}",
                    "title": self._text("outside_reply"),
                    "behavior": "textInput",
                    "textInputButtonTitle": self._text("outside_save"),
                    "textInputPlaceholder": self._text("outside_hint"),
                },
                {"action": f"{ACTION_OUTSIDE_FREE}_{vehicle.vehicle_id}", "title": self._text("outside_free")},
            ],
            to=vehicle.notify_to,
        )

    def price_outside(
        self, vehicle_id: str, entry_id: str | None, cost: float | None, kind: str | None
    ) -> dict[str, Any] | None:
        """A charge away gets its price (the newest without one when no entry is named)."""
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None:
            return None
        if entry_id is None:
            entry_id = next(
                (str(e["id"]) for e in vehicle.history if e.get("elsewhere") and e.get("cost") is None and e.get("id")),
                None,
            )
        entry = vehicle.price_outside(entry_id, cost, kind) if entry_id else None
        if entry is not None:
            self.events.add(dt_util.now(), "outside_priced", vehicle=vehicle.name, cost=entry.get("cost"), how=kind)
            self.async_save()
            self.async_update_listeners()
        return entry

    def _outside_answer(self, action: str, reply: str) -> bool:
        """A message's answer about a charge away: its price written in, or "free"."""
        free = action.startswith(f"{ACTION_OUTSIDE_FREE}_")
        if free:
            vehicle_id = action.removeprefix(f"{ACTION_OUTSIDE_FREE}_")
        elif action.startswith(f"{ACTION_OUTSIDE}_"):
            vehicle_id = action.removeprefix(f"{ACTION_OUTSIDE}_")
        elif action == ACTION_REPLY:
            # Android: the reply has no car. The one car with a charge away without a price in the last day.
            since = (dt_util.now() - timedelta(days=1)).isoformat()
            waiting = [
                v.vehicle_id
                for v in self.vehicles.values()
                if any(
                    e.get("elsewhere") and e.get("cost") is None and str(e.get("end") or "") >= since for e in v.history
                )
            ]
            if len(waiting) != 1:
                return action == ACTION_REPLY
            vehicle_id = waiting[0]
        else:
            return False
        if free or "gratis" in reply.lower() or "free" in reply.lower():
            self.price_outside(vehicle_id, None, 0.0, "free")
            return True
        found = re.search(r"\d+(?:[.,]\d+)?", reply)
        if found is not None:
            self.price_outside(vehicle_id, None, float(found.group(0).replace(",", ".")), "paid")
        return True

    @callback
    def _handle_notification_action(self, event: Event) -> None:
        action = str(event.data.get("action") or "")
        if self._outside_answer(action, str(event.data.get("reply_text") or "")):
            return
        if (answer := self.pairing.action(action)) is not None:
            self.config_entry.async_create_task(
                self.hass, self.pairing.async_set(*answer), f"{DOMAIN} who is at the charger"
            )
            return
        if action.startswith(f"{ACTION_FEWER}_"):
            self.config_entry.async_create_task(
                self.hass,
                self.curator.async_fewer(action.removeprefix(f"{ACTION_FEWER}_"), dt_util.now()),
                f"{DOMAIN} fewer",
            )
            return
        for vehicle_id in self.vehicles:
            if action == f"{ACTION_KEEP_NIGHT}_{vehicle_id}":
                self.config_entry.async_create_task(
                    self.hass, self.insight.async_keep_night(vehicle_id, dt_util.now()), f"{DOMAIN} keep the night"
                )
                return
            if action == f"{ACTION_SWAP_NIGHT}_{vehicle_id}":
                # "I'll plug it in": the night is that car's, and the week plan shares the nights from now (rule 2).
                self.config_entry.async_create_task(
                    self.hass, self.insight.async_swap_night(vehicle_id, dt_util.now()), f"{DOMAIN} swap the night"
                )
                return
        for vehicle_id in self.vehicles:
            if action == f"{ACTION_CHARGE_NOW}_{vehicle_id}":
                mode = MODE_CHARGE_NOW
            elif action == f"{ACTION_FOLLOW_PLAN}_{vehicle_id}":
                mode = MODE_SMART
            else:
                continue
            self.config_entry.async_create_task(
                self.hass, self.async_set_vehicle(vehicle_id, {SET_MODE: mode}), f"{DOMAIN} notification action"
            )

    # ------------------------------------------------------------------
    # Calendars

    @callback
    def _handle_calendar_tick(self, _now: datetime) -> None:
        self.config_entry.async_create_task(self.hass, self._async_calendar_tick(), f"{DOMAIN} calendar")

    async def _async_calendar_tick(self) -> None:
        if await self._async_refresh_calendars():
            if self.insight.enabled and self.settings.get("insight_use"):
                # A trip in the calendar is a departure in the week plan: the plan again (rule 6; 2.5.0b104).
                await self.insight.async_week(dt_util.now())
            await self.async_recalculate(force=True)

    def calendars(self) -> list[str]:
        """The household's calendars, and any a car still has from its setup."""
        found = [str(entity) for entity in self.settings.get("calendars") or [] if entity]
        for vehicle in self.vehicles.values():
            if vehicle.calendar_entity and vehicle.calendar_entity not in found:
                found.append(vehicle.calendar_entity)
        return found

    async def _async_read_calendars(self, now: datetime) -> tuple[dict[str, list[Mapping[str, Any]]], bool]:
        """The events of the next hours in every calendar, read once for all the cars.

        Also whether every calendar answered: when all are asked at once, one that does not answer
        fails them all, so they are then asked one by one, and only that one is missing.
        """
        entities = self.calendars()
        if not entities:
            return {}, True

        async def ask(which: list[str]) -> Any:
            async with asyncio.timeout(COMMAND_TIMEOUT):
                return await self.hass.services.async_call(
                    "calendar",
                    "get_events",
                    {
                        "entity_id": which,
                        "start_date_time": now.isoformat(),
                        "end_date_time": (now + CALENDAR_LOOKAHEAD).isoformat(),
                    },
                    blocking=True,
                    return_response=True,
                )

        answered = True
        try:
            response = await ask(entities)
        except Exception as err:  # a calendar that is away, or whatever its integration raises
            _LOGGER.debug("Could not read the calendars together: %s", err)
            response = {}
            for entity in entities:
                try:
                    one = await ask([entity])
                except Exception as one_err:
                    _LOGGER.debug("Could not read the calendar %s: %s", entity, one_err)
                    answered = False
                    continue
                if isinstance(one, dict):
                    response.update(one)
        out: dict[str, list[Mapping[str, Any]]] = {}
        for entity in entities:
            data = response.get(entity) if isinstance(response, dict) else None
            if data is None and not answered:
                continue
            events = data.get("events") if isinstance(data, dict) else None
            out[entity] = [item for item in events if isinstance(item, Mapping)] if isinstance(events, list) else []
        return out, answered

    async def _async_refresh_calendars(self) -> bool:
        """Read the next trip of each car from the calendars; True when one changed."""
        changed = False
        now = dt_util.now()
        read, answered = await self._async_read_calendars(now)
        for vehicle in self.vehicles.values():
            if not read:
                if vehicle.calendar_event is None:
                    continue
                event, target, summary, climate = None, None, None, None
            else:
                event, target, summary, climate = self._next_trip(vehicle, read, now)
            if event is None and not answered and vehicle.calendar_event is not None and vehicle.calendar_event > now:
                # A calendar did not answer: the trip known from before stays until it does (or has passed).
                continue
            if (event, target) != (vehicle.calendar_event, vehicle.calendar_target):
                changed = True
                self.events.add(
                    now,
                    "calendar",
                    vehicle=vehicle.name,
                    departure=event,
                    target=target,
                    climate=climate,
                    title=summary,
                )
            vehicle.calendar_event, vehicle.calendar_target, vehicle.calendar_summary = event, target, summary
            vehicle.calendar_climate = climate
        return changed

    def _next_trip(
        self, vehicle: Vehicle, read: Mapping[str, list[Mapping[str, Any]]], now: datetime
    ) -> tuple[datetime | None, float | None, str | None, float | bool | None]:
        """The car's next trip in the calendars: the first event with its word that has a departure ahead."""
        keyword = vehicle.calendar_keyword.casefold()
        best: tuple[datetime, float | None, str | None, float | bool | None] | None = None
        for entity, events in read.items():
            # A calendar a car has as its own from its setup, without a word, is all that car's.
            own = entity == vehicle.calendar_entity and vehicle.calendar_takes_all
            for item in events:
                summary = str(item.get("summary") or "")
                text = f"{summary} {item.get('description') or ''}"
                if not own and keyword != "*" and (not keyword or keyword not in text.casefold()):
                    continue
                start_raw = str(item.get("start") or "")
                if "T" in start_raw:
                    start = dt_util.parse_datetime(start_raw)
                elif TRIP_TIME.search(text) and (day := dt_util.parse_date(start_raw[:10])) is not None:
                    # An all-day event with a departure in it ("Elroq 7:30").
                    start = datetime.combine(day, time(0), now.tzinfo)
                else:
                    continue  # an all-day event has no departure time
                if start is None:
                    continue
                departure, target, climate = read_trip(text, dt_util.as_local(start))
                if departure <= now or (best is not None and departure >= best[0]):
                    continue
                best = (departure, target, summary or None, climate)
        return best if best is not None else (None, None, None, None)

    # ------------------------------------------------------------------
    # Changes from entities, actions and the panel

    async def async_set_vehicle(self, vehicle_id: str, changes: Mapping[str, Any]) -> None:
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="car_not_found")
        mode_changed = False
        changes = dict(changes)
        self.events.add(dt_util.now(), "settings", vehicle=vehicle.name, changes=changes)
        target_before = vehicle.target
        if changes.pop(FORGET_RESUME, False):
            # "Try again": the car may charge again after a pause after all (e.g. a new charger).
            vehicle.learned.forget_resume()
        for key, value in changes.items():
            if key == SET_MODE and value not in MODES:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_mode")
            if key == SET_SCHEDULE:
                value = {day: str(entry) for day, entry in dict(value or {}).items() if day in WEEKDAYS}
            if key == SET_DAY_TARGETS:
                value = {day: float(entry) for day, entry in dict(value or {}).items() if day in WEEKDAYS}
            if key == SET_DAY_FIXED:
                value = [day for day in WEEKDAYS if day in set(value or [])]
            if key == SET_DAY_ONCE:
                today = dt_util.now().date().isoformat()
                value = {
                    str(day): {"time": entry.get("time"), "target": entry.get("target")}
                    for day, entry in sorted(dict(value or {}).items())
                    if str(day) >= today and isinstance(entry, Mapping)
                }
            if key == SET_TARGET_STEP:
                value = str(value) if str(value) in TARGET_STEPS else TARGET_STEP_AUTO
            if key == SET_TARGET_SOC:
                step = vehicle.own_step if SET_TARGET_STEP not in changes else Vehicle.step_of(changes[SET_TARGET_STEP])
                if step is not None:
                    # EV Planner's own steps: the target as asked, the car's limit the step above it.
                    value = float(max(10.0, min(100.0, round(float(value) / step) * step)))
                    if vehicle.target_entity:
                        await self._async_set_car_target(vehicle, value)
                elif vehicle.target_entity:
                    value = self.car_target_value(vehicle, float(value))
                    await self._async_set_car_target(vehicle, value)
            if key == SET_MODE and value != vehicle.mode:
                mode_changed = True
            vehicle.settings[key] = value
        if vehicle.mode != MODE_CHARGE_NOW:
            # Lad nu's own level is for that charge only.
            vehicle.settings[SET_NOW_TARGET] = None
        if SET_TARGET_STEP in changes and SET_TARGET_SOC not in changes:
            # New steps: the target stays where it was (the car's own limit becomes EV Planner's target).
            vehicle.settings[SET_TARGET_SOC] = target_before
        if mode_changed:
            vehicle.last_sent = None
            # Asked for by hand: at once, whatever went before.
            vehicle.paused_at = None
            vehicle.retry_after = None
            if vehicle.mode in (MODE_OFF, MODE_PAUSE, MODE_CHARGE_NOW):
                vehicle.problem = False
        self.async_save()
        if self.insight.enabled:
            # The week plan goes by the car's targets and its own choices: made again with them.
            await self.insight.async_week(dt_util.now(), vehicle.vehicle_id)
        await self.async_recalculate(force=True)

    # ------------------------------------------------------------------
    # The car's climate

    async def async_climate(self, vehicle_id: str, on: bool, temperature: float | None = None) -> None:
        """Start or stop the car's climate (heating or cooling) now."""
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="car_not_found")
        if not vehicle.climate_entity:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_climate_entity")
        error = await self._async_climate(vehicle, on, temperature)
        if error is not None:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="climate_failed", translation_placeholders={"error": error}
            )
        self.async_update_listeners()

    async def _async_climate(self, vehicle: Vehicle, on: bool, temperature: float | None = None) -> str | None:
        """Turn the climate on or off: a climate entity at a temperature, or a switch, button or script."""
        entity = vehicle.climate_entity
        if not entity:
            return "no_climate_entity"
        domain = entity.split(".", 1)[0]
        wanted = temperature if temperature is not None else to_float(vehicle.settings.get(SET_CLIMATE_TEMP))
        calls: list[tuple[str, str, dict[str, Any]]] = []
        if domain == "climate":
            state = self.hass.states.get(entity)
            attributes = state.attributes if state is not None else {}
            if not on:
                calls.append(("climate", "set_hvac_mode", {"entity_id": entity, "hvac_mode": "off"}))
            else:
                modes = [str(mode) for mode in attributes.get("hvac_modes") or [] if str(mode) != "off"]
                order = ("heat_cool", "auto", "heat", "cool")
                mode = next((m for m in order if m in modes), modes[0] if modes else None)
                if mode is not None:
                    calls.append(("climate", "set_hvac_mode", {"entity_id": entity, "hvac_mode": mode}))
                else:
                    calls.append(("climate", "turn_on", {"entity_id": entity}))
                if wanted is not None and "temperature" in attributes:
                    calls.append(
                        (
                            "climate",
                            "set_temperature",
                            {"entity_id": entity, "temperature": climate_temperature(wanted, attributes)},
                        )
                    )
        elif domain in ("button", "input_button"):
            if on:
                calls.append((domain, "press", {"entity_id": entity}))
            elif (stop := climate_sibling(self.hass, entity, "stop")) is not None:
                # A start button with a stop button beside it (Mercedes: preclimate start and stop).
                calls.append((domain, "press", {"entity_id": stop}))
            else:
                return None  # a button starts the climate; it stops by itself
        elif domain == "script":
            calls.append(("script", "turn_on" if on else "turn_off", {"entity_id": entity}))
        else:
            calls.append(("homeassistant", "turn_on" if on else "turn_off", {"entity_id": entity}))
        now = dt_util.now()
        for service_domain, service, data in calls:
            try:
                async with asyncio.timeout(COMMAND_TIMEOUT):
                    await self.hass.services.async_call(service_domain, service, data, blocking=True)
            except Exception as err:  # whatever the car's integration raises
                error = str(err) or type(err).__name__
                _LOGGER.warning("Could not %s the climate of %s: %s", service, vehicle.name, error)
                self.events.add(now, "climate", vehicle=vehicle.name, on=on, call=service, error=error)
                return error
        vehicle.climate_on_at = now if on else None
        self.events.add(now, "climate", vehicle=vehicle.name, on=on, entity=entity, temperature=wanted)
        return None

    def climate_running(self, vehicle: Vehicle) -> bool | None:
        """Whether the car's climate runs now, as its entity says (None when it cannot tell, e.g. a button)."""
        entity = vehicle.climate_entity
        state = self.hass.states.get(entity) if entity else None
        if state is None:
            return None
        if state.state in ("unknown", "unavailable") and state.domain not in ("button", "input_button"):
            return None  # a button's state is when it was last pressed, often unknown
        if state.domain == "climate":
            return state.state != "off"
        if state.domain in ("switch", "input_boolean", "script"):
            return state.state == "on"
        # A start button: a status sensor beside it says (Mercedes: preclimate status).
        status = climate_sibling(self.hass, state.entity_id, "status", domain="binary_sensor")
        if status is not None and (shown := self.hass.states.get(status)) is not None:
            return shown.state == "on" if shown.state in ("on", "off") else None
        return None

    def _draws_at_departure(self, vehicle: Vehicle, now: datetime) -> bool:
        """The car has been at its target since it was plugged in, the charger is on for it, and it draws from it,
        within ``AROUND_DEPARTURE`` of the departure that passed last or the next one (rule 30)."""
        if vehicle.reached_for is None or vehicle.decision.control != CONTROL_CHARGE:
            return False
        if not (vehicle.charging is True or self._draws(vehicle)):
            return False
        last, coming = vehicle.last_deadline, vehicle.deadline
        return (last is not None and timedelta(0) <= now - last <= AROUND_DEPARTURE) or (
            coming is not None and timedelta(0) <= coming - now <= AROUND_DEPARTURE
        )

    def _preheat(self, vehicle: Vehicle, now: datetime) -> bool:
        """Whether the car may have warmth from the grid now: it preconditions, at home, at its charger (rule 26).

        PLANREGLER.md, rule 26 (the owner and GitHub #57, 13/12; 2.5.2b28): with "Varme fra laderen" on, the charger
        is on while the car's climate runs, so the warmth comes from the grid and not from the battery. A car under
        its own limit would charge too: its limit is set to its level for it when EV Planner can set it (and back
        after, ``_async_preheat_limit``), or it may charge when that is allowed ("Må lade imens"). Otherwise the
        battery warms it, as before. ``vehicle.preheat_limit`` is the level to set the limit to, or None.
        """
        vehicle.preheat_limit = None
        vehicle.preheat_climate = False
        settings = vehicle.settings
        if vehicle.mode in (MODE_OFF, MODE_PAUSE):
            return False
        if vehicle.connected is not True or vehicle.at_home is False or vehicle.charger_id not in self.chargers:
            return False
        running = self.climate_running(vehicle)
        if running is None and vehicle.climate_on_at is not None:
            # A climate that cannot be read (a start button): as long as EV Planner's own start lasts.
            minutes = to_float(settings.get(SET_CLIMATE_MINUTES)) or 15.0
            running = elapsed(now, vehicle.climate_on_at) <= timedelta(minutes=minutes + PREHEAT_AFTER_MINUTES)
        if not running and self._draws_at_departure(vehicle, now):
            # At its target, around its departure, and it draws from the charger that is on: warmth, also without a
            # climate EV Planner can read; no stop is sent for it (PLANREGLER.md, rule 30; GitHub #55, 2.5.2b29).
            running = True
        if not running:
            return False
        vehicle.preheat_climate = True
        if not settings.get(SET_PREHEAT_GRID):
            return False  # warmed on the battery, as chosen
        soc = vehicle.current_soc
        limit = vehicle.target_from_car
        held = settings.get(SET_PREHEAT_LIMIT_FROM)
        held = held if isinstance(held, Mapping) else None
        if held is not None and limit is not None:
            if abs(limit - (to_float(held.get("to")) or -1)) < 0.5:
                vehicle.preheat_limit = limit  # set for it already
                return True
            # Changed in the car or its app meanwhile: that limit stays, and is not set down again in this warmth.
            return (soc is not None and soc + PREHEAT_AT_LIMIT >= limit) or bool(settings.get(SET_PREHEAT_CHARGE))
        if soc is not None and limit is not None and soc + PREHEAT_AT_LIMIT >= limit:
            return True  # the car stops at its own limit: it takes only the warmth
        if soc is not None and self.car_target_steps(vehicle) and not settings.get(SET_TRIP_LIMIT_FROM):
            lowered = self.car_target_value(vehicle, soc)
            if lowered <= soc + PREHEAT_AT_LIMIT:
                vehicle.preheat_limit = lowered
                return True
        return bool(settings.get(SET_PREHEAT_CHARGE))

    async def _async_preheat_limit(self, vehicle: Vehicle, now: datetime) -> None:
        """The car's own limit at its level while it preconditions on the grid, and back after it (rule 26).

        Set back only while the car still has what EV Planner set; changed in the car or its app meanwhile, the new
        limit stays. The limit before is kept in the settings, so it is set back after a restart too.
        """
        settings = vehicle.settings
        held = settings.get(SET_PREHEAT_LIMIT_FROM)
        held = held if isinstance(held, Mapping) else None
        limit = vehicle.target_from_car
        wanted = vehicle.preheat_limit if vehicle.preheating else None
        try:
            if wanted is not None:
                if limit is None:
                    return
                if held is None:
                    settings[SET_PREHEAT_LIMIT_FROM] = {"from": limit, "to": wanted}
                    self.async_save()
                if abs(limit - wanted) >= 0.5:
                    await self._async_set_car_target(vehicle, wanted)
                    self.events.add(now, "car_limit", vehicle=vehicle.name, limit=wanted, before=limit, by="preheat")
                return
            if held is None or vehicle.preheating or vehicle.preheat_climate:
                return  # nothing set, or changed in the car while it still preconditions: kept until it is over
            settings[SET_PREHEAT_LIMIT_FROM] = None
            self.async_save()
            before, to = to_float(held.get("from")), to_float(held.get("to"))
            if before is None or to is None or limit is None or abs(limit - to) >= 0.5:
                return  # changed in the car meanwhile: that limit stays
            await self._async_set_car_target(vehicle, before)
            self.events.add(now, "car_limit", vehicle=vehicle.name, limit=before, before=limit, by="preheat_over")
        except HomeAssistantError as err:
            self.events.add(now, "car_limit", vehicle=vehicle.name, error=str(err))

    def _climate_wanted(self, vehicle: Vehicle, departure: datetime) -> tuple[bool, float | None]:
        """Whether the climate starts before this departure, and at what temperature.

        A calendar event that asks for it ("klima") always does. Otherwise, with the automatic
        climate on, before a calendar trip or a preset, when it is cold enough (and the car is
        plugged in, unless that is turned off).
        """
        if departure == vehicle.calendar_event and vehicle.calendar_climate is not None:
            climate = vehicle.calendar_climate
            return True, (float(climate) if not isinstance(climate, bool) else None)
        trip = vehicle.trip
        if trip is not None and departure == trip["at"] and trip.get("climate") not in (None, False):
            # The one-off departure asks for it (the quick menu's Klar kl.).
            climate = trip["climate"]
            return True, (float(climate) if not isinstance(climate, bool) else None)
        days = vehicle.settings.get(SET_DAY_CLIMATE)
        # The week plan's day asks for the climate, at its temperature.
        wanted = to_float(days.get(WEEKDAYS[departure.weekday()])) if isinstance(days, Mapping) else None
        if departure != vehicle.calendar_event and trip is None and wanted is not None:
            return True, wanted
        if not vehicle.settings.get(SET_CLIMATE_AUTO):
            return False, None
        trip = vehicle.trip
        if departure != vehicle.calendar_event and (trip is None or departure != trip["at"]):
            return False, None
        if vehicle.settings.get(SET_CLIMATE_PLUGGED, True) and vehicle.connected is not True:
            return False, None
        below = to_float(vehicle.settings.get(SET_CLIMATE_BELOW))
        supply = self.supply_of(vehicle)
        outside = supply.temperature_at(departure)
        if outside is None:
            outside = supply.temperature_now()
        if below is not None and outside is not None and outside > below:
            return False, None
        return True, None

    async def _async_auto_climate(self, vehicle: Vehicle, now: datetime) -> None:
        """Start the climate before a departure that asks for it, once."""
        departure = vehicle.deadline
        if not vehicle.climate_entity or departure is None or departure == vehicle.climate_started_for:
            return
        minutes = to_float(vehicle.settings.get(SET_CLIMATE_MINUTES)) or 15.0
        if not departure - timedelta(minutes=minutes) <= now < departure:
            return
        start, temperature = self._climate_wanted(vehicle, departure)
        if not start:
            return
        vehicle.climate_started_for = departure
        await self._async_climate(vehicle, True, temperature)
        self.async_update_listeners()

    async def async_set_trip(
        self,
        vehicle_id: str,
        kind: str | None,
        *,
        day: date | None = None,
        target: float | None = None,
        at_time: str | None = None,
        climate: float | bool | None = None,
    ) -> datetime | None:
        """A one-off ready-by time from a preset, before the week plan; ``kind`` None: back to the week plan.

        ``climate``: the car's climate is started before it (True, or at that temperature).
        """
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="car_not_found")
        now = dt_util.now()
        at = None
        if kind == TRIP_ONCE:
            # One departure moved: that day, at its own time.
            moment = parse_hhmm(at_time) if at_time else None
            if day is not None and moment is not None:
                at = dt_util.as_local(datetime.combine(day, moment, tzinfo=dt_util.get_default_time_zone()))
            if at is None or at <= now:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_trip")
        elif kind is not None:
            departure = find_departure(self.settings.get("departures"), kind)
            if departure is not None:
                at = departure_deadline(departure, now, day)
                if target is None and isinstance(departure.get("target"), float):
                    target = departure["target"]
            else:
                # A kind from before 2.5 (an action may still name one).
                at = trip_deadline(
                    kind,
                    now,
                    morning=parse_hhmm(vehicle.settings.get(SET_MORNING)) or time(6),
                    afternoon=parse_hhmm(vehicle.settings.get(SET_AFTERNOON)) or time(15),
                    midday=parse_hhmm(vehicle.settings.get(SET_MIDDAY)) or time(12),
                    evening=parse_hhmm(vehicle.settings.get(SET_EVENING)) or time(17),
                    day=day,
                )
            if at is None:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_trip")
        vehicle.settings[SET_TRIP] = (
            None
            if at is None
            else {
                "kind": kind,
                "at": at.isoformat(),
                "target": target,
                "day": day.isoformat() if day else None,
                "climate": climate if climate not in (None, False) else None,
            }
        )
        self.events.add(now, "trip", vehicle=vehicle.name, preset=kind, deadline=at, target=target)
        self.async_save()
        if self.insight.enabled:
            # The trip is a need the week plan goes by: made again with it, not at the next hour.
            await self.insight.async_week(now, vehicle.vehicle_id)
        await self.async_recalculate(force=True)
        return at

    async def async_trip_target(self, vehicle_id: str, target: float | None) -> datetime | None:
        """A new target for the trip that is set (a preset or a moved departure); its time is kept.

        The battery's handle while a preset is the next departure: it sets that departure's target, not the
        car's own limit (a tester: Morning at 80 %, the handle moved the car's limit and sprang back).
        """
        vehicle = self.vehicles.get(vehicle_id)
        if vehicle is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="car_not_found")
        trip = vehicle.settings.get(SET_TRIP)
        if vehicle.trip is None or not isinstance(trip, Mapping):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_trip")
        now = dt_util.now()
        at: datetime = vehicle.trip["at"]
        vehicle.settings[SET_TRIP] = {**trip, "target": target}
        self.events.add(now, "trip", vehicle=vehicle.name, preset=trip.get("kind"), deadline=at, target=target)
        self.async_save()
        if self.insight.enabled:
            await self.insight.async_week(now, vehicle.vehicle_id)
        await self.async_recalculate(force=True)
        return at

    def car_target_steps(self, vehicle: Vehicle) -> tuple[float, float, float] | None:
        """The car's own charge limit: (least, most, step), when it is a number EV Planner sets."""
        entity_id = vehicle.target_entity
        if not entity_id or entity_id.split(".", 1)[0] not in ("number", "input_number"):
            return None
        state = self.hass.states.get(entity_id)
        if state is None:
            return None
        low = to_float(state.attributes.get("min"))
        high = to_float(state.attributes.get("max"))
        step = to_float(state.attributes.get("step"))
        return (
            low if low is not None else 0.0,
            high if high is not None else 100.0,
            step if step is not None and step > 0 else 1.0,
        )

    def car_target_value(self, vehicle: Vehicle, value: float) -> float:
        """A target the car takes: up to its next step (80 % for 75 % on a car that takes tens), within its range."""
        steps = self.car_target_steps(vehicle)
        if steps is None:
            return value
        low, high, step = steps
        value = low + math.ceil(round((value - low) / step, 6)) * step
        return float(max(low, min(high, round(value, 6))))

    async def _async_trip_limit(self, vehicle: Vehicle, now: datetime, *, fresh: bool = False) -> None:
        """A trip's target above the car's own limit raises the limit; when the trip is over it is put back.

        A tester (2.5.0b65): Morgen at 100 % with the car's limit at 80 %: the car stopped at 80 % and the page said
        so, but nothing raised it. Only a limit EV Planner can set (a number), and only for the trip's own target,
        and for a low-price step's level while the step charges (PLANREGLER.md, rules 11 and 18; 2.5.0b110).
        """
        if not self.car_target_steps(vehicle):
            vehicle.step_raised = False
            return
        if vehicle.settings.get(SET_PREHEAT_LIMIT_FROM):
            return  # set to the car's level for the warmth (rule 26): back first, then the trip's or the step's
        step = self._step_limit(vehicle)
        trip = vehicle.trip
        wanted = to_float(trip.get("target")) if trip is not None else None
        if (
            wanted is None
            and vehicle.calendar_target is not None
            and vehicle.calendar_event is not None
            and vehicle.deadline == vehicle.calendar_event
            and self.insight.steers(vehicle)
        ):
            # A calendar's trip is a trip in the week plan, planned over the car's limit: the limit is raised for it
            # too (PLANREGLER.md, rule 11; 2.5.0b105). Put back when it is over, as for a trip.
            wanted = vehicle.calendar_target
        by_day = False
        # The household's own target for the departure's day (2.5.2b37, a tester: Sunday 90 % in the week plan, the car's
        # limit 80 %; the car stopped at 80): raised as for a trip, and put back after the departure. Not a level
        # Insight works out itself (an Auto day when it steers): the car's limit stays its ceiling (rule 11).
        if (
            wanted is None
            and vehicle.trip_target_free
            and (day := vehicle.day_target) is not None
            and (not self.insight.steers(vehicle) or vehicle.day_fixed)
        ):
            wanted, by_day = day, True
        # A low-price step over the limit raises it the same way, and it is put back when the step is over: the limit
        # before is kept as for a trip, and is the car's own limit (its target) meanwhile (vehicle.car_limit).
        for_step = step is not None and (wanted is None or step > wanted)
        if for_step:
            wanted = step
        before = to_float(vehicle.settings.get(SET_TRIP_LIMIT_FROM))
        limit = vehicle.target_from_car
        vehicle.step_raised = for_step and before is not None
        sent = vehicle.limit_sent
        # Changed in the car's app since EV Planner raised it (the car showed what was sent, and now shows something
        # else): the newest counts (rule 22; 2.5.2b37). It is not raised again, nor set back over, for that raise.
        in_app = (
            before is not None
            and sent is not None
            and vehicle.limit_sent_at is None
            and limit is not None
            and abs(limit - sent) > 0.5
        )
        source = "low_price" if for_step else "day" if by_day else "trip" if wanted is not None else None
        # The departure the raise is for: the trip's (or calendar's), the day's; a step has none.
        trip_at = trip.get("at") if trip is not None and source == "trip" else None
        target_at = (
            trip_at if isinstance(trip_at, datetime) else vehicle.deadline if source in ("trip", "day") else None
        )
        raised = vehicle.settings.get(SET_DAY_LIMIT_FOR)
        # (A raise from before 2.5.2b37 has no record: taken to be the one it would be now.)
        raised_by = raised.get("by") if isinstance(raised, Mapping) else source
        raised_at = dt_util.parse_datetime(str(raised.get("at"))) if isinstance(raised, Mapping) else None
        ahead = raised_at is not None and now < raised_at
        # A trip's or a day's target is raised in the stay that ends with its departure, not in the one before it
        # (2.5.2b39, the twin of a tester's household: Tuesday's departure at 80 %, Wednesday's at 90 %; at 06.00 on
        # Tuesday, the car still plugged in from Monday evening, the limit went to 90 and the car drove all Tuesday with
        # 90 in its own limit). Plugged in since before the last departure, it is raised only when a charge for this one
        # starts (a plan's period, "Lad nu", a low battery or a low price; not a late charge for the last departure, nor
        # the charger kept on or warmth from it). Once raised it stays as before. Meanwhile the warning that the car
        # stops at its own limit is not given (vehicle.limit_pending): EV Planner raises it itself.
        vehicle.limit_pending = False
        if source in ("trip", "day") and before is None and wanted is not None:
            # (Both are kept over a restart: the second review of 2.5.2b39. Not known at all, the car plugged in when
            # EV Planner was first set up: raised as before.)
            stayed = (
                vehicle.last_deadline is not None
                and vehicle.connected_since is not None
                and vehicle.connected_since < vehicle.last_deadline
            )
            charge_for_it = fresh and (
                vehicle.decision.control == CONTROL_CHARGE and vehicle.decision.reason in FOR_THIS_DEPARTURE
            )
            if vehicle.connected is not True or (stayed and not charge_for_it):
                vehicle.limit_pending = limit is not None and self.car_target_value(vehicle, wanted) > limit + 0.5
                wanted, source, by_day, target_at = None, None, False, None
        if wanted is None and before is not None and raised_by == "day" and vehicle.deadline is None and ahead:
            # Raised for a day's target whose departure is still ahead, and the ready-by time is not known for a
            # moment (just after a restart, a sensor away): kept, not put back and raised again (2.5.2b37).
            return
        try:
            if in_app:
                over = (
                    wanted is None
                    or source != raised_by
                    or (raised_at is not None and target_at is not None and target_at != raised_at)
                    or (raised_at is not None and target_at is None and not ahead)
                )
                if over:
                    # That raise is over: the app's value stays, and the next raise starts from it.
                    vehicle.settings[SET_TRIP_LIMIT_FROM] = None
                    vehicle.settings[SET_DAY_LIMIT_FOR] = None
                    vehicle.step_raised = False
                    self.async_save()
                    in_app = False
                    before = None
                else:
                    return
            if (
                before is not None
                and wanted is not None
                and limit is not None
                and before + 0.5 < self.car_target_value(vehicle, wanted) <= limit + 0.5
            ):
                # Still raised, now for this departure (the next day above as well, or another source): the record
                # follows, so a change in the app is told from it (the independent review of 2.5.2b37).
                record = {"by": source, "at": target_at.isoformat() if target_at is not None else None}
                if record != raised:
                    vehicle.settings[SET_DAY_LIMIT_FOR] = record
                    self.async_save()
            if wanted is not None and limit is not None and self.car_target_value(vehicle, wanted) > limit + 0.5:
                sent = vehicle.limit_sent
                if (
                    sent is not None
                    and abs(sent - self.car_target_value(vehicle, wanted)) < 0.5
                    and vehicle.limit_sent_at is not None
                    and elapsed(now, vehicle.limit_sent_at) < timedelta(minutes=10)
                ):
                    return  # sent a moment ago, on its way to the car
                if before is None:
                    vehicle.settings[SET_TRIP_LIMIT_FROM] = limit
                vehicle.settings[SET_DAY_LIMIT_FOR] = {
                    "by": source,
                    "at": target_at.isoformat() if target_at is not None else None,
                }
                vehicle.step_raised = for_step
                await self._async_set_car_target(vehicle, wanted)
                self.events.add(
                    now,
                    "car_limit",
                    vehicle=vehicle.name,
                    limit=vehicle.target_from_car,
                    before=limit,
                    by="low_price" if for_step else "day" if by_day else "trip",
                )
                self.async_save()
            elif before is not None and (wanted is None or self.car_target_value(vehicle, wanted) <= before + 0.5):
                vehicle.settings[SET_TRIP_LIMIT_FROM] = None
                vehicle.settings[SET_DAY_LIMIT_FOR] = None
                vehicle.step_raised = False
                if limit is None or abs(limit - before) > 0.5:
                    await self._async_set_car_target(vehicle, before)
                    self.events.add(now, "car_limit", vehicle=vehicle.name, limit=before, by="trip_over")
                self.async_save()
        except HomeAssistantError as err:
            self.events.add(now, "car_limit", vehicle=vehicle.name, error=str(err))

    def _step_limit(self, vehicle: Vehicle) -> float | None:
        """The level a low-price step charges the car to now, for its own limit (rule 18; 2.5.0b110); None: none.

        Without Insight the car's own decision's step (already under a Fast target at its ready-by time). With the week
        plan steering, the highest level its low-price hours reach in this stay (also under Fast: rule 11).
        """
        if self.insight.steers(vehicle):
            car = (self.insight.week.get("cars") or {}).get(vehicle.vehicle_id) or {}
            return to_float(car.get("low_level"))
        if vehicle.decision.reason == REASON_LOW_PRICE and vehicle.low_step is not None:
            return vehicle.low_step[1]
        return None

    async def _async_set_car_target(self, vehicle: Vehicle, value: float) -> None:
        """Set the car's own charge limit, when it is a number entity."""
        entity_id = vehicle.target_entity
        if not entity_id or entity_id.split(".", 1)[0] not in ("number", "input_number"):
            return
        domain = entity_id.split(".", 1)[0]
        value = self.car_target_value(vehicle, value)
        vehicle.limit_before = vehicle.limit_seen
        vehicle.limit_sent, vehicle.limit_sent_at = value, dt_util.now()
        try:
            async with asyncio.timeout(COMMAND_TIMEOUT):
                await self.hass.services.async_call(
                    domain, "set_value", {"entity_id": entity_id, "value": value}, blocking=True
                )
        except Exception as err:  # a timeout, or whatever the car's integration raises
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="target_not_set",
                translation_placeholders={"entity_id": entity_id, "error": str(err) or type(err).__name__},
            ) from err
        vehicle.target_from_car = value

    def set_layout(self, layout: Any) -> None:
        """Keep where the household placed things in the house picture, for each house."""
        self.layout = clean_layouts(layout)
        self.async_save()
        self.async_update_listeners()

    def notifications_held(self, now: datetime | None = None) -> bool:
        """No notifications now: turned off, or in the quiet hours."""
        if not self.settings.get("notify_enabled", True):
            return True
        if not self.settings.get("quiet_enabled"):
            return False
        start = parse_hhmm(self.settings.get("quiet_from")) or time(22)
        end = parse_hhmm(self.settings.get("quiet_to")) or time(6)
        moment = (now or dt_util.now()).time()
        if start == end:
            return False
        return start <= moment < end if start < end else (moment >= start or moment < end)

    async def async_update_settings(self, changes: Mapping[str, Any]) -> None:
        self.events.add(dt_util.now(), "settings", changes=dict(changes))
        self.settings.update({key: value for key, value in changes.items() if key in SETTINGS_DEFAULTS})
        if "departures" in changes:
            self.settings["departures"] = household_departures(changes["departures"])
        for key in (SET_PAUSE_BY_CURRENT, SET_HOLD_UNKNOWN):
            if key in changes:
                raw = changes.get(key)
                self.settings[key] = sorted(
                    {str(item) for item in raw if str(item) in self.chargers}
                    if isinstance(raw, list | tuple)
                    else set()
                )
        if "places" in changes:
            self.settings["places"] = {
                str(site): {key: value for key, value in own.items() if key in PLACE_SETTINGS}
                for site, own in (changes.get("places") or {}).items()
                if isinstance(own, Mapping)
            }
        self.notifier.set_services(self.notify_services)
        if "price_add" in changes:
            self._slots_cache.clear()
        if changes.keys() & {"places", SET_HOLD_UNKNOWN, SET_RECOGNITION}:
            self.recognition.refresh_profile()
        if changes.keys() & {"places", "price_add", SET_PAUSE_BY_CURRENT, SET_HOLD_UNKNOWN, SET_RECOGNITION}:
            self.schedule_recalculate(force=True)
        await self.insight.async_settings_changed(changes, dt_util.now())
        self.async_save()
        self.async_update_listeners()

    # ------------------------------------------------------------------
    # Small text helpers for notifications (Danish or English)

    @property
    def _danish(self) -> bool:
        language = str(self.settings.get("language") or "auto")
        if language in ("da", "en"):
            return language == "da"
        return str(self.hass.config.language or "").lower().startswith("da")

    def _text(self, key: str, **values: Any) -> str:
        table = TEXT_DA if self._danish else TEXT_EN
        # An amount ending in «kr.» at the end of a sentence gets one full stop, not two.
        return table[key].format(**values).replace("..", ".")

    def _low_step_values(self, step: tuple[float, float, float] | None) -> dict[str, str]:
        """The price now, the step's price and its level, for "Lav pris: 0,72 kr. (grænse 0,75 kr.). Lader til 100 %" (rule 18).

        The price can be the limit itself (at or under), so it is not said to be "under" it (2.5.0b113).
        """
        if step is None:
            return {}
        return {"price": self._money(step[2]), "step": self._money(step[0]), "level": self._num(step[1], 0)}

    def _num(self, value: float | None, digits: int) -> str:
        if value is None:
            return "-"
        text = f"{value:.{digits}f}"
        return text.replace(".", ",") if self._danish else text

    def _money(self, value: float) -> str:
        amount = self._num(value, 2)
        return f"{amount} kr." if self.currency == "DKK" and self._danish else f"{amount} {self.currency}"

    def time_text(self, moment: datetime | None, now: datetime | None = None) -> str:
        """A time as the messages say it: ``kl. 07.00``, with its day when it is not within the coming day
        (``fre kl. 07.00``)."""
        if moment is None:
            return ""
        text = self._text("at_time", time=self._time(moment))
        if now is not None and moment - now > timedelta(hours=20):
            days = (
                ["man", "tir", "ons", "tor", "fre", "lør", "søn"]
                if self._danish
                else ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            )
            text = f"{days[dt_util.as_local(moment).weekday()]} {text}"
        return text

    def _time(self, moment: datetime | None) -> str:
        if moment is None:
            return "-"
        local = dt_util.as_local(moment)
        return local.strftime("%H.%M") if self._danish else local.strftime("%H:%M")

    def _day(self, moment: datetime, now: datetime) -> str:
        """``i nat``, ``i morgen`` or nothing (today), before a time."""
        local, today = dt_util.as_local(moment), dt_util.as_local(now)
        days = (local.date() - today.date()).days
        if days <= 0:
            return ""
        if days == 1 and local.hour < 6 and today.hour >= 12:
            return "i nat " if self._danish else "tonight "
        if days == 1:
            return "i morgen " if self._danish else "tomorrow "
        return f"{local.day}/{local.month} " if self._danish else f"{local.month}/{local.day} "

    def _window(self, start: datetime | None, end: datetime | None) -> str:
        if start is None or end is None:
            return "-"
        return f"{self._day(start, dt_util.now())}{self._time(start)}-{self._time(end)}"

    def _plan_windows(self, plan: Any) -> str:
        """A plan's charging periods, e.g. ``i nat 04.00-04.41 og i morgen 12.00-14.00``."""
        segments = list(plan.segments)
        if not segments:
            return "-"
        now = dt_util.now()
        parts: list[str] = []
        last_day: str | None = None
        for segment in segments[:3]:
            day = self._day(segment["start"], now)
            parts.append(f"{day if day != last_day else ''}{self._time(segment['start'])}-{self._time(segment['end'])}")
            last_day = day
        if len(segments) > 3:
            parts[-1] = f"{parts[-1]} …"
        joiner = " og " if self._danish else " and "
        return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + joiner + parts[-1]

    # ------------------------------------------------------------------
    # For the panel and entities

    async def _async_load_status_texts(self) -> None:
        prefix = f"component.{DOMAIN}.entity.sensor.status.state."
        for language in ("da", "en"):
            strings = await async_get_translations(self.hass, language, "entity", [DOMAIN])
            self._status_texts[language] = {
                key.removeprefix(prefix): value for key, value in strings.items() if key.startswith(prefix)
            }

    def status_text(self, status: str) -> str:
        """A car's status in words, in the language of the notifications."""
        return self._status_texts.get("da" if self._danish else "en", {}).get(status, status)

    def format_time(self, moment: datetime | None) -> str:
        return self._time(moment)

    def format_money(self, value: float) -> str:
        return self._money(value)

    def _note_wrong_charger(self, now: datetime) -> None:
        """A car with a charger chosen for it, plugged in at another charger at the same place (2.5.2b35,
        EVP-UXAM: a second charger came, and both cars were still set to the first). Only on clear evidence: the
        chosen charger says it has no car, and exactly one other charger there got a car within WRONG_CHARGER_WINDOW
        of the car's own report. Nothing is steered by it: "Test opsætning" and Forside offer "Find selv"."""
        for vehicle in self.vehicles.values():
            fixed = self.chargers.get(vehicle.fixed_charger or "")
            since = vehicle.connected_since
            if fixed is None or vehicle.connected is not True or since is None or fixed.connected is not False:
                continue
            site = self.pairing.site_of(fixed)
            others = [
                charger
                for charger in self.chargers.values()
                if charger is not fixed
                and self.pairing.site_of(charger) is site
                and charger.connected is True
                and charger.plugged_at is not None
                and abs(charger.plugged_at - since) <= WRONG_CHARGER_WINDOW
                and charger.occupant in (None, vehicle.vehicle_id)
                and not self._other_car_at(charger, vehicle)
            ]
            if len(others) != 1:
                continue
            other = others[0]
            if vehicle.wrong_charger is None or vehicle.wrong_charger[0] != other.charger_id:
                vehicle.wrong_charger = (other.charger_id, now)
                self.events.add(now, "wrong_charger", vehicle=vehicle.name, charger=fixed.name, other=other.name)
                self.async_update_listeners()

    def _other_car_at(self, charger: Charger, vehicle: Vehicle) -> bool:
        """Another car of the household that is plugged in has this charger (chosen for it, or found there)."""
        return any(
            other is not vehicle and other.connected is True and other.charger_id == charger.charger_id
            for other in self.vehicles.values()
        )

    def wrong_charger_now(self, vehicle: Vehicle, now: datetime) -> Charger | None:
        """The other charger the car is plugged in at, while that still holds (2.5.2b35): the car plugged in, the
        charger it is set to with no car and the other with one, for WRONG_CHARGER_SETTLE (a late charger has caught
        up by then), and no other car of the household there."""
        seen = vehicle.wrong_charger
        fixed = self.chargers.get(vehicle.fixed_charger or "")
        other = self.chargers.get(seen[0]) if seen else None
        if seen is None or fixed is None or other is None or now - seen[1] < WRONG_CHARGER_SETTLE:
            return None
        if vehicle.connected is not True or fixed.connected is not False or other.connected is not True:
            return None
        return None if self._other_car_at(other, vehicle) else other

    def connected_car(self, charger: Charger) -> str | None:
        """Who is at the charger, for its "Connected car" sensor (2.5.2b34): only shown, nothing steers by it.

        The same answer the plans use (the pairing, or the new recognition when it is on): the car's id,
        ``guest``, ``unknown_car`` when the charger has a car nobody knows, ``none`` when it has none, and
        None when the charger does not say.
        """
        who = self.pairing.occupant(charger)
        if who == OCCUPANT_GUEST or who in self.vehicles:
            return who
        if who is not None or charger.connected is True:
            return CONNECTED_UNKNOWN  # "let this one charge" (a car not of the household), or nobody knows which
        if charger.connected is False:
            return CONNECTED_NONE
        return None

    def car_charger(self, vehicle: Vehicle) -> tuple[str | None, str | None]:
        """At which of the household's chargers the car is, for its status (2.5.2b34): (charger id, name).

        ``other`` when the car is plugged in at a charger EV Planner does not know; (None, None) when at none.
        """
        for charger in self.chargers.values():
            if self.pairing.occupant(charger) == vehicle.vehicle_id:
                return charger.charger_id, charger.name
        if vehicle.elsewhere:
            return None, CONNECTED_OTHER
        return None, None

    def charger_control(self, charger_id: str) -> tuple[str, str | None]:
        """What a charger should do now, and for whom (``guest`` or the car's name)."""
        now = dt_util.now()
        if self.guest.charger_id == charger_id and (control := self.guest.charger_control(now)) != CONTROL_RELEASED:
            return control, "guest"
        for vehicle in self._vehicle_order(now):
            if vehicle.charger_id == charger_id and vehicle.decision.control != CONTROL_RELEASED:
                return vehicle.decision.control, vehicle.name
        return CONTROL_RELEASED, None

    def schedule_for(self, vehicle: Vehicle, now: datetime) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """``raw_two_days`` and ``charging_schedule`` like EV Smart Charging, for graphs."""
        visible = self.visible_slots(self.price_slots(now))
        raw = [{"start": slot.start.isoformat(), "end": slot.end.isoformat(), "value": slot.price} for slot in visible]
        segments = vehicle.plan.segments if vehicle.plan else []
        return raw, segments_to_schedule(segments, visible)


TEXT_EN: dict[str, str] = {
    "insight_title": "Tonight's charging",
    "insight_plug": "Plug in {car} tonight. {other} has enough for now.",
    "insight_plug_why": "Plug in {car} tonight: it has {soc} %, and a busy day can take {need} kWh. {other} has enough for now.",
    "insight_plug_both": "Both cars need the charger. Plug in {car} tonight, and charge {other} during the day.",
    "insight_plug_week": "Plug in {car} tonight: the week plan charges it to {target} % by {time}.",
    "at_time": "{time}",
    "insight_no_car": "No car needs the charger tonight: a cheaper time is likely.",
    "insight_ripe": "Insight has been right {rate} % of {days} days. Waiting for cheaper times could have saved about {saved} {currency}. You can let the plan follow it in the settings.",
    "pair_ask": "A car was plugged in to {charger}. Which one is it?",
    "pair_guest": "A guest",
    "pair_allow": "Allow this time",
    "hold_ask": "A car EV Planner does not know is at {charger}. It does not charge until you allow it.",
    "problem": "{name} should be charging, but it is not. Check the car and the charger.",
    "problem_pause": "{name} should be paused, but it is still charging. Check the car and the charger.",
    "outside_on": "Something else switches {name} on again after EV Planner paused it (twice in the last hour). An automation or the charger's own app? They take turns with the charger; turn the other one off.",
    "problem_resume": "{name} did not charge again after the pause. Some cars must be plugged in again.",
    "problem_resume_learned": "{name} did not charge again after the pause. Some cars must be plugged in again. "
    "From now on it charges in one go.",
    "reminder_cheapest": "Cheapest price: {price}/kWh ({when}).",
    "evening_title": "{name} tonight",
    "summary_evening_title": "Tonight",
    "insight_keep": "Keep {car}",
    "summary_fewer": "Fewer like this",
    "insight_swap": "I'll plug {car} in",
    "summary_morning_title": "Overnight",
    "summary_plug_tonight": "Remember to plug {name} in: it charges {when}",
    "evening_in": "{level} · plugged in",
    "evening_out": "{level} · not plugged in",
    "evening_low": " · should be plugged in tonight",
    "evening_guest": "Guest: charges at {charger} {start}-{end}",
    "evening_next": " · next charge {when}",
    "evening_none": " · no charge needed this week",
    "evening_full": " · full",
    "evening_plan": " · charges {window}, about {cost}",
    "evening_prices": " · waiting for tomorrow's prices",
    "evening_ready": " · ready at {time}",
    "evening_enough": " · enough for {time}",
    "digest_title": "EV Planner",
    "digest_intro": "While you slept:",
    "receipt": "Ready at {time}: {soc} % of {target} %, {energy} kWh for {cost}.",
    "receipt_none": "At {time}: {soc} %. Nothing charged \u2013 it had enough.",
    "outside_title": "{name} charged away",
    "guard_title": "The guard stopped {name}",
    "guard_phase": "Phase L{phase} was at {reading} A, over the {limit} A fuse (the house {house} A + the car {car} A). It starts again when there is room for the car.",
    "guard_plain": "The supply was at {reading} A, over the {limit} A fuse (the house {house} A + the car {car} A). It starts again when there is room for the car.",
    "outside": "+{energy} kWh ({start} \u2192 {end} %){place}. What did it cost? Write it here or in EV Planner.",
    "outside_reply": "Write the price",
    "outside_free": "Free",
    "outside_save": "Save",
    "outside_hint": "Amount in kr",
    "receipt_short": "Not quite ready at {time}: {soc} % of {target} % (planned {planned} %). {energy} kWh for {cost}.",
    "receipt_margin": "From now on it aims to be done {minutes} minutes earlier.",
    "short_warning": "{name} cannot reach {target} % by {time}: about {soc} %. Charge now, or set a later time.",
    "done": "Charged to {soc} %: {energy} kWh for {cost}.",
    "paused": "Paused at {soc} % of {target} %: {energy} kWh for {cost} so far.",
    "paused_until": "Paused at {soc} % of {target} %: {energy} kWh for {cost} so far. Charges on {window}.",
    "live_planned": "Charging to {target} %, ready by {deadline}",
    "live_low_soc": "Low battery: charging right away",
    "live_low_price": "Low price: {price} (limit {step}). Charging to {level} %",
    "live_charging": "Charging to {target} %",
    "reminder_title": "Plug in {name}",
    "reminder": "{name} is at {soc} % and not plugged in.",
    "reminder_plan": "{name} is at {soc} % and not plugged in. Charges {window}, about {cost}.",
    "action_charge_now": "Charge now",
    "action_follow": "Follow the plan",
    "plug_when": "{source} \u2013 {day}{time}",
    "plug_now": "Charging now.",
    "plug_full": "Has enough, no charge before then.",
    "plug_plan": "Charges {window}, about {cost}.",
    "plug_prices": "The plan is made when the prices come.",
    "src_calendar": "Calendar",
    "src_week": "Week plan",
    "dep_morning": "Morning",
    "dep_midday": "Midday",
    "dep_afternoon": "Afternoon",
    "dep_evening": "Evening",
    "dep_tomorrow_afternoon": "Tomorrow afternoon",
    "dep_weekend": "Weekend",
    "dep_holiday": "Holiday",
}
TEXT_DA: dict[str, str] = {
    "insight_title": "Aftenens ladning",
    "insight_plug": "Sæt {car} i laderen i aften. {other} har nok for nu.",
    "insight_plug_why": "Sæt {car} i laderen i aften: den har {soc} %, og en travl dag kan bruge {need} kWh. {other} har nok for nu.",
    "insight_plug_both": "Begge biler trænger til laderen. Sæt {car} i i aften, og lad {other} i dagtimerne.",
    "insight_plug_week": "Sæt {car} i laderen i aften: ugeplanen lader den til {target} % inden {time}.",
    "at_time": "kl. {time}",
    "insight_no_car": "Ingen bil behøver laderen i aften: et billigere tidspunkt er sandsynligt.",
    "insight_ripe": "Indsigt har ramt rigtigt {rate} % af {days} dage. At vente på billigere tidspunkter kunne have sparet ca. {saved} {currency}. Du kan lade planen følge den under indstillinger.",
    "pair_ask": "Der er sat en bil til {charger}. Hvilken er det?",
    "pair_guest": "En gæst",
    "pair_allow": "Tillad denne gang",
    "hold_ask": "En bil, EV Planner ikke kender, er sat i {charger}. Den lader ikke, før du tillader det.",
    "problem": "{name} skulle lade, men gør det ikke. Tjek bilen og laderen.",
    "problem_pause": "{name} skulle holde pause, men lader stadig. Tjek bilen og laderen.",
    "outside_on": "Noget andet tænder {name} igen, efter EV Planner har sat den på pause (to gange den sidste time). En automation eller laderens egen app? De skiftes til at styre laderen; slå den anden fra.",
    "problem_resume": "{name} startede ikke igen efter pausen. Nogle biler skal have stikket sat i igen.",
    "problem_resume_learned": "{name} startede ikke igen efter pausen. Nogle biler skal have stikket sat i igen. "
    "Fremover lader den i ét stræk.",
    "reminder_cheapest": "Billigste pris: {price}/kWh ({when}).",
    "evening_title": "{name} i aften",
    "summary_evening_title": "I aften",
    "insight_keep": "Behold {car}",
    "summary_fewer": "Færre af denne slags",
    "insight_swap": "Jeg sætter {car} i",
    "summary_morning_title": "I nat",
    "summary_plug_tonight": "Husk at sætte {name} i: den lader {when}",
    "evening_in": "{level} · sidder i",
    "evening_out": "{level} · ikke sat i",
    "evening_low": " · bør i laderen i aften",
    "evening_guest": "Gæst: lader i {charger} {start}-{end}",
    "evening_next": " · næste ladning {when}",
    "evening_none": " · skal ikke lade i ugen",
    "evening_full": " · fuld",
    "evening_plan": " · lader {window}, ca. {cost}",
    "evening_prices": " · venter på morgendagens priser",
    "evening_ready": " · klar kl. {time}",
    "evening_enough": " · nok til kl. {time}",
    "digest_title": "EV Planner",
    "digest_intro": "Mens du sov:",
    "receipt": "Klar kl. {time}: {soc} % af {target} %, {energy} kWh for {cost}.",
    "receipt_none": "Kl. {time}: {soc} %. Intet ladet \u2013 den havde nok.",
    "outside_title": "{name} har ladet ude",
    "guard_title": "Vagten stoppede {name}",
    "guard_phase": "Fase L{phase} var på {reading} A, over sikringens {limit} A (huset {house} A + bilen {car} A). Den starter igen, når der er plads til bilen.",
    "guard_plain": "Forsyningen var på {reading} A, over sikringens {limit} A (huset {house} A + bilen {car} A). Den starter igen, når der er plads til bilen.",
    "outside": "+{energy} kWh ({start} \u2192 {end} %){place}. Hvad kostede den? Skriv det her eller i EV Planner.",
    "outside_reply": "Skriv prisen",
    "outside_free": "Gratis",
    "outside_save": "Gem",
    "outside_hint": "Beløb i kr",
    "receipt_short": "Ikke helt klar kl. {time}: {soc} % af {target} % (planlagt {planned} %). {energy} kWh for {cost}.",
    "receipt_margin": "Fremover sigter den efter at være færdig {minutes} minutter før.",
    "short_warning": "{name} kan ikke nå {target} % til kl. {time}: ca. {soc} %. Lad nu, eller vælg et senere tidspunkt.",
    "done": "Ladet til {soc} %: {energy} kWh for {cost}.",
    "paused": "Pause ved {soc} % af {target} %: {energy} kWh for {cost} indtil nu.",
    "paused_until": "Pause ved {soc} % af {target} %: {energy} kWh for {cost} indtil nu. Lader videre {window}.",
    "live_planned": "Lader til {target} %, klar kl. {deadline}",
    "live_low_soc": "Lavt batteri: lader med det samme",
    "live_low_price": "Lav pris: {price} (grænse {step}). Lader til {level} %",
    "live_charging": "Lader til {target} %",
    "reminder_title": "Sæt {name} til",
    "reminder": "{name} er på {soc} % og ikke tilsluttet.",
    "reminder_plan": "{name} er på {soc} % og ikke tilsluttet. Lader {window}, ca. {cost}.",
    "action_charge_now": "Lad nu",
    "action_follow": "Følg planen",
    "plug_when": "{source} \u2013 {day}kl. {time}",
    "plug_now": "Lader nu.",
    "plug_full": "Har nok, lader ikke før.",
    "plug_plan": "Lader {window}, ca. {cost}.",
    "plug_prices": "Planen lægges, når priserne kommer.",
    "src_calendar": "Kalender",
    "src_week": "Ugeplan",
    "dep_morning": "Morgen",
    "dep_midday": "Middag",
    "dep_afternoon": "Eftermiddag",
    "dep_evening": "Aften",
    "dep_tomorrow_afternoon": "I morgen eftermiddag",
    "dep_weekend": "Weekend",
    "dep_holiday": "Ferie",
}
