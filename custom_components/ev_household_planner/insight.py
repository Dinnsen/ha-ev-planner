"""Insight: a log of the cars' days, their trips, the prices and the price forecasts.

Nothing here plans or controls: it only writes down what happened, so the cars' rhythm and the
forecast's errors can be learned from later. It is off until the household turns it on.

What is kept, and for how long:
- ``trips``: each trip with its times, places (zone names, never coordinates), distance and
  charge levels, for 90 days.
- ``days``: one line for each car and day (km, kWh used and charged, temperature, first
  departure), for two years. No places and no single trips.
- ``prices``: the price sensor's price for each hour, for two years; ``spot`` holds what was
  fetched for the time before, recalculated to the household's price.
- ``forecasts``: the price forecast as it looked each day, for half a year.

The first time it is turned on, it reads what Home Assistant already has: the cars' odometer,
battery, charged energy and temperature from the recorder's long-term statistics, and two years
of spot prices from Energi Data Service (when the price sensor says which price area it is in).
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import date, datetime, timedelta
import itertools
import logging
from math import floor
import re
from statistics import median
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util, location as loc_util

from .const import (
    ACTION_KEEP_NIGHT,
    ACTION_SWAP_NIGHT,
    AMOUNT_FILL,
    CONF_CURRENT_ENTITY,
    DOMAIN,
    ERROR_LIMIT_NOT_ABOVE_SOC,
    GUEST_POWER,
    MODE_OFF,
    MODE_PAUSE,
    SCHEDULE_DEFAULT,
    SCHEDULE_NONE,
    SET_AMOUNT,
    SET_DAY_OFF,
    SET_DAY_ONCE,
    SET_FULL_DAYS,
    SET_FULL_ENABLED,
    SET_FULL_LEVEL,
    SET_LOW_PRICE_ENABLED,
    SET_LOW_PRICE_LEVEL,
    SET_LOW_PRICE_SOC,
    SET_LOW_PRICE_STEPS,
    SET_MIN_SOC,
    SET_READY_BY,
    SET_SCHEDULE,
    SET_TARGET_SOC,
    SET_USE_READY_BY,
    SET_WEEK_PARITY,
    WEEKDAYS,
)
from .insight_model import (
    DEFAULT_ERROR,
    DEFAULT_STYLE,
    RIPE_DAYS,
    STEP_DAYS,
    STYLES,
    CarOutlook,
    back_home,
    backtest,
    calibrated,
    choose,
    corrected_price,
    day_row,
    efficiency,
    fitted_styles,
    forecast_made,
    forecast_quality,
    fresh_add,
    fresh_level,
    full_due_ahead,
    home_price,
    home_share,
    needs,
    night_price,
    quantile,
    score,
    tariff_tail,
)
from .planner import PlanError, PriceSlot
from .quarters import driven, lay_out, remaining
from .rules import VehiclePlan, low_price_steps, parse_hhmm
from .share import Sharer, plan_shared, ratio
from .stromligning import is_stromligning
from .supply import amps_for, cheap_hours
from .supply_control import PLAN_MARGIN
from .support import async_history
from .weekplan import (
    EPSILON,
    HOURS,
    PATTERN_ERROR,
    WHY_LOW,
    WHY_NEED,
    CarWeek,
    Hour,
    WeekCar,
    plan_week,
    replay,
    spans,
    stay_end,
    stretches,
    summary,
)

if TYPE_CHECKING:
    from .household import Household
    from .supply_control import SupplyControl
    from .vehicle import Vehicle

_LOGGER = logging.getLogger(__name__)

SET_INSIGHT = "insight"
# A message each evening about which car should have the charger, at this time.
SET_INSIGHT_NOTIFY = "insight_notify"
SET_INSIGHT_NOTIFY_AT = "insight_notify_at"
# The cars are not moved between these times: what is plugged in when the window opens has the night.
SET_INSIGHT_WINDOW = "insight_window"
SET_INSIGHT_FROM = "insight_from"
SET_INSIGHT_TO = "insight_to"
# The plan waits for a cheaper night when Insight expects one and the cars can do without.
SET_INSIGHT_USE = "insight_use"
# How careful: 0 (bold) to 10 (every night), see insight_model.STYLES.
SET_INSIGHT_STYLE = "insight_style"
SET_INSIGHT_NAMES = "insight_names"
INSIGHT_SETTINGS: dict[str, Any] = {
    SET_INSIGHT: False,
    SET_INSIGHT_NOTIFY: False,
    SET_INSIGHT_NOTIFY_AT: "19:30",
    SET_INSIGHT_WINDOW: False,
    SET_INSIGHT_FROM: "21:00",
    SET_INSIGHT_TO: "07:00",
    # The week plan steers the charging (on by default since 2.5.0b35).
    SET_INSIGHT_USE: True,
    SET_INSIGHT_STYLE: DEFAULT_STYLE,
    # The names the household gave the trips it makes often: {car: [{"km": how far, "name": its name}]}.
    SET_INSIGHT_NAMES: {},
}
LEDGER_KEEP = 180
INSIGHT_STORAGE_KEY = f"{DOMAIN}.{{entry_id}}.insight"
TRIPS_KEEP = timedelta(days=90)
LOOKAHEAD_DAYS = 6
PRICE_DAYS_SHOWN = 365
PRICE_HOURS_SHOWN = 24
DAYS_KEEP = 730
FORECASTS_KEEP = 180
# A forecast kept before 2.5.2b27 whose price sensor is not known (rule 19 D): kept, but learned from no more.
SOURCE_UNKNOWN = ""
SAVE_DELAY = 300.0
# A trip shorter than this, in a car with an odometer, is the position wandering, not a trip.
TRIP_MIN_KM = 0.5
TRIP_MIN_TIME = timedelta(minutes=5)
# Periods of one charge further apart than this are told as charges of their own (2.5.2b2; rule 5).
CHARGE_GAP = timedelta(hours=3)
# A car that says where it is only when it stands still: a new stop this far from the last, with the odometer
# moved, ends a trip there (a place without a name) and starts the next. Its start is put this fast before the stop.
PARK_MOVED_M = 300
PARK_SPEED_KMH = 40
# Further than a car drives in a minute: the odometer moved this much between two readings while away.
PARK_JUMP_KM = 3.0
# How far back Home Assistant's own history of where a car was is read, until its trips are enough.
HOME_HISTORY_DAYS = 10
# The hours a car is usually home: learned from the last eight weeks of trips, once there are enough.
HOME_DAYS = 56
HOME_MIN_DAYS = 14
HOME_MIN_TRIPS = 8
# One reading further than this from the last is a sensor that came back with something else.
ODOMETER_JUMP = 1500.0
ENERGY_JUMP = 200.0

SPOT_URL = "https://api.energidataservice.dk/dataset/{dataset}"
# Hourly spot prices until this day, quarter-hourly day-ahead prices from it.
SPOT_SPLIT = date(2025, 10, 1)
SPOT_CHUNK = timedelta(days=92)
SPOT_TIMEOUT = 60
SPOT_PAUSE = 3.0
SPOT_TRIES = 4
# Told to wait longer than this, the fetch stops and goes on from there an hour later.
SPOT_WAIT_MAX = 600.0
# The household's price over spot plus tariffs (VAT), when no day is known both ways.
DEFAULT_FACTOR = 1.25

# A week plan nothing has happened to is kept this long, not made again each hour (PLANREGLER.md, rule 6; 2.5.0b98).
WEEK_KEPT_HOURS = 6
OUTSIDE_WORDS = ("outside", "outdoor", "exterior", "ambient")
ODOMETER_WORDS = ("odometer", "mileage")
MISSING = (None, STATE_UNKNOWN, STATE_UNAVAILABLE, "")


def number(value: Any) -> float | None:
    """A state as a number, or None."""
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if result == result and abs(result) != float("inf") else None


def hourly(slots: Iterable[PriceSlot], day: date, *, forecast: bool = False) -> list[float | None]:
    """The price of each of a local day's 24 hours: the mean of the slots that start in it."""
    hours: list[list[float]] = [[] for _ in range(24)]
    for slot in slots:
        local = dt_util.as_local(slot.start)
        if local.date() == day and slot.forecast is forecast:
            hours[local.hour].append(slot.price)
    return [round(sum(values) / len(values), 4) if values else None for values in hours]


def days_from_statistics(
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    sources: Mapping[str, str | None],
    capacity: float | None,
) -> dict[str, dict[str, Any]]:
    """A car's days from hourly statistics: km and first departure, kWh charged and used, temperature."""

    def hours(kind: str, key: str) -> list[tuple[datetime, float]]:
        out = []
        for row in rows.get(sources.get(kind) or "", []):
            begin, value = row.get("start"), row.get(key)
            if begin is None or value is None:
                continue
            moment = dt_util.utc_from_timestamp(begin) if isinstance(begin, int | float) else begin
            out.append((dt_util.as_local(moment), float(value)))
        return sorted(out)

    days: dict[str, dict[str, Any]] = {}

    def line(moment: datetime) -> dict[str, Any]:
        return days.setdefault(moment.date().isoformat(), {})

    for moment, change in hours("odometer", "change"):
        if not 0 <= change < ODOMETER_JUMP:
            continue
        day = line(moment)
        day["km"] = round(day.get("km", 0.0) + change, 1)
        if change >= 1 and day.get("out") is None:
            day["out"] = float(moment.hour)
    for moment, change in hours("energy", "change"):
        if 0 < change < ENERGY_JUMP:
            day = line(moment)
            day["charged"] = round(day.get("charged", 0.0) + change, 2)
    temperatures: dict[str, list[float]] = {}
    for moment, mean in hours("temperature", "mean"):
        temperatures.setdefault(moment.date().isoformat(), []).append(mean)
    for key, values in temperatures.items():
        days.setdefault(key, {})["temp"] = round(sum(values) / len(values), 1)
    if capacity:
        levels = hours("soc", "mean")
        for (_before, earlier), (moment, later) in itertools.pairwise(levels):
            if earlier > later:
                day = line(moment)
                day["used"] = round(day.get("used", 0.0) + (earlier - later) / 100 * capacity, 2)
    return days


def spot_hours(records: Iterable[Mapping[str, Any]]) -> dict[str, list[float | None]]:
    """Spot prices (per MWh, hourly or by the quarter) as each local day's 24 hourly prices per kWh."""
    found: dict[str, list[list[float]]] = {}
    for record in records:
        stamp = str(record.get("HourDK") or record.get("TimeDK") or "")
        price = number(record.get("SpotPriceDKK", record.get("DayAheadPriceDKK")))
        if len(stamp) < 13 or price is None or not stamp[11:13].isdigit():
            continue
        found.setdefault(stamp[:10], [[] for _ in range(24)])[int(stamp[11:13]) % 24].append(price / 1000)
    return {
        day: [round(sum(values) / len(values), 4) if values else None for values in hours]
        for day, hours in found.items()
    }


def tariff_hours(attributes: Mapping[str, Any]) -> list[float]:
    """What the price sensor adds to the spot price in each hour of the day (Energi Data Service's tariffs)."""
    tariffs = attributes.get("tariffs")
    if not isinstance(tariffs, Mapping):
        return [0.0] * 24
    extra = tariffs.get("additional_tariffs")
    fixed = sum(number(value) or 0.0 for value in extra.values()) if isinstance(extra, Mapping) else 0.0
    by_hour = tariffs.get("tariffs")
    by_hour = by_hour if isinstance(by_hour, Mapping) else {}
    return [fixed + (number(by_hour.get(str(hour))) or 0.0) for hour in range(24)]


def price_factor(
    known: Mapping[str, list[float | None]], spot: Mapping[str, list[float | None]], tariffs: list[float]
) -> float:
    """How much the household's price is over spot plus tariffs, from the days known both ways."""
    ratios = [
        price / (raw + tariffs[hour])
        for day, prices in known.items()
        for hour, (price, raw) in enumerate(zip(prices, spot.get(day) or [], strict=False))
        if price is not None and raw is not None and raw + tariffs[hour] > 0.2
    ]
    factor = median(ratios) if len(ratios) >= 12 else DEFAULT_FACTOR
    return round(factor, 4) if 0.8 <= factor <= 2.0 else DEFAULT_FACTOR


class Insight:
    """The household's log of days, trips, prices and forecasts."""

    def __init__(self, household: Household) -> None:
        self.household = household
        self.hass: HomeAssistant = household.hass
        self._store: Store[dict[str, Any]] = Store(
            self.hass, 1, INSIGHT_STORAGE_KEY.format(entry_id=household.config_entry.entry_id)
        )
        self.data: dict[str, Any] = self._empty()
        self._sources: dict[str, tuple[Any, dict[str, str | None]]] = {}
        self._price_hour: tuple[date, int] | None = None
        # The forecast's quality and correction, worked out again when a forecast or a day's prices is added.
        self._quality: tuple[tuple[Any, ...], dict[str, Any]] | None = None
        self._tried: tuple[date, int] | None = None
        self._task: asyncio.Task[None] | None = None
        # What is expected tonight, for the panel: made each hour and when the evening's message goes out.
        self.tonight: dict[str, Any] = {}
        # The careful steps fitted to the cars' own days, made again each day.
        self._styles: tuple[date | None, list[dict[str, Any]]] = (None, list(STYLES))
        # How often each level held lately, per car, worked out once a day (2.5.0b93).
        self._held: dict[str, tuple[date, list[dict[str, float]], int]] = {}
        # The week plan, for the screens and the cars' targets; made each hour and when a car comes or goes.
        self.week: dict[str, Any] = {}
        self._rhythm: tuple[date | None, list[list[float | None]]] = (None, [[None] * 24 for _ in range(7)])
        self._fresh: tuple[Any, tuple[date, tuple[float, float, float]] | None] | None = None
        self._seen: tuple[Any, ...] | None = None
        # Rule 15 (2.5.0b98): the plan the cars charge on while a new one is made, and the cars whose own choice
        # made it (their period under way is kept only when the choice was not about the stay it is for).
        self._before: dict[str, Any] = {}
        self._ran_out: str | None = None
        self._free: set[str] = set()
        # The week plan played over the last 90 days at every step, for «Have enough for»: made once a day.
        self._runs: tuple[date | None, list[dict[str, Any]]] = (None, [])
        self._running = False
        # How often each car was home at each hour of each weekday, from Home Assistant's own history (about ten
        # days): used until the car's own trips tell it. Read once a day.
        self._home_hist: dict[str, list[list[float]]] = {}
        self._home_read: date | None = None

    @staticmethod
    def _empty() -> dict[str, Any]:
        return {
            "days": {},
            "trips": [],
            "prices": {},
            "spot": {},
            "forecasts": {},
            "spot_raw": {},
            "ledger": {},
            "done": {"cars": {}},
            "live": {},
            # What each car's stay charged on when the week plan was last made, for rule 15 over a restart (2.5.0b105).
            "running": {},
        }

    @property
    def enabled(self) -> bool:
        return bool(self.household.settings.get(SET_INSIGHT))

    def day_mean(self, key: str) -> float | None:
        """A day's mean price (YYYY-MM-DD), as the app's "price_days" has it: what a charge from before 2.5.2b13,
        without its own mean price, is counted against (the History's receipt; 2.5.2b41)."""
        prices = {**self.data["spot"], **self.data["prices"]}
        if key not in prices or key not in sorted(prices)[-PRICE_DAYS_SHOWN:]:
            return None
        known = [price for price in prices[key] if price is not None]
        return round(sum(known) / len(known), 4) if known else None

    async def async_load(self) -> None:
        try:
            stored = await self._store.async_load()
        except Exception:  # a damaged file must not stop the household
            stored = None
        if isinstance(stored, dict):
            for key, empty in self._empty().items():
                value = stored.get(key)
                self.data[key] = value if isinstance(value, type(empty)) else empty
            self.data["done"].setdefault("cars", {})
        self._tag_forecasts()

    def _tag_forecasts(self) -> None:
        """A forecast kept before 2.5.2b27 says no source: the price sensor's now, as it was made by that one.

        Not with Strømligning's sensor (rule 19 D): its forecast came in 2.5.2b3 (6/12), so a household on it may have
        had another sensor before (7/12: Energi Data Service's correction of +1 kr. at night was laid on Strømligning's
        forecast, which was near the price). Its own forecasts are a week old at most: kept, but learned from no more.
        """
        source = SOURCE_UNKNOWN if is_stromligning(self.hass, self.forecast_source) else self.forecast_source
        for forecast in self.data["forecasts"].values():
            if isinstance(forecast, dict) and "source" not in forecast:
                forecast["source"] = source

    @property
    def forecast_source(self) -> str:
        """The price sensor the forecast comes from: the household's (rule 19 D; 2.5.2b27)."""
        return self.household.price_entity

    def kept_forecasts(self) -> dict[str, Any]:
        """The kept forecasts of the price sensor the household has now (rule 19 D; 2.5.2b27).

        Another sensor's forecast missed by other amounts (Energi Data Service's 1 kr. too low at night, Strømligning's
        near the price): learned together, the correction fits neither. They are kept, and count again if the household
        goes back to that sensor.
        """
        source = self.forecast_source
        return {
            key: forecast
            for key, forecast in self.data["forecasts"].items()
            if isinstance(forecast, Mapping) and forecast.get("source") == source
        }

    async def async_save(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None
        await self._store.async_save(self.data)

    async def async_remove(self) -> None:
        await self._store.async_remove()

    def _changed(self) -> None:
        self._store.async_delay_save(lambda: self.data, SAVE_DELAY)

    # ------------------------------------------------------------------
    # What each car has to read from

    def km(self, vehicle_id: str, today: date) -> tuple[dict[str, float], dict[str, float]]:
        """How far the car drove: each month's km, and each day's of the last 62 days (the History; 2.5.2b8)."""
        months: dict[str, float] = {}
        days: dict[str, float] = {}
        since = (today - timedelta(days=62)).isoformat()
        for day, line in (self.data.get("days", {}).get(vehicle_id) or {}).items():
            km = line.get("km") if isinstance(line, Mapping) else None
            if not isinstance(km, int | float) or km <= 0:
                continue
            months[day[:7]] = round(months.get(day[:7], 0.0) + float(km), 1)
            if day >= since:
                days[day] = round(float(km), 1)
        return months, days

    def place_now(self, vehicle: Vehicle) -> str | None:
        """Where the car stands now, when its tracker is in a zone away from home: the zone's name."""
        tracker = self.sources(vehicle).get("tracker")
        state = self.hass.states.get(tracker) if tracker else None
        if state is None or state.state in MISSING or state.state in ("home", "not_home"):
            return None
        return str(state.state)

    def sources(self, vehicle: Vehicle) -> dict[str, str | None]:
        """The car's sensors for the log, found on the device its battery sensor belongs to."""
        key = (vehicle.soc_entity, vehicle.home_entity)
        cached = self._sources.get(vehicle.vehicle_id)
        if cached is not None and cached[0] == key:
            return cached[1]
        found: dict[str, str | None] = {
            "soc": vehicle.soc_entity,
            "odometer": None,
            "tracker": None,
            "temperature": None,
            "energy": None,
        }
        registry = er.async_get(self.hass)
        entry = registry.async_get(vehicle.soc_entity) if vehicle.soc_entity else None
        entities = (
            sorted(
                (item for item in er.async_entries_for_device(registry, entry.device_id) if not item.disabled),
                key=lambda item: item.entity_id,
            )
            if entry is not None and entry.device_id
            else []
        )
        for item in entities:
            entity, domain = item.entity_id, item.domain
            kind = item.device_class or item.original_device_class
            state_class = (item.capabilities or {}).get("state_class")
            counting = state_class in ("total", "total_increasing")
            if domain == "device_tracker":
                if found["tracker"] is None or "location" in entity:
                    found["tracker"] = entity
            elif domain != "sensor":
                continue
            elif kind == "distance" and counting:
                if found["odometer"] is None or any(word in entity for word in ODOMETER_WORDS):
                    found["odometer"] = entity
            elif kind == "temperature" and any(word in entity for word in OUTSIDE_WORDS):
                found["temperature"] = found["temperature"] or entity
            elif kind == "energy" and counting and "charg" in entity:
                found["energy"] = found["energy"] or entity
        if vehicle.home_entity and vehicle.home_entity.startswith("device_tracker."):
            found["tracker"] = vehicle.home_entity
        self._sources[vehicle.vehicle_id] = (key, found)
        return found

    def _read(self, entity: str | None) -> float | None:
        state = self.hass.states.get(entity) if entity else None
        return None if state is None else number(state.state)

    def _spot(self, tracker: str | None) -> list[float] | None:
        """Where the tracker says the car is (latitude, longitude), when it says so."""
        state = self.hass.states.get(tracker) if tracker else None
        if state is None or state.state in MISSING:
            return None
        lat, lon = state.attributes.get("latitude"), state.attributes.get("longitude")
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            return None
        return [float(lat), float(lon)]

    @staticmethod
    def _stopped_elsewhere(
        trip: dict[str, Any], last: list[float] | None, spot: list[float] | None, odometer: float | None
    ) -> bool:
        """A car that tells where it is only when it stops: a new stop away from the last, and the odometer moved."""
        if not trip.get("parked") or last is None or spot is None or odometer is None or trip.get("odo") is None:
            return False
        if odometer - trip["odo"] < TRIP_MIN_KM:
            return False
        return (loc_util.distance(last[0], last[1], spot[0], spot[1]) or 0) >= PARK_MOVED_M

    def _place(self, vehicle: Vehicle, tracker: str | None, last: str | None) -> str | None:
        """Where the car stands (a zone's name), or None on the road. An unknown position is the last one."""
        if tracker is not None:
            state = self.hass.states.get(tracker)
            if state is None or state.state in MISSING:
                return last
            return None if state.state == "not_home" else state.state
        if vehicle.home_entity is None or vehicle.home is None:
            return "home" if vehicle.home_entity is None else last
        return "home" if vehicle.home else None

    # ------------------------------------------------------------------
    # Every minute

    async def async_settings_changed(self, changes: Mapping[str, Any], now: datetime) -> None:
        """A new choice of how careful, or of letting the week plan steer: followed at once."""
        if self.enabled and SET_INSIGHT_STYLE in changes:
            await self._async_decide(now, again=True)
            self._changed()
        elif self.enabled and changes.keys() & {SET_INSIGHT_USE, SET_INSIGHT_WINDOW, SET_INSIGHT_FROM, SET_INSIGHT_TO}:
            await self._async_hold(now)
        elif not self.enabled and SET_INSIGHT in changes:
            # Insight turned off: nothing is steered by the week plan any more.
            self.week = {}
            for vehicle in self.household.vehicles.values():
                vehicle.week_target = vehicle.week_deadline = None
            await self.household.async_recalculate()

    async def async_week(self, now: datetime, vehicle_id: str | None = None) -> None:
        """A car's own choices changed: the week plan again."""
        self._free = {vehicle_id} if vehicle_id else set()
        try:
            await self._async_hold(now)
        finally:
            self._free = set()

    async def async_start(self, now: datetime) -> None:
        """Started (or reloaded): the week plan before the first command, with the cars' hours at home read first.

        Without them the plan goes by the night's hours for a minute, and can hand a car another target.
        """
        try:
            await self._async_home_history(now)
        except Exception:  # the recorder may not be ready: the next hour reads it
            _LOGGER.debug("The cars' hours at home could not be read at start", exc_info=True)
            self._home_read = None
        try:
            # Tonight's groups first, then the week plan: made before them, the plan had no evening question in it,
            # and after a start between 19.30 and 21 it was never asked (rule 7: "eller EV Planner er startet igen").
            await self._async_decide(now)
        except Exception:  # the week plan must never stop the charging
            _LOGGER.exception("Tonight could not be looked at when EV Planner started")
            await self._async_hold(now)

    async def async_tick(self, now: datetime) -> None:
        """Write down where the cars are and what they have used, and now and then the prices."""
        if not self.enabled:
            return
        try:
            for vehicle in self.household.vehicles.values():
                self._sample(vehicle, now)
            local = dt_util.as_local(now)
            # A car that comes home, leaves or is plugged in: the week plan again (and each hour).
            seen = tuple((v.vehicle_id, v.home, v.connected) for v in self.household.vehicles.values())
            moved = self._seen is not None and seen != self._seen
            self._seen = seen
            if self._price_hour != (local.date(), local.hour):
                self._price_hour = (local.date(), local.hour)
                self._prices(now)
                self._prune(now)
                await self._async_home_history(now)
                # Not a new week plan each hour: only when something has happened (rule 6; 2.5.0b98).
                # A car that moved in the same minute makes a new plan all the same (2.5.0b104).
                await self._async_decide(now, hourly=not moved)
                await self._async_runs(now)
                await self._async_ask_late(now)
                self._changed()
            elif self._minute(SET_INSIGHT_NOTIFY_AT, "19:30") == (local.hour, local.minute):
                await self._async_decide(now, tell=True)
            elif moved:
                await self._async_hold(now)
                await self._async_ask_late(now)
            if self._task is None and self._tried != (local.date(), local.hour) and self._wants_backfill():
                self._tried = (local.date(), local.hour)
                task = self.household.config_entry.async_create_background_task(
                    self.hass, self._async_backfill(now), f"{DOMAIN} insight backfill"
                )
                # A task that had nothing to wait for is done already.
                self._task = None if task.done() else task
        except Exception:  # the log is a bonus: it never stops the planning
            _LOGGER.exception("Insight could not write its log")

    def _sample(self, vehicle: Vehicle, now: datetime) -> None:
        sources = self.sources(vehicle)
        live: dict[str, Any] = self.data["live"].setdefault(vehicle.vehicle_id, {})
        day = dt_util.as_local(now).date().isoformat()
        if live.get("day") != day:
            self._close_day(vehicle.vehicle_id, live)
            live.update(day=day, km=0.0, used=0.0, charged=0.0, temp_sum=0.0, temp_n=0, out=None, seen=False)

        odometer = self._read(sources["odometer"])
        before = live.get("odo")
        if odometer is not None:
            if before is not None and 0 < odometer - before < ODOMETER_JUMP:
                live["km"] += odometer - before
            live["odo"] = odometer
            live["seen"] = True

        soc = vehicle.soc if vehicle.has_soc_sensor else None
        soc_before = live.get("soc")
        if soc is not None:
            if soc_before is not None and soc < soc_before and not self.household.is_charging(vehicle):
                live["used"] += (soc_before - soc) / 100 * vehicle.capacity
            live["soc"] = soc
            live["seen"] = True

        energy = self._read(sources["energy"])
        if energy is not None:
            if (last := live.get("energy")) is not None and 0 < energy - last < ENERGY_JUMP:
                live["charged"] += energy - last
            live["energy"] = energy

        temperature = self._read(sources["temperature"])
        if temperature is None:
            temperature = self.household.supply.temperature_now()
        if temperature is not None:
            live["temp_sum"] += temperature
            live["temp_n"] += 1

        spot = self._spot(sources["tracker"])
        if "place" not in live:
            live["place"] = self._place(vehicle, sources["tracker"], "home")
            live["spot"] = spot
            return
        was = live["place"]
        place = self._place(vehicle, sources["tracker"], was)
        last_spot, live["spot"] = live.get("spot"), spot or live.get("spot")
        if place == was:
            if (
                place is None
                and (trip := live.get("trip")) is not None
                and self._stopped_elsewhere(trip, last_spot, spot, odometer)
            ):
                # Stood somewhere without a name, and now somewhere else: one trip ends there, the next starts.
                self._end_trip(vehicle, trip, "not_home", now, odometer, soc)
                live["trip"] = {
                    "start": now.isoformat(),
                    "from": "not_home",
                    "odo": odometer,
                    "soc": soc,
                    "temp": temperature,
                    "parked": True,
                }
                self._changed()
            return
        live["place"] = place
        if was is not None and live.get("trip") is None:
            live["trip"] = {
                "start": now.isoformat(),
                "from": was,
                "odo": before if before is not None else odometer,
                "soc": soc_before if soc_before is not None else soc,
                "temp": temperature,
            }
            if live.get("out") is None:
                local = dt_util.as_local(now)
                live["out"] = round(local.hour + local.minute / 60, 2)
            jumped = odometer is not None and before is not None and odometer - before >= PARK_JUMP_KM
            if place is None and spot is not None and jumped:
                # Gone, and already far on in one minute: the car only told where it is once it stopped there.
                trip = live["trip"]
                trip["parked"] = True
                self._end_trip(vehicle, trip, "not_home", now, odometer, soc)
                live["trip"] = {
                    "start": now.isoformat(),
                    "from": "not_home",
                    "odo": odometer,
                    "soc": soc,
                    "temp": temperature,
                    "parked": True,
                }
        if place is not None and (trip := live.get("trip")) is not None:
            live["trip"] = None
            self._end_trip(vehicle, trip, place, now, odometer, soc)
        self._changed()

    def _end_trip(
        self,
        vehicle: Vehicle,
        trip: dict[str, Any],
        place: str,
        now: datetime,
        odometer: float | None,
        soc: float | None,
    ) -> None:
        start = dt_util.parse_datetime(str(trip.get("start"))) or now
        km = odometer - trip["odo"] if odometer is not None and trip.get("odo") is not None else None
        if trip.get("parked") and km is not None:
            # A car that only tells where it stopped: it left about as long before this stop as the drive took,
            # and not before it got to the stop it left from.
            guess = now - timedelta(hours=km / PARK_SPEED_KMH)
            start = max(start, guess) if trip.get("from") == "not_home" else guess
        soc_start = trip.get("soc")
        drop = soc_start - soc if soc is not None and soc_start is not None else None
        if km is not None and km < TRIP_MIN_KM:
            return
        if km is None and (drop is None or drop < 1) and now - start < TRIP_MIN_TIME:
            return
        self.data["trips"].append(
            {
                "vehicle": vehicle.vehicle_id,
                "start": start.isoformat(),
                "end": now.isoformat(),
                "from": trip.get("from"),
                "to": place,
                "km": None if km is None else round(km, 1),
                "soc_start": soc_start,
                "soc_end": soc,
                "kwh": None if drop is None or drop <= 0 else round(drop / 100 * vehicle.capacity, 2),
                "temp": trip.get("temp"),
            }
        )

    def _close_day(self, vehicle_id: str, live: dict[str, Any]) -> None:
        """Yesterday's line for a car, when anything was read from it."""
        day = live.get("day")
        if not day or not live.get("seen"):
            return
        count = live.get("temp_n") or 0
        self.data["days"].setdefault(vehicle_id, {})[day] = {
            "km": round(live.get("km") or 0.0, 1) if live.get("odo") is not None else None,
            "used": round(live.get("used") or 0.0, 2),
            "charged": round(live.get("charged") or 0.0, 2) if live.get("energy") is not None else None,
            "temp": round(live["temp_sum"] / count, 1) if count else None,
            "out": live.get("out"),
        }
        vehicle = self.household.vehicles.get(vehicle_id)
        try:
            if vehicle is not None and date.fromisoformat(day) in self._off(vehicle, date.fromisoformat(day), 1):
                # "Ingen afgang": a day the car stood still on does not teach that it never drives (rule 16).
                self.data["days"][vehicle_id][day]["off"] = True
        except ValueError:
            pass

    def _prices(self, now: datetime) -> None:
        """Keep the published prices of today and tomorrow, and today's forecast once it reaches past them."""
        # Without the tail of the tariffs alone (rule 19c): it is no forecast, and would teach the correction wrong.
        slots = self.market(self.household.price_slots(now, week=True))
        today = dt_util.as_local(now).date()
        tomorrow = today + timedelta(days=1)
        for day in (today, tomorrow):
            prices = hourly(slots, day)
            if sum(price is not None for price in prices) >= 23:
                self.data["prices"][day.isoformat()] = prices
        ahead = sorted((slot for slot in slots if slot.forecast and slot.start > now), key=lambda slot: slot.start)
        key = today.isoformat()
        ready = tomorrow.isoformat() in self.data["prices"] or dt_util.as_local(now).hour >= 18
        # The morning's forecast too, before tomorrow's prices come (2.5.2b1): what the planning goes by until then,
        # and the only one that says something a single day ahead.
        early = 9 <= dt_util.as_local(now).hour < 12 and tomorrow.isoformat() not in self.data["prices"]
        if early:
            key = f"{key}e"
        source = self.forecast_source
        # Each with the price sensor it came from (rule 19 D); one from another sensor the same day is made again.
        kept = self.data["forecasts"].get(key)
        if not ahead or (isinstance(kept, Mapping) and kept.get("source") == source) or not (ready or early):
            return
        first = dt_util.as_local(ahead[0].start).replace(minute=0, second=0, microsecond=0)
        hours: dict[int, list[float]] = {}
        for slot in ahead:
            hours.setdefault(int((dt_util.as_local(slot.start) - first).total_seconds() // 3600), []).append(slot.price)
        self.data["forecasts"][key] = {
            "made": today.isoformat(),
            "source": source,
            "at": now.isoformat(),
            "start": first.isoformat(),
            "prices": [
                round(sum(values) / len(values), 4) if (values := hours.get(index)) else None
                for index in range(max(hours) + 1)
            ],
        }

    def _prune(self, now: datetime) -> None:
        since = (now - TRIPS_KEEP).isoformat()
        self.data["trips"] = [trip for trip in self.data["trips"] if str(trip.get("end") or "") >= since]
        oldest = (dt_util.as_local(now).date() - timedelta(days=DAYS_KEEP)).isoformat()
        for key in ("prices", "spot"):
            self.data[key] = {day: value for day, value in self.data[key].items() if day >= oldest}
        known = set(self.household.vehicles)
        self.data["days"] = {
            vehicle_id: {day: value for day, value in days.items() if day >= oldest}
            for vehicle_id, days in self.data["days"].items()
            if vehicle_id in known
        }
        self.data["live"] = {key: value for key, value in self.data["live"].items() if key in known}
        first = (dt_util.as_local(now).date() - timedelta(days=FORECASTS_KEEP)).isoformat()
        self.data["forecasts"] = {day: value for day, value in self.data["forecasts"].items() if day >= first}
        oldest = (dt_util.as_local(now).date() - timedelta(days=LEDGER_KEEP)).isoformat()
        self.data["ledger"] = {day: value for day, value in self.data["ledger"].items() if day >= oldest}

    # ------------------------------------------------------------------
    # What is expected, and which car gets the charger tonight

    def _minute(self, key: str, default: str) -> tuple[int, int]:
        text = str(self.household.settings.get(key) or default)
        hour, _, minute = text.partition(":")
        try:
            return int(hour) % 24, int(minute or 0) % 60
        except ValueError:
            return self._minute("", default)

    @property
    def window(self) -> tuple[int, int]:
        """The night's hours: the window the cars are not moved in, else 21 to 07."""
        if not self.household.settings.get(SET_INSIGHT_WINDOW):
            return 21, 7
        return self._minute(SET_INSIGHT_FROM, "21:00")[0], self._minute(SET_INSIGHT_TO, "07:00")[0]

    def in_window(self, now: datetime) -> bool:
        start, end = self.window
        hour = dt_util.as_local(now).hour
        return start <= hour < end if start < end else hour >= start or hour < end

    def forecast_quality(self, now: datetime) -> dict[str, Any]:
        """How far the forecast has been off, before and after Insight's correction, and the correction now."""
        today = dt_util.as_local(now).date()
        # Only the price sensor's own forecasts (rule 19 D).
        forecasts, prices = self.kept_forecasts(), self.data["prices"]
        key = (
            today,
            self.forecast_source,
            len(forecasts),
            max(forecasts, default=""),
            len(prices),
            max(prices, default=""),
        )
        if self._quality is None or self._quality[0] != key:
            self._quality = (key, forecast_quality(forecasts, prices, today))
        return self._quality[1]

    def corrected(self, slots: Iterable[PriceSlot], now: datetime) -> list[PriceSlot]:
        """The prices with each forecast one corrected by what Insight has learned (PLANREGLER.md, rule 19).

        Rule 19 B (2.5.2b17): plus what the corrected forecast was off on the newest day it can be checked on.
        """
        slots = list(slots)
        if not self.enabled or not any(slot.forecast for slot in slots):
            return slots
        table = self.forecast_quality(now)["correction"]
        level = self.fresh(now)
        today = dt_util.as_local(now).date()
        # Its lead from the day the forecast in hand was made, as the correction was learned (rule 19; 12/12).
        made = forecast_made(self.kept_forecasts(), today)
        out = []
        for slot in slots:
            if slot.forecast:
                local = dt_util.as_local(slot.start)
                price = corrected_price(slot.price, (local.date() - made).days, local.hour, table)
                slot = PriceSlot(
                    slot.start, slot.end, round(price + fresh_add(level, local.date(), local.hour), 4), True
                )
            out.append(slot)
        return out

    def fresh(self, now: datetime) -> tuple[date, tuple[float, float, float]] | None:
        """The newest day with the morning's forecast and its published prices, and its miss (rule 19 B)."""
        forecasts, prices = self.kept_forecasts(), self.data["prices"]
        key = (self.forecast_source, len(forecasts), max(forecasts, default=""), len(prices), max(prices, default=""))
        if self._fresh is None or self._fresh[0] != key:
            self._fresh = (key, fresh_level(forecasts, prices, self.forecast_quality(now)["correction"]))
        return self._fresh[1]

    def market(self, slots: Iterable[PriceSlot]) -> list[PriceSlot]:
        """The prices without a forecast's tail of the tariffs alone (PLANREGLER.md, rule 19c; 2.5.2b17).

        Only with Insight: without it the forecast is Energi Data Service's, as it gives it (rule 0).
        """
        slots = list(slots)
        if not self.enabled:
            return slots
        hours: dict[datetime, list[float]] = {}
        for slot in slots:
            if slot.forecast:
                start = dt_util.as_local(slot.start).replace(minute=0, second=0, microsecond=0)
                hours.setdefault(start, []).append(slot.price)
        known = [slot.price for slot in slots if not slot.forecast]
        starts = sorted(hours)
        tail = tariff_tail(
            [sum(hours[start]) / len(hours[start]) for start in starts], sum(known) / len(known) if known else None
        )
        if tail >= len(starts):
            return slots
        cut = starts[tail]
        return [slot for slot in slots if not (slot.forecast and slot.start >= cut)]

    def _all_prices(self, now: datetime) -> dict[str, list[float | None]]:
        """Each day's hourly prices: the published ones, and the forecast (as corrected) for the days after."""
        slots = self.corrected(self.market(self.household.price_slots(now, week=True)), now)
        today = dt_util.as_local(now).date()
        out: dict[str, list[float | None]] = {}
        for ahead in range(LOOKAHEAD_DAYS):
            day = today + timedelta(days=ahead)
            known, guessed = hourly(slots, day), hourly(slots, day, forecast=True)
            out[day.isoformat()] = [a if a is not None else b for a, b in zip(known, guessed, strict=True)]
        return out

    def outlook(self, vehicle: Vehicle, now: datetime) -> CarOutlook | None:
        """A car's evening: what it has and what the coming days are expected to take."""
        soc = vehicle.current_soc
        if soc is None or not vehicle.capacity:
            return None
        days = self.data["days"].get(vehicle.vehicle_id) or {}
        base, slope = efficiency(days)
        style = self.style
        return CarOutlook(
            vehicle_id=vehicle.vehicle_id,
            soc_kwh=soc / 100 * vehicle.capacity,
            capacity=vehicle.capacity,
            target_kwh=vehicle.wanted_target / 100 * vehicle.capacity,
            history=needs(days, base, slope),
            today=dt_util.as_local(now).date(),
            level=style["level"],
            known_need=self._known_need(vehicle, now),
            reserve=style["reserve"],
            rest=style["rest"],
            parity=self.parity(vehicle.vehicle_id),
        )

    def parity(self, vehicle_id: str) -> bool:
        """Whether the car's even and odd weeks are learned apart ("Forskellige lige og ulige uger"; GitHub #48)."""
        vehicle = self.household.vehicles.get(vehicle_id)
        return bool(vehicle is not None and vehicle.settings.get(SET_WEEK_PARITY))

    def home_hours(self, vehicle_id: str, now: datetime, parity: bool | None = None) -> list[list[float]] | None:
        """How often the car is home at each hour of each weekday, from its trips; None while too few.

        With the car's even and odd weeks apart (``parity``, the car's setting by default): 14 rows, read with
        ``day_row``.
        """
        if parity is None:
            parity = self.parity(vehicle_id)
        today = dt_util.as_local(now).date()
        since = today - timedelta(days=HOME_DAYS)
        trips = self._trips_of(vehicle_id, since)
        if sum(origin == "home" for _, _, origin, _ in trips) < HOME_MIN_TRIPS:
            return self._home_hist.get(vehicle_id)
        first = max(since, trips[0][0].date())
        if (today - first).days < HOME_MIN_DAYS:
            return self._home_hist.get(vehicle_id)
        return home_share(trips, first, today - timedelta(days=1), parity=parity)

    def _trips_of(self, vehicle_id: str, since: date) -> list[tuple[datetime, datetime, str | None, str | None]]:
        """The car's trips since a day, in local time, oldest first."""
        trips = []
        for trip in self.data["trips"]:
            if trip.get("vehicle") != vehicle_id:
                continue
            try:
                start = dt_util.as_local(datetime.fromisoformat(str(trip["start"])))
                end = dt_util.as_local(datetime.fromisoformat(str(trip["end"])))
            except (KeyError, ValueError):
                continue
            if end.date() >= since:
                trips.append((start, end, trip.get("from"), trip.get("to")))
        trips.sort(key=lambda trip: trip[0])
        return trips

    def _back(self, vehicle: Vehicle, now: datetime) -> datetime | None:
        """When a car that is out now is usually home again, from its outings begun at the time it left."""
        state = self.hass.states.get(vehicle.home_entity) if vehicle.home_entity else None
        if state is None:
            return None
        left = dt_util.as_local(state.last_changed)
        today = dt_util.as_local(now).date()
        return back_home(self._trips_of(vehicle.vehicle_id, today - timedelta(days=HOME_DAYS)), left)

    async def _async_home_history(self, now: datetime) -> None:
        """Once a day: when each car was home, hour by hour, in Home Assistant's own history of its tracker."""
        today = dt_util.as_local(now).date()
        if self._home_read == today:
            return
        self._home_read = today
        start = dt_util.start_of_local_day(now) - timedelta(days=HOME_HISTORY_DAYS)
        end = dt_util.start_of_local_day(now)
        for vehicle in self.household.vehicles.values():
            tracker = self.sources(vehicle).get("tracker")
            if not tracker:
                continue
            rows = await async_history(self.hass, [tracker], start, end)
            if not isinstance(rows, dict) or not rows.get(tracker):
                continue
            share = share_from_states(
                [(dt_util.as_local(datetime.fromisoformat(at)), place) for at, place in rows[tracker]], start, end
            )
            if share is not None:
                self._home_hist[vehicle.vehicle_id] = share

    def _home_prices(self, car: CarOutlook, prices: dict[str, list[float | None]], now: datetime) -> None:
        """The car's prices by day as well as by night, at the hours it is usually home.

        From now to the morning, then each day from morning to morning; a car whose hours at home are
        not known yet goes by the night's prices.
        """
        share = self.home_hours(car.vehicle_id, now)
        if share is None:
            return
        local = dt_util.as_local(now)
        morning = local.replace(hour=self.window[1], minute=0, second=0, microsecond=0)
        if morning <= local:
            morning += timedelta(days=1)
        car.now_price = home_price(prices, local, morning, share)
        car.later = [
            home_price(prices, morning + timedelta(days=ahead), morning + timedelta(days=ahead + 1), share)
            for ahead in range(3)
        ]

    @property
    def style(self) -> dict[str, Any]:
        """How careful the household wants it (0 bold … 10 every night)."""
        value = number(self.household.settings.get(SET_INSIGHT_STYLE))
        index = int(value) if value is not None and 0 <= value < len(STYLES) else DEFAULT_STYLE
        return self.styles()[index]

    def styles(self) -> list[dict[str, Any]]:
        """The eleven steps: bold to careful fitted so each is about half a night a week more, then every night."""
        today = dt_util.now().date()
        if self._styles[0] != today:
            self._styles = (today, fitted_styles(self._style_cars(today)) or list(STYLES))
        return self._styles[1]

    def _style_cars(self, today: date) -> list[dict[str, Any]]:
        """The cars that share a charger (or the first two), with what each of their last 90 days took."""
        groups = [list(group.get("cars") or []) for group in self.tonight.get("groups") or []]
        ids = next((group for group in groups if len(group) > 1), groups[0] if groups else [])
        ids = ids or list(self.household.vehicles)[:2]
        start = today - timedelta(days=STEP_DAYS)
        cars = []
        for vid in ids:
            vehicle = self.household.vehicles.get(vid)
            days = self.data["days"].get(vid) or {}
            if vehicle is None or len(days) < RIPE_DAYS:
                continue
            used = [
                float((days.get((start + timedelta(days=day)).isoformat()) or {}).get("used") or 0.0)
                for day in range(STEP_DAYS)
            ]
            capacity = vehicle.capacity or 60.0
            target = min(100.0, max(10.0, vehicle.target or 80.0))
            cars.append({"used": used, "cap": capacity, "full": capacity * target / 100, "weekday": start.weekday()})
        return cars

    def _known_need(self, vehicle: Vehicle, now: datetime) -> float:
        """A ready-by time with its own target within a day and a half: the car must have that."""
        deadline = vehicle.deadline
        own = vehicle.calendar_target is not None or vehicle.trip is not None
        if own and deadline is not None and now < deadline <= now + timedelta(hours=36):
            return vehicle.wanted_target / 100 * vehicle.capacity
        return 0.0

    def groups(self) -> list[list[Vehicle]]:
        """The cars that share a charger; a car with its own charger is a group of one.

        Steered by the week plan, a car whose charger is found each time is with the charger it uses (30/12,
        2.5.2b44; rule 2): the one it is at, else the one it was found at the most. Before, it was planned as if it had
        a charger of its own, and its reminder took the cable from the car in that charger every evening."""
        shared: dict[str, list[Vehicle]] = {}
        steering = self.enabled and bool(self.household.settings.get(SET_INSIGHT_USE))
        for vehicle in self.household.vehicles.values():
            charger = vehicle.fixed_charger
            if charger is None and vehicle.finds_charger and steering:
                charger = vehicle.charger_id or self.household.usual_charger(vehicle)
            shared.setdefault(charger or f"own {vehicle.vehicle_id}", []).append(vehicle)
        return list(shared.values())

    async def _async_decide(
        self, now: datetime, *, tell: bool = False, again: bool = False, hourly: bool = False
    ) -> None:
        """Tonight's expectation: kept in the ledger from the evening on, and not changed in the window.

        ``again``: the household changed how careful it is, so tonight is looked at again even in the window.
        """
        local = dt_util.as_local(now)
        start, end = self.window
        evening = local.date() if local.hour >= end or start < end else local.date() - timedelta(days=1)
        key = evening.isoformat()
        locked = not again and self.in_window(now) and key in self.data["ledger"]
        if locked and not self.tonight:
            # Started again in the window: tonight is what was kept in the evening.
            self.tonight = self.data["ledger"][key]
        if not locked:
            prices = self._all_prices(now)
            tonight = night_price(prices, evening, start, end)
            later = [night_price(prices, evening + timedelta(days=ahead), start, end) for ahead in range(1, 4)]
            errors = self.forecast_quality(now)["errors"]
            entry: dict[str, Any] = {"at": now.isoformat(), "price": tonight, "cars": {}, "groups": []}
            for group in self.groups():
                cars = [car for vehicle in group if (car := self.outlook(vehicle, now)) is not None]
                for car in cars:
                    self._home_prices(car, prices, now)
                entry["cars"].update({car.vehicle_id: car.as_dict() for car in cars})
                entry["groups"].append(
                    {
                        "cars": [car.vehicle_id for car in cars],
                        **choose(cars, tonight, later, errors, every=self.style["every"]),
                    }
                )
            entry["wait"] = any(group["wait"] for group in entry["groups"])
            self.tonight = entry
            if local.hour >= 12 or key in self.data["ledger"]:
                self.data["ledger"][key] = entry
        if not hourly or self._due(now):
            await self._async_hold(now)
        if tell and self.household.settings.get(SET_INSIGHT_NOTIFY):
            await self._async_tell(now)
        elif tell and self.household.settings.get(SET_INSIGHT_USE):
            # The question about moving the cable at a shared charger is sent whenever the week plan steers, also with
            # the evening message off (the owner 29/12).
            await self._async_tell(now, swap_only=True)

    async def _async_hold(self, now: datetime) -> None:
        """The week plan, and its part for each car's stay handed on as a target and a time to be done by."""
        before = self.week
        if not before and self.household.settings.get(SET_INSIGHT_USE):
            # Started again in the middle of a charge: the plan the cars charged on, so the period under way runs to
            # its planned end (PLANREGLER.md, rule 15; 2.5.0b105).
            before = self._restored(now)
        self._before = before
        try:
            self.week = self.make_week(now)
            # The car whose own choice this was: its period under way is kept too, when the stay it is for still
            # has its departure and a target above the battery (rule 15).
            kept = {vid for vid in self._free if self._same_stay(self._before, self.week, vid)}
            if kept:
                self._free = self._free - kept
                self.week = self.make_week(now)
        except Exception:  # the week plan must never stop the charging
            _LOGGER.exception("The week plan could not be made")
            self.week = {}
        self._before = {}
        use = bool(self.household.settings.get(SET_INSIGHT_USE)) and bool(self.week)
        self._keep_running(now, use)
        changed = False
        for vehicle in self.household.vehicles.values():
            car = ((self.week.get("cars") or {}) if use else {}).get(vehicle.vehicle_id) or {}
            was = ((before.get("cars") or {}).get(vehicle.vehicle_id) or {}).get("laid") or {}
            if use and (car.get("laid") or {}).get("segments") != was.get("segments"):
                # The stay's periods moved (new prices, the other car): the car follows the new ones now (2.5.0b104).
                changed = True
            target = car.get("target") if car.get("steer") else None
            deadline = dt_util.parse_datetime(car["deadline"]) if target is not None and car.get("deadline") else None
            if vehicle.week_target != target or vehicle.week_deadline != deadline:
                vehicle.week_target, vehicle.week_deadline = target, deadline
                changed = True
                self.household.events.add(
                    now, "week_plan", vehicle=vehicle.name, target=target, deadline=car.get("deadline")
                )
        if changed:
            await self.household.async_recalculate()

    def _keep_running(self, now: datetime, use: bool) -> None:
        """Each car's stay as the week plan laid it out, kept with the log for a restart (rule 15; 2.5.0b105)."""
        cars = {
            vid: {"soc": car.get("soc"), "parts": car.get("parts"), "laid": car.get("laid")}
            for vid, car in ((self.week.get("cars") or {}) if use else {}).items()
            if car.get("parts")
        }
        running = {"at": now.isoformat(), "cars": cars} if cars else {}
        if running or self.data.get("running"):
            self.data["running"] = running
            self._changed()

    def _restored(self, now: datetime) -> dict[str, Any]:
        """The kept stays, as the plan the cars charge on; none when they are older than six hours (rule 15)."""
        running = self.data.get("running") or {}
        made = dt_util.parse_datetime(str(running.get("at"))) if running.get("at") else None
        cars = running.get("cars")
        if made is None or not isinstance(cars, dict) or not timedelta(0) <= now - made <= timedelta(hours=6):
            return {}
        return {"cars": {vid: car for vid, car in cars.items() if isinstance(car, dict)}}

    def _due(self, now: datetime) -> bool:
        """The hour has turned: is there a reason for a new week plan (PLANREGLER.md, rule 6; 2.5.0b98)?

        New prices, no plan yet, or a plan six hours old. A car that moves, a choice that is changed and a departure
        that has passed make their own.
        """
        made = dt_util.parse_datetime(str(self.week.get("at"))) if self.week.get("at") else None
        if made is None or now - made >= timedelta(hours=WEEK_KEPT_HOURS):
            return True
        hours, _day_of = self.week_hours(now)
        if self._known_to(hours) != self.week.get("known_to"):
            return True
        # The hour of a car with no cable in it has come: the plan is made again around it (rule 2; 2.5.0b101).
        start = dt_util.parse_datetime(str(self.week.get("start"))) if self.week.get("start") else None
        if start is None or not self.household.settings.get(SET_INSIGHT_USE):
            return False
        index = int((now - start).total_seconds() // 3600)
        for vid, car in (self.week.get("cars") or {}).items():
            vehicle = self.household.vehicles.get(vid)
            kwh = car.get("kwh") or []
            if vehicle is not None and vehicle.connected is False and 0 <= index < len(kwh) and kwh[index] > 0.05:
                return True
        return False

    @staticmethod
    def _known_to(hours: Sequence[Hour]) -> str | None:
        known = [hour.start for hour in hours if hour.kind == "known"]
        return max(known).isoformat() if known else None

    def _same_stay(self, before: Mapping[str, Any], after: Mapping[str, Any], vehicle_id: str) -> bool:
        old = (before.get("cars") or {}).get(vehicle_id) or {}
        new = (after.get("cars") or {}).get(vehicle_id) or {}
        vehicle = self.household.vehicles.get(vehicle_id)
        soc = vehicle.current_soc if vehicle is not None else None
        target = number(new.get("target"))
        return bool(
            old.get("deadline")
            and new.get("deadline") == old.get("deadline")
            and target is not None
            and (soc is None or target > soc + 0.5)
        )

    def _under_way(self, vehicle: Vehicle, now: datetime, hours: Sequence[Hour]) -> tuple[float, ...]:
        """A period under way (rule 15): what the plan the car charges on has left of it, hour by hour from now."""
        old = (self._before.get("cars") or {}).get(vehicle.vehicle_id) or {}
        soc, capacity, was = vehicle.current_soc, vehicle.capacity, number(old.get("soc"))
        if vehicle.charging is not True or vehicle.vehicle_id in self._free or not hours:
            return ()
        if soc is None or not capacity or was is None:
            return ()
        parts = [
            (moment, float(kwh))
            for start, kwh in old.get("parts") or []
            if (moment := dt_util.parse_datetime(str(start))) is not None and number(kwh)
        ]
        done = max(0.0, (soc - was) / 100 * capacity)
        out: list[float] = []
        expect = hours[0].start
        for start, kwh in remaining(parts, sum(kwh for _moment, kwh in parts) - done, now):
            if start != expect:
                break
            out.append(kwh)
            expect += timedelta(hours=1)
        return tuple(out)

    # ------------------------------------------------------------------
    # The week plan

    def rhythm(self) -> list[list[float | None]]:
        """The mean price of each hour of each weekday (Monday first), over the prices kept."""
        today = dt_util.now().date()
        if self._rhythm[0] == today:
            return self._rhythm[1]
        prices = {**self.data["spot"], **self.data["prices"]}
        sums = [[[0.0, 0] for _ in range(24)] for _ in range(7)]
        for key, hours in prices.items():
            try:
                weekday = date.fromisoformat(key).weekday()
            except ValueError:
                continue
            for hour, price in enumerate(hours[:24]):
                if price is not None:
                    sums[weekday][hour][0] += price
                    sums[weekday][hour][1] += 1
        out = [[round(total / count, 4) if count else None for total, count in row] for row in sums]
        self._rhythm = (today, out)
        return out

    def week_hours(self, now: datetime) -> tuple[list[Hour], list[int]]:
        """The coming week hour by hour: published prices, the forecast, then the usual price of that hour."""
        local = dt_util.as_local(now)
        first = local.replace(minute=0, second=0, microsecond=0)
        known: dict[datetime, list[float]] = {}
        guessed: dict[datetime, list[float]] = {}
        for slot in self.corrected(self.market(self.household.price_slots(now, week=True)), now):
            start = dt_util.as_local(slot.start).replace(minute=0, second=0, microsecond=0)
            (guessed if slot.forecast else known).setdefault(start, []).append(slot.price)
        errors = self.forecast_quality(now)["errors"] or list(DEFAULT_ERROR)
        rhythm = self.rhythm()
        # The usual prices are the years' level: lifted or lowered to this week's from the hours known now.
        ratios = []
        for start, values in known.items():
            usual = rhythm[start.weekday()][start.hour]
            if usual and usual > 0.05:
                ratios.append((sum(values) / len(values)) / usual)
        scale = median(ratios) if len(ratios) >= 6 else 1.0
        hours: list[Hour] = []
        day_of: list[int] = []
        for index in range(HOURS):
            # Counted in real hours (2.5.0b104): over a change of summer time an hour is not doubled or lost.
            start = dt_util.as_local(dt_util.as_utc(first) + timedelta(hours=index))
            share = 1.0 if index else max(0.05, 1 - (local - first).total_seconds() / 3600)
            ahead = (start.date() - local.date()).days
            if start in known:
                hour = Hour(start, round(sum(known[start]) / len(known[start]), 4), "known", 0.0, share)
            elif start in guessed:
                error = errors[min(max(ahead - 1, 0), len(errors) - 1)]
                hour = Hour(start, round(sum(guessed[start]) / len(guessed[start]), 4), "forecast", error, share)
            elif (usual := rhythm[start.weekday()][start.hour]) is not None:
                hour = Hour(start, round(usual * scale, 4), "pattern", PATTERN_ERROR, share)
            else:
                hour = Hour(start, None, "none", PATTERN_ERROR, share)
            hours.append(hour)
            day_of.append(ahead)
        return hours, day_of

    def _home(
        self,
        vehicle: Vehicle,
        hours: Sequence[Hour],
        now: datetime,
        sure: float,
        gone: list[bool] | None = None,
        off: Collection[date] = (),
    ) -> list[bool]:
        """Whether the car is expected home each hour: as it is now, then as it usually is on that weekday.

        Until its hours at home are learned, the night's hours count (as before the week plan).

        ``gone`` (filled in when given; 2.5.0b91, PLANREGLER.md rule 10): the hours the car is known to have left
        in, its departures: a ready-by time, or an hour it is away in at least as often as the household's level.
        An hour it is only sometimes away in is no departure. A car home now stays home until such an hour.
        """
        share = self.home_hours(vehicle.vehicle_id, now)
        start, end = self.window

        def usual(moment: datetime) -> bool:
            if share is None:
                hour = moment.hour
                return start <= hour < end if start < end else hour >= start or hour < end
            return day_row(share, moment)[moment.hour] >= sure - 1e-9

        def away(moment: datetime) -> bool:
            return share is not None and 1.0 - day_row(share, moment)[moment.hour] >= sure - 1e-9

        out = [usual(hour.start) for hour in hours]
        left = [away(hour.start) for hour in hours]
        # "Ingen afgang": no learned departure that day, the car is home (rule 16). Its own times and trips are below.
        for index, hour in enumerate(hours):
            if dt_util.as_local(hour.start).date() in off:
                out[index], left[index] = True, False
        # The household's own ready-by times are departures it knows of: the car is gone in that hour.
        usual_out = bool(left and left[0])
        # Steered, a time at 07.30 leaves in the hour after: home in its own hour (2.5.0b105, rule 9).
        steer = bool(self.household.settings.get(SET_INSIGHT_USE))
        own = set(self._ready_hours(vehicle, hours, now) if steer else self._ready_hours(vehicle, hours))
        for index in own:
            out[index] = False
            left[index] = True
        if gone is not None:
            gone[:] = left
            if gone:
                gone[0] = False
        if out:
            out[0] = bool(vehicle.home if vehicle.home_entity is not None else True)
            if not out[0] and gone is not None and steer:
                # Out now: it has left, and does not leave again "in the next hour" (2.5.0b104).
                gone[0] = True
            if out[0] and gone is not None:
                if usual_out and 0 not in own and steer:
                    # Home in hours it is usually out in: it has not left as usual, and it is not said to leave
                    # "in the next hour", hour after hour (rule 10; 2.5.0b101). 27/11 the Tesla stood at home with
                    # a departure at 10, 11, 12, 13 and 14, and took the charger each hour. Its own times and
                    # trips are still departures.
                    for index in range(1, len(out)):
                        if not left[index] or index in own:
                            break
                        gone[index] = False
                # Home now: it stays until it is known to leave, not only in the hours it is usually home in.
                for index in range(1, len(out)):
                    if gone[index]:
                        break
                    out[index] = True
            if not out[0]:
                # Out now: not home before it is usually back from an outing begun when it left, whatever the
                # weekday's pattern says (PLANREGLER.md, rule 8; 2.5.0b84).
                back = self._back(vehicle, now)
                for index, hour in enumerate(hours):
                    if back is None or hour.start + timedelta(minutes=30) >= back:
                        break
                    out[index] = False
        return out

    @staticmethod
    def _off(vehicle: Any, first: date, days: int) -> set[date]:
        """The days set to "Ingen afgang" among ``days`` from ``first``: a weekday, every week, or one date."""
        raw = vehicle.settings.get(SET_DAY_OFF)
        chosen = {str(item) for item in raw} if isinstance(raw, list | tuple) else set()
        once = vehicle.settings.get(SET_DAY_ONCE)
        dated = set(once) if isinstance(once, Mapping) else set()
        # A date with a choice of its own goes by the date alone: the weekday's "Ingen afgang" is not its.
        return {
            day
            for day in (first + timedelta(days=offset) for offset in range(days))
            if day.isoformat() in chosen or (WEEKDAYS[day.weekday()] in chosen and day.isoformat() not in dated)
        }

    @staticmethod
    def _left_today(need: list[float], live: Mapping[str, Any], today: date) -> list[float]:
        """Today's need, less what the car has driven today already (PLANREGLER.md, rule 9; 2.5.0b84)."""
        if not need or live.get("day") != today.isoformat():
            return need
        return [max(0.0, need[0] - (number(live.get("used")) or 0.0)), *need[1:]]

    @staticmethod
    def _ready_hours(vehicle: Vehicle, hours: Sequence[Hour], now: datetime | None = None) -> list[int]:
        """The hours of the week the car is to be ready by (its ready-by time and the week's own times)."""
        return list(Insight._ready_times(vehicle, hours, now))

    @staticmethod
    def _ready_times(vehicle: Vehicle, hours: Sequence[Hour], now: datetime | None = None) -> dict[int, datetime]:
        """The same, with the time itself: "07.30" is the departure, not the hour it falls in (2.5.0b84).

        ``now`` (given when Insight steers; 2.5.0b105, rules 9 and 16): a time still ahead in the hour that is now
        counts, a time at 07.30 leaves in the hour after (the car is home until then, its last hour cut at 07.30
        less the buffer), and a date's own choice is that date's only: a week ahead is the weekday's plain one.
        """
        settings = vehicle.settings
        if not settings.get(SET_USE_READY_BY, True):
            return {}
        default = parse_hhmm(settings.get(SET_READY_BY))
        days = getattr(vehicle, "week_days", None)
        raw = days(hours[0].start if hours else None)[0] if days else settings.get(SET_SCHEDULE)
        schedule: Mapping[str, Any] = raw if isinstance(raw, Mapping) else {}
        plain: Mapping[str, Any] = schedule
        if now is not None and days:
            weekly = days(hours[0].start if hours else None, dated=False)[0]
            plain = weekly if isinstance(weekly, Mapping) else {}
        out: dict[int, datetime] = {}

        def put(index: int, moment: datetime) -> None:
            if now is None:
                out[index] = moment
                return
            if moment <= now:
                return  # gone by
            leave = index if moment == hours[index].start else index + 1
            if leave < len(hours):
                out[leave] = moment

        for index, hour in enumerate(hours):
            if (index == 0 and now is None) or (index > 0 and hour.start.hour == hours[index - 1].start.hour):
                continue
            ahead = (hour.start.date() - hours[0].start.date()).days
            entry = (schedule if ahead < 7 else plain).get(WEEKDAYS[hour.start.weekday()], SCHEDULE_DEFAULT)
            if entry == SCHEDULE_NONE:
                continue
            moment = default if entry == SCHEDULE_DEFAULT else parse_hhmm(entry)
            if moment is not None and moment.hour == hour.start.hour:
                put(index, hour.start.replace(minute=moment.minute))
        # A trip (a preset) and a calendar's trip are departures in the week plan too (2.5.0b92, rule 1): it is the
        # one plan, for them as for the days.
        for leave, _target in Insight._trips(vehicle):
            found = next(
                (i for i, hour in enumerate(hours) if hour.start <= leave < hour.start + timedelta(hours=1)), None
            )
            if found is not None and (found > 0 or now is not None):
                put(found, leave)
        return out

    @staticmethod
    def _trips(vehicle: Any) -> list[tuple[datetime, float | None]]:
        """The car's own departures besides its days: a preset trip and a calendar's, with their own targets."""
        out: list[tuple[datetime, float | None]] = []
        trip = getattr(vehicle, "trip", None)
        if isinstance(trip, Mapping) and isinstance(trip.get("at"), datetime):
            out.append((dt_util.as_local(trip["at"]), number(trip.get("target"))))
        event = getattr(vehicle, "calendar_event", None)
        if isinstance(event, datetime):
            out.append((dt_util.as_local(event), number(getattr(vehicle, "calendar_target", None))))
        return out

    @staticmethod
    def _blocked(vehicle: Vehicle, hours: Sequence[Hour]) -> list[bool] | None:
        """The hours before the car's earliest start (from it to its ready-by time it may charge)."""
        first = vehicle.earliest_start
        if first is None:
            return None
        last = vehicle.ready_by.hour if vehicle.ready_by is not None else 7
        start = first.hour

        def allowed(hour: int) -> bool:
            return start <= hour < last if start < last else hour >= start or hour < last

        return [not allowed(hour.start.hour) for hour in hours]

    @staticmethod
    def _ceiling(vehicle: Vehicle, hours: Sequence[Hour]) -> float | None:
        """The car's price ceiling: its own, or the coming day's mean price and the share above it."""
        rules = vehicle.rules()
        if rules.ceiling_above is not None:
            known = [hour.price for hour in hours[:24] if hour.price is not None]
            return sum(known) / len(known) * (1 + rules.ceiling_above / 100) if known else None
        return rules.ceiling

    def _calibrated(self, vehicle_id: str, history: Sequence[tuple[date, float]], today: date, level: float) -> float:
        """The level asked of the car's days, held to how often it held lately (once a day per car)."""
        cache = self._held
        kept = cache.get(vehicle_id)
        if kept is None or kept[0] != today:
            rows, held = backtest(history, today)
            kept = (today, held, len(rows))
            cache[vehicle_id] = kept
        return calibrated(level, kept[1], kept[2])

    def _week_car(
        self, vehicle: Vehicle, now: datetime, style: Mapping[str, Any], hours: Sequence[Hour], day_of: Sequence[int]
    ) -> WeekCar | None:
        soc = vehicle.current_soc
        if soc is None and self.household.settings.get(SET_INSIGHT_USE):
            # The sensor is gone for a moment: the last level seen, so the car is not left out (2.5.0b104).
            soc = vehicle.last_soc_seen
        capacity = vehicle.capacity
        if soc is None or not capacity:
            return None
        if vehicle.mode in (MODE_PAUSE, MODE_OFF):
            # On Pause or off it charges nothing: it is not planned, and takes no night (rule 13; 2.5.0b91).
            return None
        settings = vehicle.settings
        days = self.data["days"].get(vehicle.vehicle_id) or {}
        base, slope = efficiency(days)
        history = needs(days, base, slope)
        today = dt_util.as_local(now).date()
        outlook = CarOutlook(
            vehicle.vehicle_id,
            soc / 100 * capacity,
            capacity,
            capacity,
            history,
            today,
            parity=self.parity(vehicle.vehicle_id),
        )
        ripe = outlook.ripe
        span = max(day_of) + 2 if day_of else 8
        # As careful as chosen, held to what the car's own last days show (2.5.0b93).
        level = self._calibrated(vehicle.vehicle_id, history, today, style["level"])
        hard = [outlook.need(day, level) for day in range(span)]
        typical = [outlook.need(day, style["rest"]) for day in range(span)]
        # What the car has driven today already is not needed again: the rest of today's driving is
        # (PLANREGLER.md, rule 9; 2.5.0b84).
        live = (self.data.get("live") or {}).get(vehicle.vehicle_id) or {}
        hard, typical = self._left_today(hard, live, today), self._left_today(typical, live, today)
        # "Ingen afgang": the day needs nothing, and Insight puts no learned departure in it (rule 16; 2.5.0b99).
        off = self._off(vehicle, today, span + 1)
        hard = [0.0 if today + timedelta(days=day) in off else kwh for day, kwh in enumerate(hard)]
        typical = [0.0 if today + timedelta(days=day) in off else kwh for day, kwh in enumerate(typical)]
        steer = bool(self.household.settings.get(SET_INSIGHT_USE))
        _schedule, targets, fixed = vehicle.week_days(now)
        # Steered, a date's own choice is that date's only: a week ahead the weekday's own (rule 16; 2.5.0b105).
        weekly = vehicle.week_days(now, dated=False) if steer else (_schedule, targets, fixed)

        def chosen(ahead: int) -> tuple[Mapping[str, Any], Collection[str]]:
            return (targets, fixed) if ahead < 7 else (weekly[1], weekly[2])

        plain = number(settings.get(SET_TARGET_SOC)) or 80.0
        # A Fast day's own target is a requirement on the day it leaves (PLANREGLER.md, rule 4; 2.5.0b82).
        required = [
            min(100.0, number(chosen(day)[0].get(name)) or 0.0) / 100 * capacity if name in chosen(day)[1] else 0.0
            for day, name in ((day, WEEKDAYS[(today + timedelta(days=day)).weekday()]) for day in range(span))
        ]
        if vehicle.target_entity and vehicle.car_limit is not None and vehicle.own_step is None:
            # The car's own limit is the target (as the household has it, not as raised for a low-price step).
            plain = vehicle.car_limit
        preferred = [
            min(100.0, number(chosen(day_of[index] if steer else 0)[0].get(WEEKDAYS[hour.start.weekday()])) or plain)
            / 100
            * capacity
            for index, hour in enumerate(hours)
        ]
        low = None
        low_steps: list[tuple[float, float]] = []
        if settings.get(SET_LOW_PRICE_ENABLED):
            level = number(settings.get(SET_LOW_PRICE_SOC)) or 0.0
            low = (number(settings.get(SET_LOW_PRICE_LEVEL)), (level or plain) / 100 * capacity)
            # The extra steps, each like the first: 0 is the target (PLANREGLER.md, rule 18; 2.5.0b110).
            low_steps = [
                (price, (step or plain) / 100 * capacity)
                for price, step in low_price_steps(settings.get(SET_LOW_PRICE_STEPS))
            ]
        full_level = full_due = None
        if settings.get(SET_FULL_ENABLED):
            full_level = min(100.0, number(settings.get(SET_FULL_LEVEL)) or 100.0)
            if soc >= full_level - 1:
                self.data["done"].setdefault("full", {})[vehicle.vehicle_id] = today.isoformat()
            last = (self.data["done"].get("full") or {}).get(vehicle.vehicle_id)
            every = max(1, int(number(settings.get(SET_FULL_DAYS)) or 7))
            # From the day before it is due: a full charge that night counts (PLANREGLER.md, rule 21; 2.5.2b18).
            ahead = full_due_ahead(last, every, today)
            if ahead < len(hours) // 24:
                full_due = max(0, next((h for h, day in enumerate(day_of) if day >= ahead), len(hours)))
        power = max(0.5, self.household.vehicle_power(vehicle))
        gone: list[bool] = []
        home = self._home(vehicle, hours, now, style["level"], gone, off)
        ready_at = self._ready_times(vehicle, hours, now if steer else None)
        # A trip's and a calendar's own target: a requirement and the ceiling at its departure, over the car's limit.
        lift = [False] * len(hours)
        trips: dict[int, float | None] = {}
        for moment, wanted in self._trips(vehicle):
            index = next((i for i, at in ready_at.items() if at == moment), None)
            if index is None:
                continue
            if wanted is None and steer:
                # A trip without a target of its own (Morgen) aims for what the car aims for that day: the day's
                # target, else the car's (rule 4: a trip is a requirement; 2.5.0b115). The week plan gave it the
                # day's need only, the car its target, and the car waited for a charge that never came (29/11).
                wanted = number(chosen((moment.date() - today).days)[0].get(WEEKDAYS[moment.weekday()])) or plain
            lift[index] = True
            trips[index] = wanted
            if wanted is not None and 0 <= day_of[index] < len(required):
                required[day_of[index]] = max(required[day_of[index]], min(100.0, wanted) / 100 * capacity)
        required_at = off_days = None
        if steer:
            # A requirement is its departure's, not its day's (rules 4 and 11; 2.5.0b105): a trip at 18 with 90 % is
            # not asked of the morning's 07.30, and a Fast time after a learned departure that day keeps its target.
            required_at = [0.0] * len(hours)
            for index, moment in ready_at.items():
                name = WEEKDAYS[moment.weekday()]
                day_targets, day_fixed = chosen((moment.date() - today).days)
                if index in trips:
                    wanted = trips[index]
                    required_at[index] = min(100.0, wanted) / 100 * capacity if wanted is not None else 0.0
                elif name in day_fixed:
                    required_at[index] = min(100.0, number(day_targets.get(name)) or 0.0) / 100 * capacity
                    steps = self.household.car_target_steps(vehicle) if vehicle.limit_settable else None
                    if steps is not None:
                        # A Fast day's own target over the car's limit is planned as a trip's: EV Planner raises the
                        # limit for it when that stay starts (rule 11; 2.5.2b37, 2.5.2b39), not before; no higher than
                        # the limit goes.
                        lift[index] = True
                        top_pct = min(100.0, number(day_targets.get(name)) or 0.0, steps[1])
                        required_at[index] = top_pct / 100 * capacity
            # The level an hour is filled to is that of the departure its stay ends with: a Fast day's target only
            # until its ready-by time (rule 11; 2.5.0b105). Saturday Fast 100 % topped the car up for Sunday.
            nxt: int | None = None
            for index in range(len(hours) - 1, -1, -1):
                preferred[index] = self._preferred(hours, ready_at, trips, chosen, today, nxt, index, plain) * capacity
                if index > 0 and (index in ready_at or (gone[index] and not gone[index - 1])):
                    nxt = index
            # "Ingen afgang": the day asks only the minimum, not the reserve (rule 16; 2.5.0b105).
            off_days = [today + timedelta(days=day) in off for day in range(span)]
        urgent = vehicle.rules().low_soc_level
        margin = number(settings.get("low_soc_margin")) or 0.0
        if urgent is not None and margin > 0 and soc < urgent and self.household.settings.get(SET_INSIGHT_USE):
            # "Lad ved lavt batteri" charges to the level and the margin (rule 14; 2.5.0b104), also when the plan is
            # made at the plug-in, before the car's decision says so.
            urgent += margin
        top = None
        if vehicle.target_entity and vehicle.car_limit is not None and vehicle.own_step is None:
            # The car stops at its own limit: never planned over it (EV Planner raises it only for a trip and for a
            # low-price step: rules 11 and 18; 2.5.0b110).
            top = min(100.0, vehicle.car_limit) / 100 * capacity
        return WeekCar(
            vehicle_id=vehicle.vehicle_id,
            capacity=capacity,
            soc=soc / 100 * capacity,
            power=power,
            minimum=(number(settings.get(SET_MIN_SOC)) or 0.0) / 100 * capacity,
            preferred=preferred,
            hard=hard,
            typical=typical,
            reserve=style["reserve"] * capacity,
            home=home,
            low_price=low[0] if low else None,
            low_level=low[1] if low else None,
            low_steps=low_steps,
            low_over_top=vehicle.limit_settable,
            full_level=full_level / 100 * capacity if full_level else None,
            full_due=full_due,
            # Until a car's days are known, every stay is filled as before.
            fill=settings.get(SET_AMOUNT) == AMOUNT_FILL or not ripe,
            ceiling=self._ceiling(vehicle, hours),
            blocked=self._blocked(vehicle, hours),
            required=required,
            gone=gone,
            ready=[index in ready_at for index in range(len(hours))],
            top=top,
            rate=self._rate(vehicle, power, capacity),
            part=self._part(hours, gone, ready_at, vehicle.learned.margin, now if steer else None),
            ripe=ripe,
            lift=lift,
            urgent=None if urgent is None else min(100.0, urgent) / 100 * capacity,
            held=self._under_way(vehicle, now, hours),
            # No cable in it: the hour that is now is not its (rule 2; 2.5.0b101). Unknown is as before.
            plugged=(
                vehicle.connected
                if self.household.settings.get(SET_INSIGHT_USE) and isinstance(vehicle.connected, bool)
                else None
            ),
            required_at=required_at,
            off_days=off_days,
        )

    @staticmethod
    def _preferred(
        hours: Sequence[Hour],
        ready_at: Mapping[int, datetime],
        trips: Mapping[int, float | None],
        chosen: Callable[[int], tuple[Mapping[str, Any], Collection[str]]],
        today: date,
        leave: int | None,
        index: int,
        plain: float,
    ) -> float:
        """The level (0-1) hour ``index`` is filled to when the stay it is in ends by leaving in ``leave``.

        At a ready-by time, that day's target (a Fast one too); at any other departure the day's target unless it is
        Fast, as a Fast target holds only at its ready-by time (rule 11; 2.5.0b105). No departure ahead: as the hour's
        own day.
        """
        at = hours[index].start if leave is None else ready_at.get(leave, hours[leave].start)
        targets, fixed = chosen((at.date() - today).days)
        name = WEEKDAYS[at.weekday()]
        own = leave is not None and leave in ready_at and leave not in trips
        value = number(targets.get(name))
        if value is None:
            value = plain
        elif name in fixed and not own:
            # Away from its ready-by time a Fast target does not lift the stay, but it is still a ceiling (rule 11;
            # 2.5.0b106): Thursday Fast 30 % with no time of its own is not filled to the car's 100 % on cheap power.
            value = min(plain, value)
        return min(100.0, value) / 100

    @staticmethod
    def _rate(vehicle: Vehicle, power: float, capacity: float) -> Callable[[float], float]:
        """What an hour puts in the battery at a level (kWh): the car's own learned speed, band by band, as its own
        planner has it; never more than the charger gives (PLANREGLER.md, rule 11; 2.5.0b91)."""
        speed = vehicle.charge_speed(power)[0]
        bands = vehicle.speeds(power)

        def rate(level: float) -> float:
            pct = level / capacity * 100 if capacity else 0.0
            here = next((band for low, high, band in bands if low <= pct < high), speed)
            return min(power, max(0.1, here) / 100 * capacity)

        return rate

    @staticmethod
    def _share_at(car: Mapping[str, Any], start: datetime) -> Callable[[datetime], float] | None:
        """The car's share of a supply limit in the hour from a moment (kW; rule 0's supply paragraph), as the week plan
        was made with it; None without one. ``start``: the week plan's first hour."""
        supply = car.get("supply")
        if not supply:
            return None
        values = [number(value) or 0.0 for value in supply]

        def at(moment: datetime) -> float:
            index = int((moment - start).total_seconds() // 3600)
            return values[index] if 0 <= index < len(values) else values[-1]

        return at

    @staticmethod
    def _part(
        hours: Sequence[Hour],
        gone: Sequence[bool],
        ready: Mapping[int, datetime],
        margin: float,
        now: datetime | None = None,
    ) -> list[float]:
        """The share of each hour the car may charge in: done the learned buffer before each departure (rule 11).

        ``now`` (given when Insight steers; 2.5.0b105): the hour that is now is counted from now, so a time at 07.30
        with a plan made at 07.10 leaves it 07.10 to 07.30 less the buffer.
        """
        out = [1.0] * len(hours)
        for index in range(1, len(hours)):
            if not gone[index] or gone[index - 1]:
                continue
            moment = ready.get(index, hours[index].start)
            end = min(hours[index].start, moment - timedelta(minutes=margin or 0))
            for k in range(index - 1, -1, -1):
                start = hours[k].start
                if start + timedelta(hours=1) <= end:
                    break
                begin = max(start, now) if now is not None and k == 0 else start
                length = (start + timedelta(hours=1) - begin).total_seconds()
                share = (end - begin).total_seconds() / length if length > 0 else 0.0
                out[k] = min(out[k], max(0.0, min(1.0, share)))
        return out

    def style_index(self) -> int:
        value = number(self.household.settings.get(SET_INSIGHT_STYLE))
        return int(value) if value is not None and 0 <= value < len(STYLES) else DEFAULT_STYLE

    def make_week(self, now: datetime) -> dict[str, Any]:
        """The week plan for every charger, at the household's step and (for its slider) at every step."""
        hours, day_of = self.week_hours(now)
        if not hours:
            return {}
        chosen = self.style_index()
        styles = self.styles()
        # The screens' days run from 06 to 06: a night belongs to the evening it starts.
        base = (hours[0].start - timedelta(hours=6)).date()
        evenings = [((hour.start - timedelta(hours=6)).date() - base).days for hour in hours]
        out: dict[str, Any] = {
            "at": now.isoformat(),
            "start": hours[0].start.isoformat(),
            "known_to": self._known_to(hours),
            "step": chosen,
            "prices": [hour.price for hour in hours],
            "kinds": [hour.kind for hour in hours],
            "groups": [],
            "cars": {},
            "steps": [],
        }
        window = stretches(hours, self.window)
        owners = self._kept_night(hours, window, now)
        steering = bool(self.household.settings.get(SET_INSIGHT_USE))
        for index, style in enumerate(styles):
            steps: dict[str, Any] = {}
            built: list[tuple[list[WeekCar], str | None]] = []
            for group in self.groups():
                cars = [car for vehicle in group if (car := self._week_car(vehicle, now, style, hours, day_of))]
                if not cars:
                    continue
                # At a shared charger the cable is not moved in the window (the night, by default); the car
                # plugged in now keeps the stretch it is in.
                plugged = next(
                    (
                        v.vehicle_id
                        for v in group
                        # In the charger at home: a cable at another place is not this charger's (2.5.0b104).
                        if v.connected is True
                        and v.home is not False
                        and not v.elsewhere
                        and any(c.vehicle_id == v.vehicle_id for c in cars)
                    ),
                    None,
                )
                built.append((cars, plugged))

            def plan(
                cars: list[WeekCar], plugged: str | None, always: bool = bool(style.get("every"))
            ) -> dict[str, CarWeek]:
                # The evening question (rule 2, the owner 29/12): until "I'll plug X in" is answered, the car in the
                # charger keeps it, tonight too, and the others get no hour while it is home and holds the cable.
                # Answered, tonight is X's. The coming nights are shared in turn only when the question can be asked
                # (phones, the message on, the cars' days known, its time before the night); otherwise the car in the
                # charger keeps it, as rule 2 says, and nobody is counted on to move the cable.
                ids = [car.vehicle_id for car in cars]
                swapped = self._swapped_night(hours, window, now, ids)
                answered = bool(steering and plugged is not None and len(cars) > 1 and swapped)
                # Answered, the cable is moved now for tonight; the nights after are asked about at the question's time.
                ask = self._handover_hour(ids)
                return plan_week(
                    cars,
                    hours,
                    day_of,
                    always=always,
                    window=window,
                    holder=plugged,
                    owners={**owners, **swapped} if answered else owners,
                    keep=steering,
                    swap=(dt_util.as_local(now).hour if ask is None else ask) if answered else ask,
                    wait=steering and not answered,
                )

            # Cars behind a supply limit: each car at its share of the room in each hour (rule 0's supply paragraph;
            # share.py): the cars at the other chargers that charge then counted, never more than the room, and
            # turns in whole blocks where they cannot charge at once.
            shared: dict[int, dict[str, CarWeek]] = {}
            caps: dict[str, list[float]] = {}
            for indices, room, sharers in self._supply_rooms([cars for cars, _plugged in built], hours, now):

                def planned(
                    at: int, cars: list[WeekCar], holders: tuple[str | None, ...] = tuple(built[i][1] for i in indices)
                ) -> Mapping[str, CarWeek]:
                    return plan(cars, holders[at])

                weeks, given = plan_shared([built[i][0] for i in indices], sharers, room, hours, planned)
                shared.update(dict.fromkeys(indices, weeks))
                caps.update(given)
            for at, (cars, plugged) in enumerate(built):
                if caps:
                    cars = [replace(car, supply=caps.get(car.vehicle_id)) for car in cars]
                weeks = shared[at] if at in shared else plan(cars, plugged)
                if (
                    index == chosen
                    and steering
                    and plugged is not None
                    and len(cars) > 1
                    and not self._swapped_night(hours, window, now, [car.vehicle_id for car in cars])
                    and (swap_at := self._handover_hour([car.vehicle_id for car in cars])) is not None
                ):
                    proposal = self._proposal(cars, hours, day_of, window, plugged, owners, style, swap_at)
                    if proposal is not None:
                        out.setdefault("proposals", []).append(proposal)
                for car in cars:
                    week = weeks[car.vehicle_id]
                    days = []
                    for day in range(7):
                        span = [h for h, d in enumerate(evenings) if d == day]
                        days.append(
                            {
                                "kwh": round(sum(week.charge[h] for h in span), 1),
                                "level": round(week.soc_typical[span[0] - 1] / car.capacity * 100, 1)
                                if span and span[0] > 0
                                else round(car.soc / car.capacity * 100, 1),
                            }
                        )
                    steps[car.vehicle_id] = days
                    if index != chosen:
                        continue
                    brief = summary(week, car, hours)
                    vehicle = self.household.vehicles[car.vehicle_id]
                    end = 0 if car.home[0] else next((h for h, home in enumerate(car.home) if home), None)
                    leave = stay_end(car.home, end) if end is not None else None
                    stay = range(end, leave if leave is not None else len(hours)) if end is not None else range(0)
                    charged = [h for h in stay if week.charge[h] > 1e-6]
                    # What the car holds after the stay's charging (2.5.0b104): a stay over several days has its days'
                    # driving taken inside it, so the level at its end is lower, and the car stopped there.
                    target = (
                        round(max(week.soc_typical[h] for h in charged) / car.capacity * 100, 1) if charged else None
                    )
                    # The highest level a low-price step charges to in this stay: the car's own limit is raised to it
                    # while it charges (household._async_trip_limit; rules 11 and 18; 2.5.0b110).
                    low = [week.soc_typical[h] for h in charged if week.why[h] == WHY_LOW]
                    low_level = round(max(low) / car.capacity * 100, 1) if low else None
                    finish = leave if leave is not None else (charged[-1] + 1 if charged else None)
                    # The departure's own time (07.30), not the hour it falls in, where the household has set one.
                    steer = bool(self.household.settings.get(SET_INSIGHT_USE))
                    ready = self._ready_times(vehicle, hours, now if steer else None)
                    brief.update(
                        {
                            "name": vehicle.name,
                            "capacity": car.capacity,
                            "soc": round(car.soc / car.capacity * 100, 1),
                            "steer": True,
                            # Nothing to charge in this stay: held where it is (rounded down, so the
                            # hold is not a charge of a few hundredths of a percent).
                            "target": target if target is not None else floor(car.soc / car.capacity * 1000) / 10,
                            "deadline": ready.get(finish, hours[finish].start).isoformat()
                            if finish is not None and finish < len(hours) and charged
                            else None,
                            "stay": [end, leave] if end is not None else None,
                            "low_level": low_level,
                            # The hours the charger is the other car's (it charges, or has the night): no charge
                            # then, whatever the car's own planner would like (PLANREGLER.md, rule 2; 2.5.0b82).
                            "taken": spans(hours, week.taken),
                            "learning": car.fill and vehicle.settings.get(SET_AMOUNT) != AMOUNT_FILL,
                            # What each hour of the stay charges (kWh into the battery): laid out in quarters, this is
                            # the car's plan (PLANREGLER.md, rule 1; 2.5.0b92). Nothing is chosen again.
                            "parts": [[hours[h].start.isoformat(), round(week.charge[h], 3)] for h in charged],
                        }
                    )
                    if car.supply is not None:
                        # Its share of the supply limit (kW each hour): the periods are laid out at it.
                        brief["supply"] = [round(value, 2) for value in car.supply]
                        brief["share"] = round(max((car.supply[h] for h in charged), default=car.power), 2)
                        brief["supply_start"] = hours[0].start.isoformat()
                        # What each of its hours takes from the grid (kWh), from the part of the hour left: the joint
                        # plan gives the car no more than that in its own hours first, so a car before it in the
                        # queue does not take the part of the room the week gave it (rule 41).
                        brief["grid"] = [
                            [
                                (hours[h].start + timedelta(hours=1 - hours[h].share)).isoformat(),
                                (hours[h].start + timedelta(hours=1)).isoformat(),
                                round(week.charge[h] / ratio(car, week, h), 3),
                            ]
                            for h in charged
                        ]
                    out["cars"][car.vehicle_id] = brief
                if index == chosen:
                    out["groups"].append([car.vehicle_id for car in cars])
            out["steps"].append(steps)
        if self.household.settings.get(SET_INSIGHT_USE):
            # One plan (PLANREGLER.md, rule 1; 2.5.0b104): each car's stay is laid out in quarters once, here, and the
            # charger and every screen follow those periods until the plan is made again. Later stays are laid out
            # the same way for the screens.
            for vid, car in out["cars"].items():
                steered = self.household.vehicles.get(vid)
                if steered is None:
                    continue
                try:
                    car["laid"] = self._lay_stay(steered, car, now, hours[0].start)
                    car["charges"] = self._periods(steered, car, hours[0].start, now, out["prices"])
                except Exception:  # the week plan must never stop the charging
                    _LOGGER.exception("The week plan's periods could not be laid out")
        return out

    def _supply_rooms(
        self, built: Sequence[Sequence[WeekCar]], hours: Sequence[Hour], now: datetime
    ) -> list[tuple[list[int], list[float], dict[str, Sharer]]]:
        """Each supply limit with the week plan's chargers (indices of ``built``) behind it, when the week plan steers
        (rule 0's supply paragraph): the amps on the busiest phase the cars may have in each hour, and each car's part.
        A charger alone behind a tight limit too. Empty: no limit, the plan is as before.

        The room is the limit, less the margin the joint plan leaves and the house as the joint plan has it (the
        meter's forecast, else the reserve), less a guest charging then. A car is on the supply of its own charger's
        place (M5: not the place it is at now), else the home's.
        """
        if not self.household.settings.get(SET_INSIGHT_USE):
            return []
        places: dict[int, tuple[SupplyControl, set[int], dict[str, Sharer]]] = {}
        for index, cars in enumerate(built):
            for car in cars:
                vehicle = self.household.vehicles.get(car.vehicle_id)
                if vehicle is None:
                    continue
                supply = self._week_supply(vehicle)
                if not supply.active:
                    continue
                _supply, indices, sharers = places.setdefault(id(supply), (supply, set(), {}))
                indices.add(index)
                phases = supply.car_phases(vehicle)
                # A car whose charger is found each time and that is not plugged in: by the charger it uses (the
                # review of 2.5.2b44: it was taken for one whose current cannot be set, its full current or nothing).
                usual = self.household.chargers.get(self.household.week_charger(vehicle) or "")
                settable = supply.current_entity(vehicle) is not None or bool(
                    usual is not None and usual.config.get(CONF_CURRENT_ENTITY)
                )
                sharers[car.vehicle_id] = Sharer(index, amps_for(car.power, phases), phases, settable)
        out: list[tuple[list[int], list[float], dict[str, Sharer]]] = []
        for supply, indices, sharers in places.values():
            limit = supply.limit - (max(supply.margin, PLAN_MARGIN) if supply.guard else 0.0)
            slots = [
                PriceSlot(hour.start, hour.start + timedelta(hours=1), hour.price if hour.price is not None else 0.0)
                for hour in hours
            ]
            cheap = cheap_hours(slots)
            fallback = supply.house_fallback(now)
            guest = self._guest_draw(supply, hours)
            room = [
                max(
                    0.0, limit - supply.house_at(slot, cheap, fallback) - (visitor[0] if (visitor := guest[h]) else 0.0)
                )
                for h, slot in enumerate(slots)
            ]
            ordered = sorted(indices)
            # The charger's index in the plan of this supply: the week plan's ``plan(at, cars)``.
            parts = {vid: replace(part, group=ordered.index(part.group)) for vid, part in sharers.items()}
            out.append((ordered, room, parts))
        return out

    def _week_supply(self, vehicle: Vehicle) -> SupplyControl:
        """The supply the week plan has the car charge on: its own charger's place's, else the home's."""
        charger = self.household.chargers.get(vehicle.fixed_charger or "")
        if charger is None:
            return self.household.supply
        return self.household.supplies.get(self.household.pairing.site_of(charger).site_id) or self.household.supply

    def _guest_draw(self, supply: SupplyControl, hours: Sequence[Hour]) -> list[tuple[float, int] | None]:
        """A guest charging at a charger on ``supply`` in each hour: (its amps, the place's phases), else None."""
        out: list[tuple[float, int] | None] = [None] * len(hours)
        guest = getattr(self.household, "guest", None)
        if guest is None or not self.household.guests_on or not getattr(guest, "segments", None):
            return out
        charger = guest.charger
        if charger is None:
            return out
        if self.household.supplies.get(self.household.pairing.site_of(charger).site_id) is not supply:
            return out
        power = number(guest.inputs.get(GUEST_POWER)) or number(getattr(charger, "power", None))
        if not power:
            return out
        phases = int(supply.phases)
        draw = (amps_for(power, phases), phases)
        for index, hour in enumerate(hours):
            end = hour.start + timedelta(hours=1)
            if any(seg["start"] < end and hour.start < seg["end"] for seg in guest.segments):
                out[index] = draw
        return out

    def _lay_stay(
        self, vehicle: Vehicle, car: Mapping[str, Any], now: datetime, start: datetime | None = None
    ) -> dict[str, Any] | None:
        """The stay the car is in, laid out in quarters once: the periods the charger follows (2.5.0b104)."""
        soc, capacity = vehicle.current_soc, vehicle.capacity
        parts = [
            (moment, float(kwh))
            for start, kwh in car.get("parts") or []
            if (moment := dt_util.parse_datetime(str(start))) is not None and number(kwh)
        ]
        if soc is None or not capacity or not parts:
            return None
        power = full = self.household.vehicle_power(vehicle)
        # Its share of a supply limit: each hour's part laid out at that hour's share (rule 0's supply paragraph), so
        # the joint plan has the hours it was given at what it can give then.
        share_at = self._share_at(car, start) if start is not None else None
        if (share := number(car.get("share"))) is not None and 0 < share < power:
            power = share
        prices = self.household.vehicle_prices(vehicle, now)
        deadline = dt_util.parse_datetime(str(car["deadline"])) if car.get("deadline") else None
        avoid = []
        for begin, finish in car.get("taken") or []:
            first, last = dt_util.parse_datetime(str(begin)), dt_util.parse_datetime(str(finish))
            if first is not None and last is not None and last > now:
                avoid.append((first, last))
        laid = lay_out(
            parts,
            now,
            soc=soc / 100 * capacity,
            power=full,
            rate=self._rate(vehicle, full, capacity),
            price_at=lambda moment: next((slot.price for slot in prices if slot.start <= moment < slot.end), None),
            continuous=vehicle.plan_continuous,
            latest=deadline - timedelta(minutes=vehicle.learned.margin or 0) if deadline is not None else None,
            avoid=avoid,
            running=vehicle.charging is True,
            power_at=share_at,
        )
        if not laid.segments:
            return None
        out = {
            "segments": [[begin.isoformat(), finish.isoformat()] for begin, finish in laid.segments],
            "grid_kwh": round(laid.grid_kwh, 3),
            "battery_kwh": round(laid.battery_kwh, 3),
            "cost": round(laid.cost, 3),
            "soc": round(soc, 1),
            "end_soc": round(min(100.0, soc + laid.battery_kwh / capacity * 100), 1),
            "power": round(full, 2),
        }
        if power < full:
            out["share"] = round(power, 2)  # laid out at its share of the supply limit
        return out

    async def _async_tell(self, now: datetime, *, swap_only: bool = False) -> None:
        """The evening's message: which car should have the charger, when it is not the one plugged in.

        ``swap_only``: the evening message is off, but the week plan steers: only the question about moving the cable
        at a shared charger is sent (the owner 29/12), never in the night.
        """
        household = self.household
        proposals = {item["vehicle"]: item for item in (self.week.get("proposals") or []) if isinstance(item, Mapping)}
        for group in self.tonight.get("groups") or []:
            if len(group["cars"]) < 2 or group.get("reason") == "learning":
                # Still learning the cars' days: nobody is told anything yet.
                continue
            names = {vid: household.vehicles[vid].name for vid in group["cars"] if vid in household.vehicles}
            pick, both = group.get("pick"), group["both"]
            proposal = next((proposals[vid] for vid in names if vid in proposals), None)
            if proposal is not None and (
                self.in_window(now)
                or not self._swap_needed(household.vehicles[proposal["vehicle"]], list(names), now, proposed=True)
            ):
                proposal = None
            if self.week and proposal is not None:
                # The nights in turn would give tonight to a car not in the charger: ask about the swap (rule 2).
                pick, both = proposal["vehicle"], False
            elif self.week:
                # The week plan decides: the car that charges the most before tomorrow's noon, or none.
                pick = self.week_pick(list(names), now)
                both = False
                if (
                    pick is None
                    or pick not in names
                    or (
                        household.vehicles[pick].connected is not True
                        and not household.plug_needed(household.vehicles[pick], now)
                        and not self._swap_needed(household.vehicles[pick], list(names), now)
                    )
                ):
                    # A plugged-in pick keeps its night, and nothing is said (the second review of 2.5.2b42).
                    # Not that one: another of the charger's cars that should go in tonight, or none (2.5.2b42).
                    needed = [vid for vid in names if household.plug_needed(household.vehicles[vid], now)]
                    pick = needed[0] if needed else None
            if pick in names and household.vehicles[pick].connected is not True:
                other = next((name for vid, name in names.items() if vid != pick), "")
                # Why this car: its level, and what a busy day of its takes (the day it is kept for).
                car = (self.tonight.get("cars") or {}).get(pick) or {}
                vehicle = household.vehicles[pick]
                soc = vehicle.current_soc
                need = number(car.get("p90"))
                deadline = dt_util.parse_datetime(str(proposal.get("deadline"))) if proposal is not None else None
                if proposal is not None and deadline is not None:
                    text = household.text(
                        "insight_plug_week",
                        car=names[pick],
                        target=round(float(proposal["target"])),
                        time=household.time_text(deadline, now),
                    )
                elif self.week and vehicle.week_target is not None and vehicle.week_deadline is not None:
                    # The week plan's own reason (2.5.2b42; before, a busy day's need it had not chosen it for).
                    text = household.text(
                        "insight_plug_week",
                        car=names[pick],
                        target=round(vehicle.week_target),
                        time=household.time_text(vehicle.week_deadline, now),
                    )
                elif both:
                    text = household.text("insight_plug_both", car=names[pick], other=other)
                elif soc is not None and need is not None and need > 0:
                    text = household.text(
                        "insight_plug_why", car=names[pick], other=other, soc=round(soc), need=round(need)
                    )
                else:
                    text = household.text("insight_plug", car=names[pick], other=other)
            else:
                continue  # no car to put in the charger: no message (2.5.2b42; it said "Ingen bil behøver laderen")
            # The other car is plugged in: a question with buttons (2.5.0b83). Keep it, and the night is its;
            # swap, and the plan stays as it is. Unanswered, the plan stands, and the night is the plugged-in car's
            # when it starts (rule 2).
            plugged = next((vid for vid in names if vid != pick and household.vehicles[vid].connected is True), None)
            actions = (
                [
                    {
                        "action": f"{ACTION_SWAP_NIGHT}_{pick}",
                        "title": household.text("insight_swap", car=names.get(pick or "", "")),
                    },
                    {
                        "action": f"{ACTION_KEEP_NIGHT}_{plugged}",
                        "title": household.text("insight_keep", car=names[plugged]),
                    },
                ]
                if plugged is not None and pick in names
                else None
            )
            if swap_only and (actions is None or self.in_window(now)):
                continue  # the evening message is off: only the question about the swap
            if actions is not None:
                # One question a evening for a charger (rule 7): also when it is asked later.
                before = self.data.get("asked")
                asked: dict[str, str] = dict(before) if isinstance(before, Mapping) else {}
                which, evening = ",".join(sorted(names)), self._evening(now)
                if asked.get(which) == evening:
                    continue
                self.data["asked"] = {**{k: v for k, v in asked.items() if v == evening}, which: evening}
            await household.notifier.send(
                title=household.text("insight_title"),
                message=text,
                tag=f"{DOMAIN}_insight",
                icon="mdi:ev-plug-type2",
                actions=actions,
            )
        if swap_only:
            return
        result = self.scored()
        if result["ripe"] and "ripe" not in self.data["done"]:
            self.data["done"]["ripe"] = now.isoformat()
            await household.notifier.send(
                title=household.text("insight_title"),
                message=household.text(
                    "insight_ripe",
                    rate=round((result["rate"] or 0) * 100),
                    days=result["scored"],
                    saved=round(result["saved"]),
                    currency=household.currency,
                ),
                tag=f"{DOMAIN}_insight_ripe",
                icon="mdi:chart-bell-curve",
            )

    async def _async_ask_late(self, now: datetime) -> None:
        """The question about moving the cable, after its time and before the night, when it has not been asked this
        evening: a car that comes home or is plugged in later, or EV Planner started again (rule 7).
        At most one a evening, never in the night."""
        if not self.household.settings.get(SET_INSIGHT_USE) or not self.week.get("proposals") or self.in_window(now):
            return
        local = dt_util.as_local(now)
        if (local.hour, local.minute) <= self._minute(SET_INSIGHT_NOTIFY_AT, "19:30"):
            return  # the evening's own question is still to come
        await self._async_tell(now, swap_only=True)

    def _evening(self, now: datetime) -> str:
        """The evening ``now`` belongs to (a night belongs to the evening it starts)."""
        local = dt_util.as_local(now)
        start, end = self.window
        if start > end and local.hour < end:
            local -= timedelta(days=1)
        return local.date().isoformat()

    def _handover_hour(self, ids: Sequence[str]) -> int | None:
        """The hour of the day from which the week plan counts the cable as moved for a night the evening question
        asks about: the question's time, rounded up to the hour (19.30: from 20). None when the question cannot be
        asked: Insight does not steer, the cars' days are still being learned, there are no phones to ask (or the
        message is turned off), or its time is in the night (rule 2)."""
        household = self.household
        if not household.settings.get(SET_INSIGHT_USE) or not household.notifier.sends(f"{DOMAIN}_insight"):
            return None
        group = next(
            (group for group in self.tonight.get("groups") or [] if set(ids) <= set(group.get("cars") or [])), None
        )
        if group is None or group.get("reason") == "learning":
            return None
        hour, minute = self._minute(SET_INSIGHT_NOTIFY_AT, "19:30")
        start, end = self.window
        if (start <= hour < end) if start < end else (hour >= start or hour < end):
            return None
        return (hour + (1 if minute else 0)) % 24

    def _swap_needed(self, vehicle: Vehicle, ids: Sequence[str], now: datetime, proposed: bool = False) -> bool:
        """The week plan gives tonight's night to a car that is home but not in the charger, while another of the
        charger's cars is in it: the evening asks about the swap (PLANREGLER.md, rule 2). ``plug_needed`` leaves a
        car out when its charger is taken (2.5.2b42), so the swap was never asked about."""
        household = self.household
        if not household.settings.get(SET_INSIGHT_USE) or vehicle.connected is True or vehicle.at_home is False:
            return False
        if household._guest_has_its_charger(vehicle, now):
            return False
        swap = self.data.get("swap")
        until = dt_util.parse_datetime(str(swap.get("until"))) if isinstance(swap, Mapping) else None
        if until is not None and until > now:
            return False  # answered already tonight
        if not proposed and self._night_kwh(vehicle.vehicle_id, now) <= 0.5:
            return False
        soc, target = vehicle.current_soc, vehicle.week_target
        if not proposed and soc is not None and target is not None and soc >= target - 0.5:
            return False  # it has what it aims for: not asked for (2.5.2b42)
        return any(
            vid != vehicle.vehicle_id
            and (other := household.vehicles.get(vid)) is not None
            and other.connected is True
            and other.at_home is not False
            for vid in ids
        )

    def _asked_tonight(self, vehicle_id: str, now: datetime) -> bool:
        """The car's charger was asked about this evening's night (the night that is now, or the evening's to come).

        An answer belongs to the night it was asked for: a late tap on yesterday's question is not tonight's answer
        (rule 2; 29/12: "Jeg sætter X i" tapped at 08.30 gave the next night away, and nobody moved the cable)."""
        asked = self.data.get("asked")
        evening = self._evening(now)
        return isinstance(asked, Mapping) and any(
            vehicle_id in str(key).split(",") and value == evening for key, value in asked.items()
        )

    async def async_keep_night(self, vehicle_id: str, now: datetime) -> None:
        """The answer "keep it plugged in" to the evening's question: tonight's night is that car's (2.5.0b83)."""
        if not self._asked_tonight(vehicle_id, now):
            _LOGGER.debug("An answer to an earlier evening's question is not tonight's: %s kept", vehicle_id)
            return
        _start, end = self.window
        local = dt_util.as_local(now)
        until = local.replace(hour=end, minute=0, second=0, microsecond=0)
        if local.hour >= end:
            until += timedelta(days=1)
        self.data["keep"] = {"vehicle": vehicle_id, "until": until.isoformat()}
        self.data.pop("swap", None)
        vehicle = self.household.vehicles.get(vehicle_id)
        self.household.events.add(now, "insight_keep", vehicle=vehicle.name if vehicle else vehicle_id)
        await self._async_hold(now)
        self._changed()

    def _swapped_night(
        self, hours: Sequence[Hour], window: Sequence[int | None] | None, now: datetime, ids: Sequence[str]
    ) -> dict[int, str]:
        """The night the household said it would plug a car in for ("I'll plug X in"), while it lasts (rule 2)."""
        swap = self.data.get("swap")
        if not isinstance(swap, Mapping) or not window:
            return {}
        until = dt_util.parse_datetime(str(swap.get("until")))
        vid = swap.get("vehicle")
        if until is None or until <= now or vid not in ids:
            return {}
        last = until - timedelta(minutes=30)
        for index, hour in enumerate(hours):
            key = window[index]
            if hour.start <= last < hour.start + timedelta(hours=1) and key is not None:
                return {key: str(vid)}
        return {}

    def _proposal(
        self,
        cars: Sequence[WeekCar],
        hours: Sequence[Hour],
        day_of: Sequence[int],
        window: Sequence[int | None] | None,
        plugged: str,
        owners: Mapping[int, str],
        style: Mapping[str, Any],
        swap_at: int,
    ) -> dict[str, Any] | None:
        """The nights in turn as they would be if the household moved the cable (rule 2): the car tonight's
        night would be given, when it is not the one in the charger. Only asked about, never planned on, until it is
        answered (the owner 29/12)."""
        if not window or window[0] is not None:
            return None  # the night has begun: the cable is not moved
        tonight = next((key for key in window if key is not None), None)
        if tonight is None or tonight in owners:
            return None  # the household's own choice ("Keep") stands
        span = [index for index, key in enumerate(window) if key == tonight]
        weeks = plan_week(
            cars,
            hours,
            day_of,
            always=bool(style.get("every")),
            window=window,
            holder=plugged,
            owners=owners,
            keep=True,
            swap=swap_at,
        )
        mine = next((car for car in cars if car.vehicle_id == plugged), None)
        if mine is None:
            return None

        def stay(car: WeekCar) -> list[int]:
            # What a car without the cable charges from now until it leaves after tonight, while the car in the
            # charger is home: only with the cable moved (the night, and the day after it while it stays home).
            leave = stay_end(car.home, span[-1])
            return [index for index in range(leave if leave is not None else len(hours)) if mine.home[index]]

        kwh, car = max(
            (
                (sum(weeks[car.vehicle_id].charge[index] for index in stay(car)), car)
                for car in cars
                if car.vehicle_id != plugged
            ),
            key=lambda item: item[0],
            default=(0.0, mine),
        )
        if kwh <= 0.5 or car.vehicle_id == plugged:
            return None
        week = weeks[car.vehicle_id]
        leave = stay_end(car.home, span[-1])
        charged = [index for index in stay(car) if week.charge[index] > EPSILON]
        top = max(week.soc_typical[index] for index in charged)
        return {
            "vehicle": car.vehicle_id,
            "kwh": round(kwh, 1),
            "target": round(top / car.capacity * 100, 1),
            "deadline": hours[leave].start.isoformat() if leave is not None and leave < len(hours) else None,
            "night": [hours[span[0]].start.isoformat(), (hours[span[-1]].start + timedelta(hours=1)).isoformat()],
        }

    async def async_swap_night(self, vehicle_id: str, now: datetime) -> None:
        """The answer "I'll plug it in" to the evening question: tonight's night is that car's, and the nights are
        shared in turn from now (rule 2; the owner 29/12). Only for the night it was asked for."""
        if not self._asked_tonight(vehicle_id, now):
            _LOGGER.debug("An answer to an earlier evening's question is not tonight's: %s not swapped", vehicle_id)
            return
        _start, end = self.window
        local = dt_util.as_local(now)
        until = local.replace(hour=end, minute=0, second=0, microsecond=0)
        if local.hour >= end:
            until += timedelta(days=1)
        self.data["swap"] = {"vehicle": vehicle_id, "until": until.isoformat(), "at": now.isoformat()}
        self.data.pop("keep", None)
        vehicle = self.household.vehicles.get(vehicle_id)
        self.household.events.add(now, "insight_swap", vehicle=vehicle.name if vehicle else vehicle_id)
        await self._async_hold(now)
        self._changed()

    def _kept_night(self, hours: Sequence[Hour], window: Sequence[int | None] | None, now: datetime) -> dict[int, str]:
        """The night the household gave a car with the evening's question, while it lasts."""
        keep = self.data.get("keep")
        if not isinstance(keep, Mapping) or not window:
            return {}
        until = dt_util.parse_datetime(str(keep.get("until")))
        vid = keep.get("vehicle")
        if until is None or until <= now or not isinstance(vid, str):
            return {}
        last = until - timedelta(minutes=30)
        for index, hour in enumerate(hours):
            key = window[index]
            if hour.start <= last < hour.start + timedelta(hours=1) and key is not None:
                return {key: vid}
        return {}

    def steers(self, vehicle: Vehicle) -> bool:
        """The week plan steers this car: Insight on, "let the week plan steer" on, and a target handed on."""
        return self.enabled and vehicle.week_target is not None and bool(self.week)

    def lay_out(
        self, vehicle: Vehicle, now: datetime, power: float, prices: Sequence[PriceSlot], want: float | None = None
    ) -> VehiclePlan:
        """The car's plan when the week plan steers: its hours for this stay in quarters (PLANREGLER.md, rule 1).

        The week plan is the one planner (2.5.0b92). It has the car's speed, buffer, limit and Fast in it, and the
        price ceiling; nothing is chosen again here. Raises PlanError("limit_not_above_soc") with nothing to charge.
        """
        car = (self.week.get("cars") or {}).get(vehicle.vehicle_id) or {}
        soc = vehicle.current_soc
        capacity = vehicle.capacity
        laid_week = car.get("laid") or {}
        made_at = number(laid_week.get("power"))
        # Laid out at its share of a supply limit (rule 0's supply paragraph): held down to no less than that share,
        # it is followed as it is too.
        share = number(laid_week.get("share"))
        if (
            soc is not None
            and capacity
            and laid_week.get("segments")
            and made_at
            and (abs(made_at - power) <= 0.5 or (share is not None and share - 0.5 <= power <= made_at + 0.5))
        ):
            # Laid out at this power when the plan was made: followed as it is. (Held lower for the house, the stay is
            # laid out again at the power there is, below.)
            return self._follow(vehicle, laid_week, now, soc, capacity)
        parts = [
            (moment, float(kwh))
            for start, kwh in car.get("parts") or []
            if (moment := dt_util.parse_datetime(str(start))) is not None and number(kwh)
        ]
        if soc is None or not capacity or not parts:
            raise PlanError(ERROR_LIMIT_NOT_ABOVE_SOC)
        if want is not None:
            # No more than the stay still needs: what the car has charged since the week plan was made is taken
            # from the first hours, not from the hour's start (2.5.0b96).
            was, aim = number(car.get("soc")), number(car.get("target"))
            if was is not None and aim is not None:
                # The driving the week plan counts on within the stay is charged for too (2.5.0b102).
                want += driven(parts, (aim - was) / 100 * capacity)
            parts = remaining(parts, want, now)

        def price_at(moment: datetime) -> float | None:
            return next((slot.price for slot in prices if slot.start <= moment < slot.end), None)

        deadline = vehicle.week_deadline
        latest = deadline - timedelta(minutes=vehicle.learned.margin or 0) if deadline is not None else None
        rate = self._rate(vehicle, power, capacity)
        laid = lay_out(
            parts,
            now,
            soc=soc / 100 * capacity,
            power=power,
            rate=rate,
            price_at=price_at,
            continuous=vehicle.plan_continuous,
            latest=latest,
            avoid=[(span["start"], span["end"]) for span in self._others(vehicle, now)],
            running=vehicle.charging is True,
        )
        if not laid.segments:
            raise PlanError(ERROR_LIMIT_NOT_ABOVE_SOC)
        hours = laid.minutes / 60
        end_soc = min(100.0, soc + laid.battery_kwh / capacity * 100)
        week_short = bool(car.get("short"))
        return VehiclePlan(
            segments=[{"start": start, "end": end} for start, end in laid.segments],
            cost=laid.cost,
            energy=laid.grid_kwh,
            battery_energy=laid.battery_kwh,
            minutes=laid.minutes,
            mode="continuous" if len(laid.segments) == 1 else "split",
            speed=round((end_soc - soc) / hours, 1) if hours > 0 else 0.0,
            end_soc=round(end_soc, 1),
            short=week_short and end_soc < (vehicle.week_target or 0) - 0.5,
        )

    def _follow(
        self, vehicle: Vehicle, laid: Mapping[str, Any], now: datetime, soc: float, capacity: float
    ) -> VehiclePlan:
        """The car's plan is the periods the week plan laid out when it was made: nothing is laid out again
        (PLANREGLER.md, rule 1; 2.5.0b104). The car stops when it has its target; what is left of a period then is not
        charged."""
        pieces = [
            (begin, finish)
            for first, last in laid.get("segments") or []
            if (begin := dt_util.parse_datetime(str(first))) is not None
            and (finish := dt_util.parse_datetime(str(last))) is not None
        ]
        left = [(begin, finish) for begin, finish in pieces if finish > now]
        if not left:
            raise PlanError(ERROR_LIMIT_NOT_ABOVE_SOC)
        total = sum((finish - begin).total_seconds() for begin, finish in pieces) or 1.0
        rest = sum((finish - max(begin, now)).total_seconds() for begin, finish in left)
        share = min(1.0, rest / total)
        battery = (number(laid.get("battery_kwh")) or 0.0) * share
        end_soc = number(laid.get("end_soc")) or min(100.0, soc + battery / capacity * 100)
        minutes = round(rest / 60)
        car = (self.week.get("cars") or {}).get(vehicle.vehicle_id) or {}
        return VehiclePlan(
            segments=[{"start": begin, "end": finish} for begin, finish in left],
            cost=round((number(laid.get("cost")) or 0.0) * share, 2),
            energy=round((number(laid.get("grid_kwh")) or 0.0) * share, 2),
            battery_energy=round(battery, 2),
            minutes=minutes,
            mode="continuous" if len(left) == 1 else "split",
            speed=round(max(0.0, end_soc - soc) / (minutes / 60), 1) if minutes > 0 else 0.0,
            end_soc=round(end_soc, 1),
            short=bool(car.get("short")) and end_soc < (vehicle.week_target or 0) - 0.5,
        )

    def ran_out(self, now: datetime) -> bool:
        """A car's periods for its stay are used, and it has not reached its target: the plan is made again, once
        (PLANREGLER.md, rule 1; 2.5.0b104). It charged slower than the week plan had it."""
        at = self.week.get("at")
        if not at or at == self._ran_out or not self.household.settings.get(SET_INSIGHT_USE):
            return False
        for vid, car in (self.week.get("cars") or {}).items():
            vehicle = self.household.vehicles.get(vid)
            laid = car.get("laid") or {}
            if vehicle is None or not laid.get("segments") or vehicle.connected is not True:
                continue
            last = dt_util.parse_datetime(str(laid["segments"][-1][1]))
            soc, target, deadline = vehicle.current_soc, vehicle.week_target, vehicle.week_deadline
            if last is None or last > now or soc is None or target is None or soc >= target - 1:
                continue
            if deadline is not None and deadline > now:
                self._ran_out = at
                return True
        return False

    def _others(self, vehicle: Vehicle, now: datetime) -> list[dict[str, datetime]]:
        """The other car's hours at the charger (it charges, or has the night): never this car's (rule 2)."""
        car = (self.week.get("cars") or {}).get(vehicle.vehicle_id) or {}
        out: list[dict[str, datetime]] = []
        for start, end in car.get("taken") or []:
            begin, finish = dt_util.parse_datetime(str(start)), dt_util.parse_datetime(str(end))
            if begin is not None and finish is not None and finish > now:
                out.append({"start": begin, "end": finish})
        return out

    def not_for(self, vehicle: Vehicle, now: datetime, until: datetime | None) -> list[dict[str, datetime]]:
        """The times the car's own planner may not charge in, when the week plan steers (else none).

        Always the other car's hours (rule 2). For the week plan's own target (not a trip's or a calendar's)
        also every hour of the stay the week plan did not give this car (rule 1): the car's plan is then
        the week's hours for this stay, laid out in quarters, and nothing besides.
        """
        if not self.steers(vehicle):
            return []
        car = (self.week.get("cars") or {}).get(vehicle.vehicle_id) or {}
        out: list[dict[str, datetime]] = []
        for start, end in car.get("taken") or []:
            begin, finish = dt_util.parse_datetime(str(start)), dt_util.parse_datetime(str(end))
            if begin is not None and finish is not None and finish > now:
                out.append({"start": begin, "end": finish})
        if vehicle.plan_continuous:
            # One period: the week's time, laid at the cheapest place in the stay (GitHub #33; 2.5.0b92).
            return out
        given = sorted(
            (begin, finish)
            for charge in car.get("charges") or []
            if (begin := dt_util.parse_datetime(str(charge.get("start")))) is not None
            and (finish := dt_util.parse_datetime(str(charge.get("end")))) is not None
            and finish > now
        )
        horizon = until or now + timedelta(hours=HOURS)
        moment = now.replace(second=0, microsecond=0)
        for begin, finish in given:
            if begin >= horizon:
                break
            if begin > moment:
                out.append({"start": moment, "end": begin})
            moment = max(moment, finish)
        if moment < horizon:
            out.append({"start": moment, "end": horizon})
        return out

    def week_grid(self, vehicle: Vehicle) -> Callable[[PriceSlot], float] | None:
        """What the week plan has the car take from the grid in a slot (kWh), behind a supply limit when it steers the
        car; None otherwise (rule 41). Each hour's part is counted in the slot as its share of the hour."""
        if not self.steers(vehicle):
            return None
        rows = []
        for row in ((self.week.get("cars") or {}).get(vehicle.vehicle_id) or {}).get("grid") or []:
            begin, finish = dt_util.parse_datetime(str(row[0])), dt_util.parse_datetime(str(row[1]))
            kwh = number(row[2])
            if begin is not None and finish is not None and finish > begin and kwh is not None:
                rows.append((begin, finish, kwh))
        if not rows:
            return None

        def grid(slot: PriceSlot) -> float:
            return sum(
                kwh
                * max(0.0, (min(slot.end, finish) - max(slot.start, begin)).total_seconds())
                / (finish - begin).total_seconds()
                for begin, finish, kwh in rows
            )

        return grid

    def next_charge(self, vehicle_id: str, now: datetime) -> dict[str, Any] | None:
        """The car's next charge in the week plan (the one under way first), or None."""
        for charge in ((self.week.get("cars") or {}).get(vehicle_id) or {}).get("charges") or []:
            end = dt_util.parse_datetime(str(charge.get("end")))
            if end is not None and end > now:
                return dict(charge)
        return None

    def _night_kwh(self, vehicle_id: str, now: datetime) -> float:
        """What the week plan charges the car in tonight's night (the window), in kWh."""
        local = dt_util.as_local(now)
        opens = local.replace(hour=self.window[0], minute=0, second=0, microsecond=0)
        if local.hour < self.window[1]:
            opens -= timedelta(days=1)
        closes = opens + timedelta(hours=(self.window[1] - self.window[0]) % 24 or 24)
        night = 0.0
        for charge in ((self.week.get("cars") or {}).get(vehicle_id) or {}).get("charges") or []:
            begin = dt_util.parse_datetime(str(charge.get("start")))
            end = dt_util.parse_datetime(str(charge.get("end")))
            if begin is None or end is None or end <= begin:
                continue
            inside = (min(end, closes) - max(begin, opens)).total_seconds()
            if inside > 0:
                night += float(charge.get("kwh") or 0.0) * inside / (end - begin).total_seconds()
        return night

    def week_pick(self, ids: Sequence[str], now: datetime) -> str | None:
        """Of cars at one charger, the one the week plan charges the most in the next 18 hours (None: no car)."""
        cars = self.week.get("cars") or {}
        horizon = now + timedelta(hours=18)
        best: tuple[float, str] | None = None
        if self.household.settings.get(SET_INSIGHT_USE) and self.window:
            # The car that charges in tonight's night has the cable (rule 2; 2.5.0b104), not the one that charges most.
            for vid in ids:
                night = self._night_kwh(vid, now)
                if night > 0.5 and (best is None or night > best[0]):
                    best = (night, vid)
            if best is not None:
                return best[1]
        for vid in ids:
            kwh = sum(
                float(charge.get("kwh") or 0.0)
                for charge in (cars.get(vid) or {}).get("charges") or []
                if (start := dt_util.parse_datetime(str(charge.get("start")))) is not None and start < horizon
            )
            if kwh > 0.5 and (best is None or kwh > best[0]):
                best = (kwh, vid)
        return best[1] if best else None

    def scored(self) -> dict[str, Any]:
        """How the expectations have held against what the cars did."""
        by_car = {}
        for vehicle_id, days in self.data["days"].items():
            base, slope = efficiency(days)
            by_car[vehicle_id] = dict(needs(days, base, slope))
        prices = {**self.data["spot"], **self.data["prices"]}
        return score(self.data["ledger"], self.data["days"], prices, by_car, self.window)

    # ------------------------------------------------------------------
    # The first time: what Home Assistant and Energi Data Service already have

    def _wants_backfill(self) -> bool:
        done = self.data["done"]
        return "prices" not in done or any(vehicle_id not in done["cars"] for vehicle_id in self.household.vehicles)

    async def _async_backfill(self, now: datetime) -> None:
        try:
            done = self.data["done"]
            for vehicle in list(self.household.vehicles.values()):
                if vehicle.vehicle_id not in done["cars"]:
                    await self._async_backfill_car(vehicle, now)
            # The cars' days are in: tonight is looked at again with them.
            await self._async_decide(now)
            if "prices" not in done:
                await self._async_import_prices(now)
            self._changed()
        except Exception as err:  # tried again in an hour
            _LOGGER.warning("Insight could not read the older data: %s", err)
            self.household.events.add(now, "insight_backfill", error=str(err) or type(err).__name__)
        finally:
            self._task = None

    async def _async_backfill_car(self, vehicle: Vehicle, now: datetime) -> None:
        sources = self.sources(vehicle)
        ids = {entity for kind, entity in sources.items() if entity and kind != "tracker"}
        rows = await self._async_statistics(ids, now - timedelta(days=DAYS_KEEP), now) if ids else {}
        found = days_from_statistics(rows, sources, vehicle.capacity)
        today = dt_util.as_local(now).date().isoformat()
        days = self.data["days"].setdefault(vehicle.vehicle_id, {})
        for day, line in found.items():
            if day < today and day not in days:
                days[day] = {"km": None, "used": None, "charged": None, "temp": None, "out": None, **line}
        self.data["done"]["cars"][vehicle.vehicle_id] = {"at": now.isoformat(), "days": len(found)}
        self.household.events.add(now, "insight_backfill", vehicle=vehicle.name, days=len(found), sources=sources)

    async def _async_statistics(self, ids: set[str], start: datetime, end: datetime) -> dict[str, list[dict[str, Any]]]:
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        result: Any = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period, self.hass, start, end, ids, "hour", None, {"change", "mean"}
        )
        return dict(result or {})

    async def _async_import_prices(self, now: datetime) -> None:
        """Two years of spot prices for the price sensor's area, as the household's price."""
        state = self.hass.states.get(self.household.price_entity)
        area = str(state.attributes.get("region_code") or "") if state is not None else ""
        done = self.data["done"]
        if state is None or not area:
            done["prices"] = {"at": now.isoformat(), "days": 0, "area": None}
            return
        today = dt_util.as_local(now).date()
        # What is fetched is kept as it comes, so a fetch that is stopped goes on from where it was.
        spot: dict[str, list[float | None]] = self.data["spot_raw"]
        begin = today - timedelta(days=DAYS_KEEP)
        if (reached := done.get("spot_next")) is not None:
            begin = max(begin, date.fromisoformat(str(reached)))
        while begin <= today:
            end = min(begin + SPOT_CHUNK, today + timedelta(days=1))
            if begin < SPOT_SPLIT < end:
                end = SPOT_SPLIT
            spot.update(spot_hours(await self._async_spot(area, begin, end)))
            begin = end
            done["spot_next"] = begin.isoformat()
            self._changed()
        self.data["spot_raw"] = {}
        done.pop("spot_next", None)
        tariffs = tariff_hours(state.attributes)
        factor = price_factor(self.data["prices"], spot, tariffs)
        add = self.household.price_add or 0.0
        self.data["spot"] = {
            day: [
                None if raw is None else round((raw + tariffs[hour]) * factor + add, 4)
                for hour, raw in enumerate(hours)
            ]
            for day, hours in spot.items()
            if day not in self.data["prices"]
        }
        done["prices"] = {"at": now.isoformat(), "days": len(spot), "area": area, "factor": factor}
        self.household.events.add(now, "insight_prices", area=area, days=len(spot), factor=factor)

    async def _async_spot(self, area: str, begin: date, end: date) -> list[Mapping[str, Any]]:
        old = begin < SPOT_SPLIT
        params = {
            "start": begin.isoformat(),
            "end": end.isoformat(),
            "filter": f'{{"PriceArea":["{area}"]}}',
            "columns": "HourDK,SpotPriceDKK" if old else "TimeDK,DayAheadPriceDKK",
            "limit": "0",
        }
        session = async_get_clientsession(self.hass)
        url = SPOT_URL.format(dataset="Elspotprices" if old else "DayAheadPrices")
        for attempt in range(SPOT_TRIES):
            # The service allows only so many questions: one at a time, with a pause between.
            await asyncio.sleep(SPOT_PAUSE)
            async with asyncio.timeout(SPOT_TIMEOUT):
                response = await session.get(url, params=params)
                wait = None
                if response.status == 429 and attempt + 1 < SPOT_TRIES:
                    # "Rate limit is exceeded. Try again in 42 seconds."
                    said = re.search(r"(\d+)\s*second", await response.text())
                    wait = float(said.group(1)) if said else 60.0
                if wait is None or wait > SPOT_WAIT_MAX:
                    response.raise_for_status()
                    body = await response.json()
                    break
            await asyncio.sleep(wait + 2)
        records = body.get("records") if isinstance(body, Mapping) else None
        return [record for record in records if isinstance(record, Mapping)] if isinstance(records, list) else []

    # ------------------------------------------------------------------
    # For the panel and the support export

    def summary(self) -> dict[str, Any]:
        """How much is logged, and what each car is read from. No places and no trips."""
        cars = {}
        for vehicle in self.household.vehicles.values():
            days = self.data["days"].get(vehicle.vehicle_id) or {}
            recent = sorted(days)[-30:]
            cars[vehicle.vehicle_id] = {
                "name": vehicle.name,
                "sources": self.sources(vehicle),
                "days": len(days),
                "first": min(days) if days else None,
                "km_30": round(sum(days[day].get("km") or 0.0 for day in recent), 1),
                "trips": sum(trip.get("vehicle") == vehicle.vehicle_id for trip in self.data["trips"]),
            }
        return {
            "enabled": self.enabled,
            "cars": cars,
            "prices": len(self.data["prices"]),
            "spot": len(self.data["spot"]),
            "forecasts": len(self.data["forecasts"]),
            "forecast": self._forecast_summary(),
            "done": self.data["done"],
            "tonight": self.tonight,
            "score": self.scored(),
            "window": list(self.window),
        }

    def forecast_log(self, now: datetime) -> dict[str, Any] | None:
        """Insight's forecast for the log package (#47, 2.5.2b17): the correction, the newest day's miss (rule 19 B),
        where the tail of the tariffs alone begins (rule 19c), and each coming day's forecast, raw and as planned."""
        if not self.enabled:
            return None
        every = self.household.price_slots(now, week=True)
        kept = self.market(every)
        cut = next((slot.start for slot in every if slot.forecast and slot not in kept), None)
        fixed = {(slot.start, slot.end): slot.price for slot in self.corrected(kept, now)}
        days: dict[str, dict[str, list[float]]] = {}
        for slot in every:
            if not slot.forecast:
                continue
            day = days.setdefault(dt_util.as_local(slot.start).date().isoformat(), {"raw": [], "planned": []})
            day["raw"].append(slot.price)
            if (slot.start, slot.end) in fixed:
                day["planned"].append(fixed[(slot.start, slot.end)])
        level = self.fresh(now)
        return {
            **self._forecast_summary(),
            "forecasts": sorted(self.data["forecasts"])[-8:],
            "fresh": {"day": level[0].isoformat(), "night_day_evening": list(level[1])} if level else None,
            "tariff_tail_from": cut.isoformat() if cut else None,
            "coming": {
                day: {key: round(sum(values) / len(values), 3) if values else None for key, values in rows.items()}
                for day, rows in days.items()
            },
        }

    def _forecast_summary(self) -> dict[str, Any]:
        """The forecast's error before and after the correction, and the correction, for the support file."""
        quality = self.forecast_quality(dt_util.now())
        return {key: quality[key] for key in ("days", "hours", "raw", "fixed", "leads", "errors", "correction")}

    def replay_inputs(self, now: datetime) -> dict[str, Any] | None:
        """What the week plan is played over: the cars at one charger, their days, their hours at home, the prices."""
        groups = self.groups()
        group = next((g for g in groups if len(g) > 1), groups[0] if groups else [])
        today = dt_util.as_local(now).date()
        start, end = self.window
        cars = []
        for vehicle in group:
            days = self.data["days"].get(vehicle.vehicle_id) or {}
            if len(days) < RIPE_DAYS or not vehicle.capacity:
                return None
            base, slope = efficiency(days)
            # The replay reads a weekday's row (weekplan.replay): the weeks together.
            share = self.home_hours(vehicle.vehicle_id, now, parity=False) or [
                [1.0 if (start <= h < end if start < end else h >= start or h < end) else 0.0 for h in range(24)]
                for _ in range(7)
            ]
            target = number(vehicle.settings.get(SET_TARGET_SOC)) or 80.0
            cars.append(
                {
                    "id": vehicle.vehicle_id,
                    "capacity": vehicle.capacity,
                    "power": max(0.5, self.household.vehicle_power(vehicle)),
                    "minimum": (number(vehicle.settings.get(SET_MIN_SOC)) or 0.0) / 100 * vehicle.capacity,
                    "target": target / 100 * vehicle.capacity,
                    "used": {key: float(day.get("used") or 0.0) for key, day in days.items()},
                    "history": needs(days, base, slope),
                    "share": share,
                }
            )
        if not cars:
            return None
        return {
            "cars": cars,
            "prices": {**self.data["spot"], **self.data["prices"]},
            "styles": [dict(style) for style in self.styles()],
            "today": today,
            "first": datetime.combine(today - timedelta(days=STEP_DAYS - 1), datetime.min.time()) + timedelta(hours=12),
            "days": STEP_DAYS - 2,
            "window": self.window,
        }

    async def _async_runs(self, now: datetime) -> None:
        """Once a day, in the background: the week plan over the last 90 days at every step."""
        today = dt_util.as_local(now).date()
        if self._runs[0] == today or self._running:
            return
        inputs = self.replay_inputs(now)
        if inputs is None:
            return
        self._running = True
        try:
            runs = await self.hass.async_add_executor_job(replay_steps, inputs)
        finally:
            self._running = False
        self._runs = (today, runs)

    def week_brief(self) -> dict[str, Any]:
        """The week plan in short, for the home screen and the cars: each car's charges and its stay."""
        week = self.week
        if not week:
            return {}
        keep = (
            "charges",
            "target",
            "deadline",
            "stay",
            "steer",
            "short",
            "full_at",
            "cost",
            "soc",
            "learning",
            "leaves",
            "typical",
        )
        cars = self.week_live().get("cars") or {}
        return {
            "at": week.get("at"),
            "start": week.get("start"),
            "groups": week.get("groups"),
            "cars": {vid: {key: car.get(key) for key in keep} for vid, car in cars.items()},
        }

    def week_live(self) -> dict[str, Any]:
        """The week plan as the screens get it: its charges are the periods the charger follows (2.5.0b104: laid out
        once, when the plan is made)."""
        return self.week

    def _periods(
        self, vehicle: Vehicle, car: Mapping[str, Any], start: datetime, now: datetime, prices: Sequence[Any]
    ) -> list[dict[str, Any]]:
        """Each charge of the week plan as the periods it is charged in: the stay the car is in as laid out for the
        charger (``laid``), later stays laid out in quarters the same way."""
        capacity = vehicle.capacity or 0.0
        power = max(0.5, self.household.vehicle_power(vehicle))
        rate = self._rate(vehicle, power, capacity)
        kwh, typical = car.get("kwh") or [], car.get("typical") or []
        deadline = dt_util.parse_datetime(str(car["deadline"])) if car.get("deadline") else None

        def price_at(moment: datetime) -> float | None:
            index = int((moment - start).total_seconds() // 3600)
            return number(prices[index]) if 0 <= index < len(prices) else None

        stay = car.get("laid") or {}
        out: list[dict[str, Any]] = []

        def share(charge: Mapping[str, Any], pieces: Sequence[tuple[datetime, datetime]], base: float | None) -> None:
            """The charge as the periods it is charged in: each with its own time, hours, energy and level."""
            total = sum((end - begin).total_seconds() for begin, end in pieces) or 1.0
            level = number(charge.get("level"))
            done = 0.0
            run: Any = charge.get("run", charge.get("from"))
            last: datetime | None = None
            for begin, end in pieces:
                part = (end - begin).total_seconds() / total
                done += part
                # Periods far apart are charges of their own (2.5.2b2): a stay's 07.00-07.45 on Sunday and
                # 04.00-04.30 on Monday were told as one charge "07.00-04.30".
                if last is not None and begin - last > CHARGE_GAP:
                    run = int((begin - start).total_seconds() // 3600)
                last = end
                out.append(
                    {
                        **charge,
                        # The periods of one charge share it: the screens tell them as one (rule 5; 2.5.0b104), when
                        # they are within a few hours of each other (one night).
                        "run": run,
                        "start": begin.isoformat(),
                        "end": end.isoformat(),
                        "from": int((begin - start).total_seconds() // 3600),
                        "to": int(-((start - end).total_seconds() // 3600)),
                        "kwh": round(float(charge.get("kwh") or 0.0) * part, 1),
                        "cost": round(float(charge.get("cost") or 0.0) * part, 2),
                        "level": (
                            level
                            if level is None or base is None or done >= 1 - 1e-9
                            else round(base + (level - base) * done, 1)
                        ),
                    }
                )

        def whole(charge: Mapping[str, Any]) -> list[tuple[datetime, datetime]]:
            return [(start + timedelta(hours=int(charge["from"])), start + timedelta(hours=int(charge["to"])))]

        own: list[Mapping[str, Any]] = []
        for charge in car.get("charges") or []:
            first, last = int(charge["from"]), int(charge["to"])
            begin = start + timedelta(hours=first)
            if deadline is not None and begin < deadline:
                own.append(charge)  # of the stay the car is in: the car's plan itself, below
                continue
            parts = [
                (start + timedelta(hours=hour), float(kwh[hour]))
                for hour in range(first, last)
                if hour < len(kwh) and kwh[hour] > 0
            ]
            before = number(typical[first - 1]) if 0 < first <= len(typical) else number(car.get("soc"))
            laid = lay_out(
                parts,
                max(now, begin),
                soc=(before or 0.0) / 100 * capacity,
                power=power,
                rate=rate,
                price_at=price_at,
                continuous=vehicle.plan_continuous,
                latest=start + timedelta(hours=last),
                # At its share of a supply limit, hour by hour (rule 0's supply paragraph), as the stay it is in.
                power_at=self._share_at(car, start),
            )
            share(charge, laid.segments or whole(charge), before)
        pieces = [
            (opens, closes)
            for first, last in stay.get("segments") or []
            if (opens := dt_util.parse_datetime(str(first))) is not None
            and (closes := dt_util.parse_datetime(str(last))) is not None
        ]
        if deadline is not None and pieces:
            # The stay the car is in: the periods the charger follows.
            shown: Mapping[str, Any] = own[-1] if own else {"why": WHY_NEED, "guess": False}
            cost, grid = number(stay.get("cost")) or 0.0, number(stay.get("grid_kwh")) or 0.0
            share(
                {
                    **shown,
                    "kwh": round(number(stay.get("battery_kwh")) or 0.0, 1),
                    "cost": round(cost, 2),
                    "price": round(cost / grid, 3) if cost and grid else shown.get("price"),
                    "level": number(stay.get("end_soc")),
                },
                pieces,
                number(stay.get("soc")),
            )
        else:
            for charge in own:
                share(charge, whole(charge), None)
        return sorted(out, key=lambda item: item["start"])

    def detail(self) -> dict[str, Any]:
        """What the panel draws: each car's days and week, the trips, and the ledger."""
        today = dt_util.now().date()
        cars = {}
        for vehicle in self.household.vehicles.values():
            days = self.data["days"].get(vehicle.vehicle_id) or {}
            base, slope = efficiency(days)
            history = needs(days, base, slope)
            car = CarOutlook(
                vehicle.vehicle_id,
                0.0,
                vehicle.capacity or 1.0,
                0.0,
                history,
                today,
                parity=self.parity(vehicle.vehicle_id),
            )
            tested, held = backtest(history, today)
            cars[vehicle.vehicle_id] = {
                "kwh_km": base,
                "cold": slope,
                "week": [
                    {"p50": round(car.need(ahead, 0.5), 1), "p90": round(car.need(ahead, 0.9), 1)}
                    for ahead in sorted(range(7), key=lambda ahead: (today + timedelta(days=ahead)).weekday())
                ],
                "days": {day: days[day] for day in sorted(days)[-90:]},
                "needs": {day.isoformat(): round(value, 1) for day, value in history[-90:]},
                "backtest": tested,
                "calibration": held,
            }
        start, end = self.window
        prices = {**self.data["spot"], **self.data["prices"]}
        price_days = {}
        for key in sorted(prices)[-PRICE_DAYS_SHOWN:]:
            known = [price for price in prices[key] if price is not None]
            price_days[key] = {
                "night": night_price(prices, date.fromisoformat(key), start, end),
                "mean": round(sum(known) / len(known), 4) if known else None,
                "own": key in self.data["prices"],
            }
        sums = [[[0.0, 0] for _ in range(24)] for _ in range(7)]
        for key, hours in prices.items():
            weekday = date.fromisoformat(key).weekday()
            for hour, price in enumerate(hours[:24]):
                if price is not None:
                    sums[weekday][hour][0] += price
                    sums[weekday][hour][1] += 1
        rhythm = [[round(total / count, 3) if count else None for total, count in row] for row in sums]
        now = dt_util.now()
        every = self.household.price_slots(now, week=True)
        # A car whose map is hidden: no tracker to read positions from, and none of its trips.
        hidden = {vid for vid, vehicle in self.household.vehicles.items() if vehicle.hide_map}
        summary = self.summary()
        # How often each car is home at each hour, the week's days together: Learning's chart of the cars' day. Only
        # here, for the panel: the support file has the summary, without it.
        for vid, car in summary["cars"].items():
            share = self.home_hours(vid, now, parity=False)
            car["home"] = (
                [round(sum(row[hour] for row in share) / len(share), 2) for hour in range(24)]
                if share and vid not in hidden
                else None
            )
        for vid in hidden:
            car = summary["cars"].get(vid)
            if car is not None:
                summary["cars"][vid] = {**car, "sources": {**car["sources"], "tracker": None}, "hide_map": True}
        return {
            **summary,
            # The week plan: hour by hour for every car, and at every step of how careful.
            "week": self.week_live(),
            # The week plan played over the last 90 days at every step (empty until it has been, once a day).
            "runs": self._runs[1],
            "detail": cars,
            # The night's price and the day's mean, for each of the days the panel draws (or simulates on).
            "price_days": price_days,
            # The mean price of each hour of each weekday (Monday first), over the days kept.
            "rhythm": rhythm,
            # Each hour's price of the last three weeks, for the timeline.
            "price_hours": {key: prices[key] for key in sorted(prices)[-PRICE_HOURS_SHOWN:]},
            "errors": self.forecast_quality(now)["errors"],
            # Insight's learning of the price forecast: its error before and after the correction (2.5.2b1).
            "forecast": self.forecast_quality(now),
            # Every price from now on, the forecast past the published ones included (the panel's own go to tomorrow).
            "ahead": [
                {"start": slot.start.isoformat(), "price": slot.price, "forecast": slot.forecast, "raw": raw.price}
                for slot, raw in zip(self.corrected(every, now), every, strict=True)
                if slot.end > now
            ],
            "trips": [trip for trip in self.data["trips"] if trip.get("vehicle") not in hidden][-200:],
            # How careful, step by step: fitted to the cars' own days, the panel plays the same.
            "styles": self.styles(),
            "ledger": {day: self.data["ledger"][day] for day in sorted(self.data["ledger"])[-30:]},
        }


def replay_steps(inputs: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The week plan over the days gone by at each step: run in the background, it reads nothing else."""
    out = []
    today = inputs["today"]
    for style in inputs["styles"]:
        cars = [
            {
                **car,
                "hard": [quantile(car["history"], wd, style["level"], today) or 0.0 for wd in range(7)],
                "typical": [quantile(car["history"], wd, style["rest"], today) or 0.0 for wd in range(7)],
                "home": [[share >= style["level"] - 1e-9 for share in row] for row in car["share"]],
            }
            for car in inputs["cars"]
        ]
        out.append(replay(cars, inputs["prices"], inputs["first"], inputs["days"], style, window=inputs.get("window")))
    return out


def share_from_states(rows: Sequence[tuple[datetime, str]], start: datetime, end: datetime) -> list[list[float]] | None:
    """How often a tracker said "home" at each hour of each weekday (Monday first), from its states in order.

    None until every weekday has been seen.
    """
    if not rows:
        return None
    rows = sorted(rows)
    home = [[0] * 24 for _ in range(7)]
    seen = [[0] * 24 for _ in range(7)]
    index = 0
    state: str | None = None
    moment = dt_util.as_local(start).replace(minute=30, second=0, microsecond=0)
    while moment < end:
        while index < len(rows) and rows[index][0] <= moment:
            state = rows[index][1]
            index += 1
        if state is not None and state not in ("unknown", "unavailable"):
            seen[moment.weekday()][moment.hour] += 1
            home[moment.weekday()][moment.hour] += state == "home"
        moment += timedelta(hours=1)
    if any(not any(row) for row in seen):
        return None
    return [[home[wd][h] / seen[wd][h] if seen[wd][h] else 1.0 for h in range(24)] for wd in range(7)]
