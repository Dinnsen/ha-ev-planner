"""The Lab on EV Planner's page: the real planning code, run on a household made up for the page.

    run(scenario: dict) -> dict

Pure Python, no Home Assistant: it runs here (the tests, ``make_grid.py``, which plans the page's grid of households
ahead) and, only if a visitor asks for it, in the browser under Pyodide. The planning is EV Planner's own, from
copies of the released modules in ``py/evp/`` (``bundle.py`` makes them; a test checks they equal the originals):

- ``rules.plan_vehicle``: each car's own plan, the cheapest quarters to its target by its ready-by time
  (``rules.next_deadline``; a Fast day's own target).
- ``supply.plan_supply``: the cars behind one fuse planned together, the house first (``supply.HouseForecast``
  learned from a meter, else the reserve), and with a meter and the guard the live current shared by
  ``supply.share_room`` (the plan only starts and stops the cars).
- ``weekplan.plan_week`` (Insight's week plan) from the cars' km per day, laid out in quarters by
  ``quarters.lay_out`` for the stay the car is in, as Insight hands it on. Behind the main fuse each car is planned at
  its share of the room in each hour (``share.plan_shared``, rule 41) and laid out at it, and the joint plan counts a
  steered car as ``SupplyControl.shared_car`` does (2.5.2b44).

Every run plans the week twice, without Insight and with it, and the Result has both side by side: tonight
(``tonight`` / ``tonight_with``, and each quarter's amps in ``slots[].cars`` / ``slots[].cars_with``), the week
(``week.without`` / ``week.with``), the difference (``saving``) and the app's state for each (``app`` / ``app_with``).

What is made up here, and said so on the page: the prices (example profiles), the house's draw (from three
numbers), the cars' days (km per day, home from a fixed time), and who is in a charger: a car alone at a charger is
in it whenever it is home; cars sharing a charger take turns as the household would move the cable (``_cable``). With
Insight the household follows its lead: it answers the evening question as Insight proposes ("Jeg sætter X i", rule 2)
and moves the cable as the week plan has it.
The week is simulated a quarter at a time: the plans are made again every hour and when a car comes home (the
week plan every three hours, and when a car's periods from it are over before its target), as EV Planner makes
them again on changes. Insight's step is its default (careful 6 of 10); a hard day is the km entered times
``HARD_DAY``, as Insight would learn it from the car's own days.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, time, timedelta
import json
import math
from pathlib import Path
import sys
from typing import Any

HERE = Path(__file__).resolve().parent
for _path in (HERE, HERE / "py"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from evp import planner, quarters, rules, share, supply, weekplan  # noqa: E402
from lab_app import app_state  # noqa: E402

VERSION = 2
QUARTER = timedelta(minutes=15)
HOUR = timedelta(hours=1)
WEEK_QUARTERS = 7 * 96
TONIGHT_UNTIL = time(10)  # the night shown: from the start to 10:00 the next morning
WEEKDAYS = rules.WEEKDAYS

# The household's defaults where the scenario says nothing (as EV Planner's own defaults).
RESERVE_A = 6.0  # the house without a meter (DEFAULT_SUPPLY_RESERVE)
MARGIN_A = 1.0  # what the guard keeps free (DEFAULT_SUPPLY_MARGIN)
PLAN_MARGIN_A = 2.0  # what the joint plan leaves free under the limit with the guard (supply_control.PLAN_MARGIN)
MAX_AMPS = 32.0
INSIGHT_WINDOW = (21, 7)  # the night the cable is not moved in (Insight's default)
QUESTION = time(19, 30)  # the evening question's time (Insight's evening message, its default)
HANDOVER = 20  # the hour the week plan counts the cable as moved from: the question's time rounded up (_handover_hour)
STYLE = {
    "level": 0.90,
    "reserve": 0.10,
    "rest": 0.5,
    "every": False,
}  # Insight's default step (insight_model.STYLES[6])
HARD_DAY = 1.2  # a hard day takes this much more than the km entered (Insight learns it from the car's own days)
DEFAULT_KWH_100 = 17.0
DEFAULT_HOME = "16:00"
HEAT_PUMP_A = 3.5  # a heat pump's draw on the busiest phase while it runs
HISTORY_DAYS = supply.FORECAST_DAYS  # the meter's days the house forecast is learned from

_DATA: dict[str, Any] = {}


def _data(name: str) -> Any:
    if name not in _DATA:
        _DATA[name] = json.loads((HERE / "data" / f"{name}.json").read_text(encoding="utf-8"))
    return _DATA[name]


def profiles() -> list[str]:
    """The names of the price profiles shipped."""
    return list(_data("prices")["profiles"])


# ----------------------------------------------------------------------
# The scenario


def _num(value: Any, default: float, low: float | None = None, high: float | None = None) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(out) or math.isinf(out):
        return default
    if low is not None:
        out = max(low, out)
    if high is not None:
        out = min(high, out)
    return out


def _hhmm(value: Any, default: str) -> time:
    return rules.parse_hhmm(value) or rules.parse_hhmm(default) or time(7)


@dataclass
class ChargerIn:
    cid: str
    name: str
    model: str | None
    max_kw: float
    phases: int
    control: bool  # its current can be set


@dataclass
class CarIn:
    vid: str
    name: str
    model: str | None
    capacity: float
    max_kw: float
    phases: int
    soc: float
    target: float
    departure: time
    home_at: time
    charger: ChargerIn
    km: dict[str, float]
    kwh_100: float
    min_soc: float
    fast: dict[str, float]
    first: bool  # set to come first
    plugged: bool = True  # in a charger (False: home, but not in a charger: it does not charge)
    name_en: str = ""  # the name in English (the name itself when not given)
    # Worked out
    use_phases: int = 3
    max_amps: float = 16.0
    power: float = 11.0

    def kwh(self, day: str) -> float:
        return self.km.get(day, 0.0) * self.kwh_100 / 100


@dataclass
class Scenario:
    start: datetime
    price_at: Callable[[datetime], float]
    price_name: str
    base_a: float
    evening_a: float
    heat_pump: bool
    fuse: float
    phases: int
    meter: bool
    guard: bool
    chargers: list[ChargerIn]
    cars: list[CarIn]
    notes: list[dict[str, str]] = field(default_factory=list)


def _prices(value: Any, start: datetime) -> tuple[Callable[[datetime], float], str]:
    """A price for each quarter: a named profile (Monday 00:00 on, by weekday) or the scenario's own list (from the
    start's midnight); both repeat after their end."""
    if isinstance(value, list) and value:
        values = [_num(v, 1.5, -5.0, 50.0) for v in value]
        base = start.replace(hour=0, minute=0, second=0, microsecond=0)

        def own(moment: datetime) -> float:
            index = int((moment - base).total_seconds() // 900)
            return values[index % len(values)]

        return own, "custom"
    table = _data("prices")["profiles"]
    name = value if isinstance(value, str) and value in table else next(iter(table))
    values = table[name]["quarters"]

    def named(moment: datetime) -> float:
        index = moment.weekday() * 96 + moment.hour * 4 + moment.minute // 15
        return float(values[index % len(values)])

    return named, name


def parse(scenario: Mapping[str, Any]) -> Scenario:
    raw_start = scenario.get("start")
    try:
        start = datetime.fromisoformat(str(raw_start))
    except ValueError:
        start = datetime.fromisoformat("2026-01-12T16:00:00+01:00")
    if start.tzinfo is None:
        start = start.replace(tzinfo=datetime.fromisoformat("2026-01-12T16:00:00+01:00").tzinfo)
    start = start.replace(minute=start.minute - start.minute % 15, second=0, microsecond=0)
    price_at, price_name = _prices(scenario.get("prices"), start)
    house = scenario.get("house") or {}
    supply_in = scenario.get("supply") or {}
    fuse = _num(supply_in.get("fuse_a"), 0.0, 0.0, 200.0)
    phases = 1 if int(_num(supply_in.get("phases"), 3)) == 1 else 3
    meter = bool(supply_in.get("meter"))
    out = Scenario(
        start=start,
        price_at=price_at,
        price_name=price_name,
        base_a=_num(house.get("base_a"), 3.0, 0.0, 60.0),
        evening_a=_num(house.get("evening_a"), 8.0, 0.0, 60.0),
        heat_pump=bool(house.get("heat_pump")),
        fuse=fuse,
        phases=phases,
        meter=meter,
        guard=bool(supply_in.get("guard")) and meter and fuse > 0,
        chargers=[],
        cars=[],
    )
    if supply_in.get("guard") and not out.guard:
        out.notes.append(
            {
                "da": "Vagten kræver en måler på huset og en hovedsikring: den er slået fra her.",
                "en": "The guard needs a meter on the house and a main fuse: it is off here.",
            }
        )
    chargers: dict[str, ChargerIn] = {}
    for index, item in enumerate(scenario.get("chargers") or []):
        if not isinstance(item, Mapping):
            continue
        cid = str(item.get("id") or f"c{index + 1}")
        chargers[cid] = ChargerIn(
            cid=cid,
            name=str(item.get("name") or cid)[:40],
            model=str(item["model"]) if item.get("model") else None,
            max_kw=_num(item.get("max_kw"), 11.0, 1.0, 22.0),
            phases=1 if int(_num(item.get("phases"), 3)) == 1 else 3,
            control=bool(item.get("current_control", True)),
        )
    for index, item in enumerate((scenario.get("cars") or [])[:4]):
        if not isinstance(item, Mapping):
            continue
        vid = str(item.get("id") or f"car{index + 1}")
        # No "charger" at all: the first charger. A charger of null (or one that is not there): not plugged in.
        wanted = item.get("charger") if "charger" in item else next(iter(chargers), None)
        charger = chargers.get(str(wanted)) if wanted is not None else None
        plugged = charger is not None
        if charger is None:
            charger = ChargerIn(f"-{vid}", "", None, 11.0, 3, True)  # a charger of its own that it is not in
        week: Mapping[str, Any] = item["week"] if isinstance(item.get("week"), Mapping) else {}
        fast: Mapping[str, Any] = item["fast"] if isinstance(item.get("fast"), Mapping) else {}
        car = CarIn(
            vid=vid,
            name=str(item.get("name") or vid)[:40],
            model=str(item["model"]) if item.get("model") else None,
            capacity=_num(item.get("capacity_kwh"), 60.0, 5.0, 200.0),
            max_kw=_num(item.get("max_ac_kw"), 11.0, 1.0, 22.0),
            phases=1 if int(_num(item.get("phases"), 3)) == 1 else 3,
            soc=_num(item.get("soc"), 40.0, 0.0, 100.0),
            target=_num(item.get("target"), 80.0, 10.0, 100.0),
            departure=_hhmm(item.get("departure"), "07:00"),
            home_at=_hhmm(item.get("home"), DEFAULT_HOME),
            charger=charger,
            km={day: _num(week.get(day), 0.0, 0.0, 1500.0) for day in WEEKDAYS},
            kwh_100=_num(item.get("kwh_per_100km"), _model_kwh(item.get("model")), 8.0, 40.0),
            min_soc=_num(item.get("min_soc"), 0.0, 0.0, 100.0),
            fast={day: _num(level, 0.0, 0.0, 100.0) for day, level in fast.items() if day in WEEKDAYS},
            first=item.get("priority") == "first",
            plugged=plugged,
            name_en=str(item.get("name_en") or item.get("name") or vid)[:40],
        )
        car.use_phases = min(car.phases, charger.phases, phases)
        amps = min(
            supply.amps_for(car.max_kw, car.phases),
            supply.amps_for(charger.max_kw, charger.phases),
            MAX_AMPS,
        )
        if fuse > 0:
            amps = min(amps, fuse)
        car.max_amps = float(max(6, round(amps)))
        car.power = supply.kw(car.max_amps, car.use_phases)
        out.cars.append(car)
    out.chargers = list(chargers.values())
    return out


def _model_kwh(model: Any) -> float:
    for car in _cars_table():
        if car.get("id") == model:
            return float(car.get("kwh_per_100km") or DEFAULT_KWH_100)
    return DEFAULT_KWH_100


def _cars_table() -> list[dict[str, Any]]:
    path = HERE.parent / "cars.json"
    if "cars" not in _DATA:
        try:
            _DATA["cars"] = json.loads(path.read_text(encoding="utf-8"))
        except OSError:
            _DATA["cars"] = []
    return list(_DATA["cars"])


# ----------------------------------------------------------------------
# The house


def _wobble(moment: datetime) -> float:
    """A little of what a real house does, the same every time for the same quarter (-0.5 to 0.5 A)."""
    key = moment.toordinal() * 96 + moment.hour * 4 + moment.minute // 15
    return ((key * 7919) % 11 - 5) / 10


def house_amps(sc: Scenario, moment: datetime) -> float:
    """What the house draws on its busiest phase in the quarter from ``moment`` (A)."""
    hour = moment.hour + moment.minute / 60
    base, top = sc.base_a, max(sc.base_a, sc.evening_a)
    extra = 0.0
    if 17 <= hour < 18:
        extra = (top - base) * (0.5 + 0.5 * (hour - 17))
    elif 18 <= hour < 19.5:
        extra = top - base
    elif 19.5 <= hour < 22:
        extra = (top - base) * (1 - (hour - 19.5) / 2.5) * 0.6
    elif 6.5 <= hour < 8:
        extra = (top - base) * 0.4
    amps = base + extra
    if sc.heat_pump:
        # Runs three quarters of each hour at night and in the morning, half of it in the day.
        quarter = moment.minute // 15
        night = hour < 9 or hour >= 21
        if quarter != (moment.hour % 4) and (night or quarter % 2 == 0):
            amps += HEAT_PUMP_A
    return max(0.0, round(amps + _wobble(moment) * (1 if base > 0.6 else 0), 2))


def house_forecast(sc: Scenario) -> supply.HouseForecast:
    """What a meter has taught EV Planner about the house: the hourly mean of each of the last 14 days."""
    forecast = supply.HouseForecast()
    first = sc.start.replace(hour=0, minute=0) - timedelta(days=HISTORY_DAYS)
    for day in range(HISTORY_DAYS):
        midnight = first + timedelta(days=day)
        slots = [_slot(sc, midnight + QUARTER * q) for q in range(96)]
        cheap = supply.cheap_hours(_hourly(slots))
        for hour in range(24):
            moment = midnight + timedelta(hours=hour)
            values = [house_amps(sc, moment + QUARTER * q) for q in range(4)]
            # Not every day is the same: some a little busier.
            spread = 0.9 + 0.2 * (((day * 31 + hour * 17) % 13) / 12)
            forecast.add(hour, moment in cheap, sum(values) / 4 * spread)
    return forecast


# ----------------------------------------------------------------------
# Prices


def _slot(sc: Scenario, moment: datetime) -> planner.PriceSlot:
    return planner.PriceSlot(moment, moment + QUARTER, round(sc.price_at(moment), 4))


def _slots(sc: Scenario, begin: datetime, end: datetime) -> list[planner.PriceSlot]:
    moment = begin.replace(minute=begin.minute - begin.minute % 15, second=0, microsecond=0)
    out = []
    while moment < end:
        out.append(_slot(sc, moment))
        moment += QUARTER
    return out


def _hourly(slots: Sequence[planner.PriceSlot]) -> list[planner.PriceSlot]:
    """The hours of ``slots`` at their mean price (for the cheap hours of a day, as the meter's history has them)."""
    hours: dict[datetime, list[float]] = {}
    for slot in slots:
        hours.setdefault(slot.start.replace(minute=0), []).append(slot.price)
    return [planner.PriceSlot(start, start + HOUR, sum(v) / len(v)) for start, v in hours.items()]


def published_until(now: datetime) -> datetime:
    """Day-ahead prices: tomorrow's come at 13:00."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight + timedelta(days=2 if now.hour >= 13 else 1)


# ----------------------------------------------------------------------
# The cars' days


def _at(day: datetime, moment: time) -> datetime:
    return day.replace(hour=moment.hour, minute=moment.minute, second=0, microsecond=0)


def is_home(car: CarIn, moment: datetime, start: datetime) -> bool:
    """Home, except from its departure to its time home on a day it drives (today's drive is done at the start)."""
    day = WEEKDAYS[moment.weekday()]
    if car.km.get(day, 0.0) <= 0:
        return True
    leave, back = _at(moment, car.departure), _at(moment, car.home_at)
    if back <= leave:
        return True
    if moment.date() == start.date() and start >= back:
        return True
    if moment.date() == start.date() and leave < start < back:
        # The scenario starts while it is out: it comes home at its time.
        return not moment < back
    return not leave <= moment < back


# ----------------------------------------------------------------------
# One run of the week


@dataclass
class CarState:
    car: CarIn
    soc: float  # %
    home: bool = True
    target: float = 0.0  # the plan's target now (%)
    deadline: datetime | None = None
    segments: list[tuple[datetime, datetime]] = field(default_factory=list)  # its own plan
    plan: rules.VehiclePlan | None = None
    plan_error: str | None = None
    week_target: float | None = None  # Insight's target for the stay
    week_why: str | None = None
    departures: list[dict[str, Any]] = field(default_factory=list)
    cabled: bool = False  # in its charger now (a charger shared by several cars has one of them in it)


@dataclass
class Quarter:
    t: datetime
    price: float
    house: float
    cars: dict[str, float]
    planned: dict[str, float]


@dataclass
class Run:
    quarters: list[Quarter]
    states: dict[str, CarState]
    tonight_plans: dict[str, dict[str, Any]]
    supply_plan: supply.SupplyPlan | None
    forecast_at: dict[datetime, float]
    short: dict[str, float]
    cable: dict[str, str | None] = field(default_factory=dict)  # the car in each charger at the start


def _known(sc: Scenario, now: datetime, until: datetime | None = None) -> list[planner.PriceSlot]:
    end = published_until(now)
    if until is not None:
        end = max(end, until)
    return _slots(sc, now, end)


def _own_plan(sc: Scenario, state: CarState, now: datetime, blocked: list[dict[str, datetime]]) -> None:
    """Without Insight: the cheapest quarters to the target by the next ready-by time (a Fast day's own target)."""
    car = state.car
    deadline = rules.next_deadline(now, default=car.departure, use_default=True, schedule={})
    target = car.target
    if deadline is not None:
        day = WEEKDAYS[deadline.weekday()]
        if car.fast.get(day):
            target = car.fast[day]
    state.target, state.deadline = target, deadline
    state.segments, state.plan, state.plan_error = [], None, None
    try:
        plan = rules.plan_vehicle(
            _known(sc, now),
            rules.Car(soc=state.soc, target=target, capacity=car.capacity, power=car.power),
            rules.Rules(min_soc=car.min_soc),
            now,
            deadline=deadline,
            blocked=blocked,
        )
    except planner.PlanError as err:
        state.plan_error = err.key
        return
    state.plan = plan
    state.segments = [(seg["start"], seg["end"]) for seg in plan.segments]


def _week_hours(sc: Scenario, now: datetime) -> tuple[list[weekplan.Hour], list[int]]:
    """The coming week hour by hour, as Insight has it: published prices, then the forecast (the profile itself,
    with the forecast's usual error the further ahead)."""
    first = now.replace(minute=0, second=0, microsecond=0)
    known_to = published_until(now)
    hours, day_of = [], []
    for index in range(weekplan.HOURS):
        start = first + timedelta(hours=index)
        price = sum(sc.price_at(start + QUARTER * q) for q in range(4)) / 4
        share = 1.0 if index else max(0.05, 1 - (now - first).total_seconds() / 3600)
        ahead = (start.date() - now.date()).days
        if start < known_to:
            hour = weekplan.Hour(start, round(price, 4), "known", 0.0, share)
        else:
            error = (0.10, 0.17, 0.24, 0.31, 0.38, 0.45)[min(max(ahead - 1, 0), 5)]
            hour = weekplan.Hour(start, round(price, 4), "forecast", error, share)
        hours.append(hour)
        day_of.append(ahead)
    return hours, day_of


def _week_car(sc: Scenario, state: CarState, hours: Sequence[weekplan.Hour], day_of: Sequence[int]) -> weekplan.WeekCar:
    car = state.car
    span = max(day_of) + 2
    today = hours[0].start.date()
    hard, typical, required = [], [], []
    for day in range(span):
        date = today + timedelta(days=day)
        name = WEEKDAYS[date.weekday()]
        kwh = car.kwh(name)
        if day == 0 and not (hours[0].start < _at(hours[0].start, car.departure)):
            kwh = 0.0  # today's driving is done (rule 9: only the rest of today counts)
        hard.append(kwh * HARD_DAY)
        typical.append(kwh)
        required.append(min(100.0, car.fast.get(name, 0.0)) / 100 * car.capacity)
    home = [is_home(car, hour.start, sc.start) for hour in hours]
    if state.home:
        home[0] = True
    preferred = [car.target / 100 * car.capacity] * len(hours)
    ready = None
    if any(required):
        # A Fast day's target is asked of its ready-by time: the first departure of that day.
        ready = [
            index > 0 and home[index - 1] and not home[index] and required[day_of[index]] > 0
            for index in range(len(hours))
        ]
    return weekplan.WeekCar(
        vehicle_id=car.vid,
        capacity=car.capacity,
        soc=state.soc / 100 * car.capacity,
        power=car.power,
        minimum=car.min_soc / 100 * car.capacity,
        preferred=preferred,
        hard=hard,
        typical=typical,
        reserve=STYLE["reserve"] * car.capacity,
        home=home,
        required=required if ready is not None else None,
        ready=ready,
        plugged=state.home and state.cabled,
    )


def _flat(power: float) -> Callable[[float], float]:
    """What an hour puts in the battery at any level: the charger's power (the speed estimated from it)."""

    def rate(_level: float) -> float:
        return power

    return rate


def _share_at(supply_kw: Sequence[float] | None, start: datetime) -> Callable[[datetime], float] | None:
    """The car's share of the supply limit in the hour from a moment (kW), as ``Insight._share_at``; None without."""
    if not supply_kw:
        return None
    values = list(supply_kw)

    def at(moment: datetime) -> float:
        index = int((moment - start).total_seconds() // 3600)
        return values[index] if 0 <= index < len(values) else values[-1]

    return at


def _room(sc: Scenario, hours: Sequence[weekplan.Hour], forecast: supply.HouseForecast | None) -> list[float]:
    """The amps the cars may have in all in each hour of the week, as ``Insight._supply_rooms``: the limit, less the
    margin the joint plan leaves (with the guard) and the house as the joint plan has it (no guest here)."""
    limit = sc.fuse - (max(MARGIN_A, PLAN_MARGIN_A) if sc.guard else 0.0)
    slots = [planner.PriceSlot(hour.start, hour.start + HOUR, hour.price or 0.0) for hour in hours]
    cheap = supply.cheap_hours(slots)
    return [
        max(0.0, limit - (forecast.predict(slot.start.hour, slot.start in cheap, RESERVE_A) if forecast else RESERVE_A))
        for slot in slots
    ]


def _tonight_key(window: Sequence[int | None] | None) -> int | None:
    return next((key for key in window if key is not None), None) if window else None


def _proposed(
    cars: Sequence[weekplan.WeekCar],
    hours: Sequence[weekplan.Hour],
    day_of: Sequence[int],
    window: Sequence[int | None] | None,
    holder: str,
) -> str | None:
    """The car the evening question asks to have put in the charger tonight, as ``Insight._proposal``: the nights in
    turn as if the cable were moved, and the car without the cable that then charges the most in tonight's stay while
    the car in the charger is home (over 0.5 kWh). None: no question."""
    if not window or window[0] is not None:
        return None  # the night has begun: the cable is not moved
    tonight = _tonight_key(window)
    if tonight is None:
        return None
    span = [index for index, key in enumerate(window) if key == tonight]
    weeks = weekplan.plan_week(cars, hours, day_of, window=window, holder=holder, keep=True, swap=HANDOVER)
    mine = next((car for car in cars if car.vehicle_id == holder), None)
    if mine is None:
        return None

    def stay(car: weekplan.WeekCar) -> list[int]:
        leave = weekplan.stay_end(car.home, span[-1])
        return [index for index in range(leave if leave is not None else len(hours)) if mine.home[index]]

    kwh, vid = max(
        ((sum(weeks[car.vehicle_id].charge[index] for index in stay(car)), car.vehicle_id) for car in cars),
        key=lambda item: item[0],
        default=(0.0, holder),
    )
    return vid if kwh > 0.5 and vid != holder else None


def _week_plan(
    sc: Scenario,
    states: Mapping[str, CarState],
    now: datetime,
    forecast: supply.HouseForecast | None = None,
    answers: dict[str, dict[int, str]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Insight's week plan for every charger's cars, and what it hands on for the stay each car is in.

    As ``Insight.make_week`` with "let the week plan steer" on (2.5.2b44):
    - At a shared charger the household answers the evening question as Insight proposes ("Jeg sætter X i", rule 2):
      until it is asked (at 19.30, or later that evening when a plan is made) the car in the charger keeps tonight
      (``wait``), and the nights after are shared in turn from the question's hour (``swap``); answered, tonight is
      X's. The household moves the cable as the week plan has it (``_cable``). ``answers``: each charger's answered
      night (the evening's date as ``weekplan.stretches`` has it), kept from plan to plan.
    - Behind the main fuse (rule 41) each car is planned at its share of the room in each hour, across the chargers
      (``share.plan_shared``), and each stay is laid out at those shares (``power_at``), as ``Insight._lay_stay``.
    """
    hours, day_of = _week_hours(sc, now)
    answers = answers if answers is not None else {}
    out: dict[str, dict[str, Any]] = {}
    groups: dict[str, list[CarState]] = {}
    for state in states.values():
        if state.car.plugged:
            groups.setdefault(state.car.charger.cid, []).append(state)
    window = weekplan.stretches(hours, INSIGHT_WINDOW)
    tonight = _tonight_key(window)
    built: list[tuple[str, list[CarState], list[weekplan.WeekCar], str | None]] = []
    for cid, group in groups.items():
        cars = [_week_car(sc, state, hours, day_of) for state in group]
        holder = next((state.car.vid for state in group if state.home and state.cabled), None)
        built.append((cid, group, cars, holder))

    def plan(at: int, cars: list[weekplan.WeekCar]) -> dict[str, weekplan.CarWeek]:
        cid, _group, _cars, holder = built[at]
        swapped = {key: vid for key, vid in (answers.get(cid) or {}).items() if window and key in window}
        answered = holder is not None and len(cars) > 1 and bool(swapped)
        return weekplan.plan_week(
            cars,
            hours,
            day_of,
            window=window,
            holder=holder,
            owners=swapped if answered else {},
            keep=True,
            swap=HANDOVER,
            wait=not answered,
        )

    def made() -> tuple[dict[str, weekplan.CarWeek], list[list[weekplan.WeekCar]]]:
        if sc.fuse <= 0:
            weeks: dict[str, weekplan.CarWeek] = {}
            for at, (_cid, _group, cars, _holder) in enumerate(built):
                weeks.update(plan(at, cars))
            return weeks, [cars for _cid, _group, cars, _holder in built]
        sharers = {
            car.vehicle_id: share.Sharer(
                at, supply.amps_for(car.power, state.car.use_phases), state.car.use_phases, state.car.charger.control
            )
            for at, (_cid, group, cars, _holder) in enumerate(built)
            for car, state in zip(cars, group, strict=True)
        }
        weeks, caps = share.plan_shared(
            [cars for _cid, _group, cars, _holder in built], sharers, _room(sc, hours, forecast), hours, plan
        )
        return weeks, [
            [replace(car, supply=caps.get(car.vehicle_id)) for car in cars] for _cid, _group, cars, _holder in built
        ]

    weeks, capped = made()
    if tonight is not None and _at(now, QUESTION) <= now and window and window[0] is None:
        # The evening question (rule 2), once an evening for a charger: the household answers it as proposed.
        asked = False
        for (cid, _group, _cars, holder), cars in zip(built, capped, strict=True):
            if holder is None or len(cars) < 2 or tonight in (answers.get(cid) or {}):
                continue
            if (car_x := _proposed(cars, hours, day_of, window, holder)) is not None:
                answers.setdefault(cid, {})[tonight] = car_x  # "Jeg sætter X i"
                asked = True
        if asked:
            weeks, capped = made()
    for (_cid, group, _cars, _holder), cars in zip(built, capped, strict=True):
        for car, state in zip(cars, group, strict=True):
            week = weeks[car.vehicle_id]
            out[car.vehicle_id] = {"week": week, "car": car, "hours": hours}
            if not state.home:
                continue
            leave = weekplan.stay_end(car.home, 0)
            stay = range(leave if leave is not None else len(hours))
            charged = [h for h in stay if week.charge[h] > 1e-6]
            parts = [(hours[h].start, week.charge[h]) for h in charged]
            power = state.car.power
            laid = quarters.lay_out(
                parts,
                now,
                soc=car.soc,
                power=power,
                rate=_flat(power),
                price_at=lambda moment: sc.price_at(moment),
                latest=hours[leave].start if leave is not None else None,
                power_at=_share_at(car.supply, hours[0].start),
            )
            target = max(week.soc_typical[h] for h in charged) / car.capacity * 100 if charged else state.soc
            whys = [week.why[h] for h in charged if week.why[h]]
            deadline = hours[leave].start if leave is not None else None
            if deadline is not None:
                # The week plan has hours; the car leaves at its own time in or just before that hour (07:45, not 08:00).
                own = _at(deadline, state.car.departure)
                if deadline - HOUR <= own <= deadline:
                    deadline = own
            out[car.vehicle_id].update(
                {
                    "segments": laid.segments,
                    "target": min(100.0, target),
                    "deadline": deadline,
                    "why": next((why for why in weekplan.ORDER if why in whys), None),
                    # What each of its hours takes from the grid (kWh) behind the fuse, from the part of the hour
                    # left (the brief's "grid", ``Insight.week_grid``; the Lab's cars charge at a flat rate).
                    "grid": [
                        (
                            hours[h].start + HOUR * (1 - hours[h].share),
                            hours[h].start + HOUR,
                            week.charge[h] / share.ratio(car, week, h),
                        )
                        for h in charged
                    ]
                    if car.supply is not None
                    else None,
                }
            )
    return out


def _week_grid(rows: Sequence[tuple[datetime, datetime, float]] | None) -> Callable[[planner.PriceSlot], float] | None:
    """What the week plan has the car take from the grid in a slot (kWh), as ``Insight.week_grid``."""
    if not rows:
        return None

    def grid(slot: planner.PriceSlot) -> float:
        return sum(
            kwh
            * max(0.0, (min(slot.end, finish) - max(slot.start, begin)).total_seconds())
            / (finish - begin).total_seconds()
            for begin, finish, kwh in rows
            if finish > begin
        )

    return grid


def _shared(
    sc: Scenario,
    states: Mapping[str, CarState],
    now: datetime,
    forecast: supply.HouseForecast | None,
    steer: bool,
    week: Mapping[str, dict[str, Any]] | None = None,
) -> supply.SupplyPlan | None:
    """The joint plan under the fuse, as ``SupplyControl.replan`` makes it (``shared_car`` for each car).

    A car the week plan steers (``steer``, 2.5.2b44, rule 41) is counted at the energy itself, not rounded up to
    whole quarters, to its ready-by time (not an hour before), ``steady``, with the week's grid part of each hour
    (``week``: its rows from ``_week_plan``) and whole amps without the guard."""
    cars: list[supply.SharedCar] = []
    for state in states.values():
        car = state.car
        if not state.home or not state.cabled or not state.segments or state.soc >= state.target - planner.FULL_WITHIN:
            continue
        handed = (week or {}).get(car.vid) or {}
        exact = steer and "segments" in handed  # Insight.steers: the week plan handed the car its stay
        try:
            need = planner.charge_need(state.soc, state.target, car.capacity, car.power)
        except planner.PlanError:
            continue
        want = need.grid_kwh
        if exact and need.speed_pct_per_hour > 0:
            want = min(want, (state.target - state.soc) / need.speed_pct_per_hour * car.power)
        deadline = state.deadline
        if deadline is not None and not exact and deadline - supply.BUFFER > now:
            deadline -= supply.BUFFER
        given = list(state.segments)

        def avoid(slot: planner.PriceSlot, given: list[tuple[datetime, datetime]] = given) -> bool:
            # Steered: every hour of the stay the week plan did not give the car (Insight.not_for, rule 1).
            return steer and not any(slot.start < end and start < slot.end for start, end in given)

        cars.append(
            supply.SharedCar(
                car.vid,
                must_kwh=want,
                want_kwh=want,
                max_amps=car.max_amps,
                deadline=deadline,
                priority=0 if car.first else 1,
                phases=car.use_phases,
                adjustable=car.charger.control,
                avoid=avoid,
                steady=exact,
                week=_week_grid(handed.get("grid")) if exact else None,
                whole=not sc.guard,
            )
        )
    if not cars:
        return None
    deadlines = [car.deadline for car in cars if car.deadline is not None]
    horizon = max(deadlines) if len(deadlines) == len(cars) else now + timedelta(hours=24)
    slots = [slot for slot in _known(sc, now, horizon) if slot.start < horizon]
    if not slots:
        return None
    cheap = supply.cheap_hours(slots)
    limit = sc.fuse - (max(MARGIN_A, PLAN_MARGIN_A) if sc.guard else 0.0)

    def house(slot: planner.PriceSlot) -> float:
        if forecast is None:
            return RESERVE_A
        return forecast.predict(slot.start.hour, slot.start in cheap, RESERVE_A)

    return supply.plan_supply(slots, cars, now, limit=limit, house=house)


def _stalled(states: Mapping[str, CarState], week: Mapping[str, dict[str, Any]], now: datetime) -> bool:
    """A car at home whose week-plan periods are over, short of the stay's target: the plan is made again (Insight
    makes it again on every change; here every three hours, and then)."""
    for state in states.values():
        handed = week.get(state.car.vid) or {}
        if not state.home or "segments" not in handed:
            continue
        if not any(end > now for _begin, end in handed["segments"]) and state.soc < handed["target"] - 0.5:
            return True
    return False


def _in_night(moment: datetime) -> bool:
    """In the night the cable is not moved (Insight's night, and without Insight the car in the charger keeps it)."""
    return moment.hour >= INSIGHT_WINDOW[0] or moment.hour < INSIGHT_WINDOW[1]


def _night_end(moment: datetime) -> datetime:
    day = moment if moment.hour < INSIGHT_WINDOW[1] else moment + timedelta(days=1)
    return _at(day, time(INSIGHT_WINDOW[1]))


def _left(state: CarState, now: datetime, week: Mapping[str, dict[str, Any]] | None) -> list[tuple[datetime, datetime]]:
    """What is left of the car's plan from now: the week plan's periods with Insight, else its own plan's."""
    if week is not None:
        handed = week.get(state.car.vid) or {}
        return [(begin, end) for begin, end in handed.get("segments", []) if end > now]
    return [(begin, end) for begin, end in state.segments if end > now]


def _wants(state: CarState, now: datetime, week: Mapping[str, dict[str, Any]] | None) -> bool:
    """Whether the car would charge if it were in the charger."""
    if week is not None and "segments" in (week.get(state.car.vid) or {}):
        return bool(_left(state, now, week))
    return state.soc < state.car.target - 1


def _cable(
    states: Mapping[str, CarState],
    cable: dict[str, str | None],
    now: datetime,
    week: Mapping[str, dict[str, Any]] | None,
) -> bool:
    """Who is in each charger, as the household moves the cable (plan rule 2): the car in it keeps it while it has
    charging left, and always in the night; then it goes to a car at home that wants to charge (with Insight the one
    the week plan has first, without it the one that lacks the most). Whether anything moved."""
    moved = False
    groups: dict[str, list[CarState]] = {}
    for state in states.values():
        if state.car.plugged:
            groups.setdefault(state.car.charger.cid, []).append(state)
    for cid, group in groups.items():
        home = [state for state in group if state.home]
        holder = next((state for state in home if state.car.vid == cable.get(cid)), None)
        keep = holder is not None and (_in_night(now) or bool(_left(holder, now, week)) or len(home) == 1)
        if not keep:
            others = [state for state in home if _wants(state, now, week)]
            if others:
                if week is not None and any(_left(state, now, week) for state in others):
                    pick = min(
                        others, key=lambda s: min((b for b, _ in _left(s, now, week)), default=now + timedelta(days=9))
                    )
                else:
                    pick = max(others, key=lambda s: (s.car.target - s.soc) / 100 * s.car.capacity)
            else:
                pick = holder or (home[0] if home else None)
            if pick is not None and pick is not holder:
                cable[cid] = pick.car.vid
                moved = True
        for state in group:
            state.cabled = state.home and cable.get(cid) == state.car.vid
    return moved


def _free_at(holder: CarState, now: datetime) -> datetime:
    """When the car in a charger lets go of it: after its plan, and not in the night."""
    free = max((end for _begin, end in holder.segments if end > now), default=now)
    return _night_end(free) if _in_night(free) or (free > now and _in_night(now)) else free


def simulate(sc: Scenario, steer: bool) -> Run:
    """The week from the start, a quarter at a time."""
    forecast = house_forecast(sc) if sc.meter and sc.fuse > 0 else None
    states = {car.vid: CarState(car, car.soc) for car in sc.cars}
    for state in states.values():
        state.home = is_home(state.car, sc.start, sc.start)
    out = Run([], states, {}, None, {}, {})
    joint: supply.SupplyPlan | None = None
    week: dict[str, dict[str, Any]] = {}
    cable: dict[str, str | None] = {}
    answers: dict[str, dict[int, str]] = {}  # each shared charger's evening question, answered as Insight proposes
    tonight_end = _at(sc.start + timedelta(days=1), TONIGHT_UNTIL)
    for index in range(WEEK_QUARTERS):
        now = sc.start + QUARTER * index
        arrived = False
        for state in states.values():
            home = is_home(state.car, now, sc.start)
            if state.home and not home:
                # Leaves: the day's driving is taken when it comes home.
                state.departures.append({"t": now.isoformat(), "soc": round(state.soc, 1)})
            if home and not state.home:
                car = state.car
                used = car.kwh(WEEKDAYS[now.weekday()]) / car.capacity * 100
                if used > state.soc + 1e-9:
                    out.short[car.vid] = out.short.get(car.vid, 0.0) + (used - state.soc) / 100 * car.capacity
                state.soc = max(0.0, state.soc - used)
                arrived = True
            state.home = home
        # With Insight the plans are made again at the evening question's time too (it is asked, and answered).
        question = steer and (now.hour, now.minute) == (QUESTION.hour, QUESTION.minute)
        if index == 0 or arrived or now.minute == 0 or question:
            moved = _cable(states, cable, now, week if steer else None)
            if steer and (
                index == 0 or arrived or moved or question or now.hour % 3 == 0 or _stalled(states, week, now)
            ):
                week = _week_plan(sc, states, now, forecast, answers)
                if _cable(states, cable, now, week):
                    # The car the week plan has first is put in the charger.
                    week = _week_plan(sc, states, now, forecast, answers)
            taken: dict[str, list[dict[str, datetime]]] = {}
            # The car in the charger is planned first; a car waiting for it is planned around it.
            for state in sorted(states.values(), key=lambda s: not s.cabled):
                if not state.car.plugged:
                    state.segments, state.target = [], state.soc  # not in a charger: nothing to plan
                    continue
                if not state.home:
                    state.segments = []
                    continue
                blocked = list(taken.get(state.car.charger.cid, []))
                if not state.cabled:
                    holder = states.get(cable.get(state.car.charger.cid) or "")
                    if holder is not None and holder.home:
                        blocked.append({"start": now, "end": _free_at(holder, now)})
                if steer and state.car.vid in week and "segments" in week[state.car.vid]:
                    handed = week[state.car.vid]
                    state.segments = [(begin, end) for begin, end in handed["segments"] if end > now]
                    state.target = handed["target"] if state.segments else state.soc
                    state.deadline = handed["deadline"]
                    state.week_target, state.week_why = handed["target"], handed["why"]
                    state.plan, state.plan_error = None, None
                else:
                    _own_plan(sc, state, now, blocked)
                taken.setdefault(state.car.charger.cid, []).extend(
                    {"start": begin, "end": end} for begin, end in state.segments
                )
            joint = _shared(sc, states, now, forecast, steer, week if steer else None) if sc.fuse > 0 else None
            if index == 0:
                out.supply_plan = joint
                out.cable = dict(cable)
                for state in states.values():
                    out.tonight_plans[state.car.vid] = {
                        "target": state.target,
                        "deadline": state.deadline,
                        "plan": state.plan,
                        "error": state.plan_error,
                        "segments": list(state.segments),
                        "week_target": state.week_target,
                        "why": state.week_why,
                        "waiting": None if state.cabled or not state.car.plugged else cable.get(state.car.charger.cid),
                    }
        house = house_amps(sc, now)
        price = sc.price_at(now)
        planned: dict[str, float] = {}
        for state in sorted(states.values(), key=lambda s: (not s.car.first, s.deadline or now + timedelta(days=9))):
            car = state.car
            if not state.home or not state.cabled or state.soc >= state.target - 1e-9:
                planned[car.vid] = 0.0
                continue
            if joint is not None and car.vid in joint.amps:
                amps = joint.amps_at(car.vid, now) or 0.0
            else:
                amps = car.max_amps if any(begin <= now < end for begin, end in state.segments) else 0.0
            planned[car.vid] = amps
        given = dict(planned)
        if sc.guard:
            # The plan only starts and stops the cars: the guard shares the room there is now (share_room).
            on = [states[vid] for vid, amps in planned.items() if amps > 0]
            order = sorted(on, key=lambda s: (not s.car.first, s.deadline or now + timedelta(days=9)))
            wants = [(6.0 if s.car.charger.control else s.car.max_amps, s.car.max_amps) for s in order]
            room = sc.fuse - house - MARGIN_A
            shares = supply.share_room(wants, room, [0 if s.car.first else 1 for s in order])
            for state, share in zip(order, shares, strict=True):
                given[state.car.vid] = share
        for vid, amps in given.items():
            state = states[vid]
            if amps <= 0:
                continue
            car = state.car
            kwh = supply.kw(amps, car.use_phases) * 0.25
            room_kwh = max(0.0, (state.target - state.soc) / 100 * car.capacity)
            if kwh > room_kwh:
                # The car stops at its target in the quarter: it draws for part of it.
                kwh = room_kwh
                given[vid] = round(amps * (kwh / (supply.kw(amps, car.use_phases) * 0.25)), 2)
            state.soc = min(100.0, state.soc + kwh / car.capacity * 100)
        out.quarters.append(Quarter(now, price, house, given, planned))
        if now < tonight_end and forecast is not None:
            out.forecast_at[now] = forecast.predict(now.hour, False, RESERVE_A)
    return out


# ----------------------------------------------------------------------
# The result


def _iso(moment: datetime | None) -> str | None:
    return moment.isoformat() if moment is not None else None


def _kwh(sc: Scenario, vid: str, quarter: Quarter) -> float:
    car = next(car for car in sc.cars if car.vid == vid)
    return supply.kw(quarter.cars.get(vid, 0.0), car.use_phases) * 0.25


def _spans(moments: Sequence[datetime]) -> list[list[str]]:
    out: list[list[datetime]] = []
    for moment in moments:
        if out and out[-1][1] == moment:
            out[-1][1] = moment + QUARTER
        else:
            out.append([moment, moment + QUARTER])
    return [[a.isoformat(), b.isoformat()] for a, b in out]


def _week(sc: Scenario, run: Run) -> dict[str, Any]:
    days = []
    total = 0.0
    for day in range(7):
        begin = sc.start + timedelta(days=day)
        end = begin + timedelta(days=1)
        cars = {}
        for car in sc.cars:
            charged = [q for q in run.quarters if begin <= q.t < end and q.cars.get(car.vid, 0) > 0]
            kwh = sum(_kwh(sc, car.vid, q) for q in charged)
            cost = sum(_kwh(sc, car.vid, q) * q.price for q in charged)
            total += cost
            cars[car.vid] = {
                "kwh": round(kwh, 1),
                "cost": round(cost, 2),
                "charges": _spans([q.t for q in charged]),
            }
        days.append({"date": begin.date().isoformat(), "cars": cars})
    kwh = sum(_kwh(sc, car.vid, q) for q in run.quarters for car in sc.cars)
    return {
        "days": days,
        "cost": round(total, 2),
        "kwh": round(kwh, 1),
        "avg_price": round(total / kwh, 3) if kwh > 1e-6 else None,
        "end_soc": {vid: round(state.soc, 1) for vid, state in run.states.items()},
        "short_kwh": {vid: round(value, 1) for vid, value in run.short.items() if value > 0.05},
        # Each time a car leaves: when, and its charge level then (%).
        "leaves": {vid: state.departures for vid, state in run.states.items()},
        "peak_a": round(max((q.house + sum(q.cars.values()) for q in run.quarters), default=0.0), 1),
    }


def _reason(
    sc: Scenario, car: CarIn, info: Mapping[str, Any], charged: Sequence[Quarter], steer: bool, end_soc: float
) -> tuple[str, str]:
    """Why tonight is as it is, in plain words (Danish, English)."""
    # The time is the car's own ready-by time (the week plan's deadline is the hour it leaves in).
    at, at_da = car.departure.strftime("%H:%M"), car.departure.strftime("%H.%M")
    target = round(float(info.get("target") or car.target))
    if not car.plugged:
        return ("Ikke sat i en lader, så den lader ikke.", "Not plugged in, so it does not charge.")
    reached = round(end_soc)
    waiting = info.get("waiting")
    other = next((c for c in sc.cars if c.vid == waiting), None) if waiting else None
    if other is not None and not charged:
        return (
            f"Venter på {car.charger.name}: {other.name} er i den i nat.",
            f"Waits for {car.charger.name}: {other.name_en or other.name} is in it tonight.",
        )
    if other is not None and end_soc < target - 1:
        return (
            f"Venter på {car.charger.name}, til {other.name} er færdig, og når {reached} % inden kl. {at_da}.",
            f"Waits for {car.charger.name} until {other.name_en or other.name} is done, and has {reached} % by {at}.",
        )
    if steer and charged and end_soc < target - 1:
        # The week plan wanted more tonight than the night gave (the fuse shared, or the time ran out).
        return (
            f"Skulle op på {target} % i nat, men når {reached} % inden kl. {at_da}. Resten tages en anden nat.",
            f"Was to reach {target} % tonight, but has {reached} % by {at}. The rest comes another night.",
        )
    if steer:
        if not charged:
            return (
                "Lader ikke i nat: bilen har nok til i morgen, og en senere nat er billigere.",
                "No charging tonight: the car has enough for tomorrow, and a later night is cheaper.",
            )
        if info.get("why") == weekplan.WHY_NEED:
            return (
                f"Lader kun det, i morgen kræver (plus lidt ekstra), til {target} %, i nattens billigste timer.",
                f"Charges only what tomorrow takes (plus a little extra), to {target} %, in the night's cheapest hours.",
            )
        return (
            f"Lader til {target} % i nat, fordi nattens timer er blandt ugens billigste.",
            f"Charges to {target} % tonight, because tonight's hours are among the week's cheapest.",
        )
    error = info.get("error")
    if error == "limit_not_above_soc":
        return (f"Har allerede {target} % på batteriet.", f"Already has {target} % in the battery.")
    if error:
        return ("Ingen plan endnu: venter på morgendagens priser.", "No plan yet: waiting for tomorrow's prices.")
    if not charged:
        return ("Intet at lade i nat.", "Nothing to charge tonight.")
    if end_soc < target - 1:
        return (
            f"Når kun {reached} % af {target} % inden kl. {at_da}: hovedsikringen giver ikke plads til mere.",
            f"Reaches only {reached} % of {target} % by {at}: the main fuse leaves no room for more.",
        )
    return (
        f"Lader i nattens billigste timer og har {target} % kl. {at_da}.",
        f"Charges in the night's cheapest hours and has {target} % by {at}.",
    )


def _tonight(sc: Scenario, run: Run, steer: bool) -> dict[str, Any]:
    end = _at(sc.start + timedelta(days=1), TONIGHT_UNTIL)
    out = {}
    for car in sc.cars:
        info = run.tonight_plans.get(car.vid, {})
        deadline = info.get("deadline")
        until = min(end, deadline) if isinstance(deadline, datetime) else end
        night = [q for q in run.quarters if q.t < until]
        charged = [q for q in night if q.cars.get(car.vid, 0) > 0]
        kwh = sum(_kwh(sc, car.vid, q) for q in charged)
        cost = sum(_kwh(sc, car.vid, q) * q.price for q in charged)
        end_soc = min(100.0, car.soc + kwh / car.capacity * 100)
        target = float(info.get("target") or car.target) if car.plugged else car.target
        da, en = _reason(sc, car, info, charged, steer, end_soc)
        ready = end_soc >= target - 1.0
        # Enough for the next day's driving (a hard day, plus Insight's reserve): the same test with and without.
        day = WEEKDAYS[(deadline if isinstance(deadline, datetime) else sc.start + timedelta(days=1)).weekday()]
        need = car.kwh(day) * HARD_DAY + STYLE["reserve"] * car.capacity
        enough = end_soc / 100 * car.capacity >= max(need, car.min_soc / 100 * car.capacity) - 0.05
        if steer and not ready and isinstance(deadline, datetime):
            # The week plan may move the rest to a cheaper night: ready is having what the next day takes.
            ready = enough
        out[car.vid] = {
            "start": _iso(charged[0].t) if charged else None,
            "end": _iso(charged[-1].t + QUARTER) if charged else None,
            "kwh": round(kwh, 1),
            "cost": round(cost, 2),
            "end_soc": round(end_soc, 1),
            "target": round(target, 1),
            "deadline": _iso(deadline) if isinstance(deadline, datetime) else None,
            "ready": ready,
            "enough": enough,
            "reason_da": da,
            "reason_en": en,
        }
    return out


def _da(value: float) -> str:
    """A number as Danish writes it: 18,5 (a whole number without decimals)."""
    return f"{value:g}" if float(value).is_integer() else f"{value:.1f}".replace(".", ",")


def _names(cars: Sequence[CarIn]) -> tuple[str, str]:
    """Cars' names as a list in words: "Bil 1 og Bil 2", "Car 1 and Car 2"."""
    da = [car.name for car in cars]
    en = [car.name_en or car.name for car in cars]

    def join(names: list[str], word: str) -> str:
        return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {word} {names[-1]}"

    return join(da, "og"), join(en, "and")


PRICE_TITLES = {
    "winter-dk1": ("en vinteruge i Vestdanmark", "a winter week in West Denmark"),
    "spring-dk2": ("en forårsuge i Østdanmark", "a spring week in East Denmark"),
    "flat": ("en fast pris", "a fixed price"),
    "spiky": ("en blæsende, urolig uge", "a windy, volatile week"),
}


def _notes(sc: Scenario, run: Run, without: dict[str, Any], with_: dict[str, Any]) -> list[dict[str, str]]:
    """Short notes in plain words (Danish, English): what is an example, and what the result shows."""
    notes = list(sc.notes)
    title_da, title_en = PRICE_TITLES.get(sc.price_name, ("et eksempel", "an example"))
    notes.append(
        {
            "da": f"Priserne er et eksempel på {title_da} (elpris, nettarif og moms), ikke dagens priser.",
            "en": f"The prices are an example of {title_en} (power, grid tariff and VAT), not today's prices.",
        }
    )
    if sc.fuse > 0 and not sc.meter:
        notes.append(
            {
                "da": f"Uden en elmåler, EV Planner kan læse, regner den med, at huset bruger ca. {_da(RESERVE_A)} A.",
                "en": f"Without a meter EV Planner can read, it counts on the house drawing about {RESERVE_A:g} A.",
            }
        )
    peak = max((q.house + sum(q.cars.values()) for q in run.quarters[:72]), default=0.0)
    if sc.fuse > 0 and peak > sc.fuse + 0.05:
        over = next(q for q in run.quarters if q.house + sum(q.cars.values()) > sc.fuse + 0.05)
        notes.append(
            {
                "da": f"I aften kl. {over.t:%H.%M} bruger huset og bilerne mere end hovedsikringen "
                f"({_da(round(peak, 1))} A af {_da(sc.fuse)} A). Med en elmåler skruer EV Planner ned i tide.",
                "en": f"Tonight at {over.t:%H:%M} the house and the cars draw more than the main fuse "
                f"({peak:.1f} A of {sc.fuse:g} A). With a meter EV Planner turns them down in time.",
            }
        )
    lower = [car for car in sc.cars if with_["end_soc"].get(car.vid, 0) < without["end_soc"].get(car.vid, 0) - 5]
    if lower:
        da, en = _names(lower)
        notes.append(
            {
                "da": f"Med Insight har {da} mindre på batteriet, når ugen er slut: "
                "den lader kun det, jeres uge kræver, plus lidt ekstra.",
                "en": f"With Insight {en} has less in the battery when the week is over: "
                "it charges only what your week takes, plus a little extra.",
            }
        )
    fuller = [car for car in sc.cars if with_["end_soc"].get(car.vid, 0) > without["end_soc"].get(car.vid, 0) + 5]
    if fuller:
        da, en = _names(fuller)
        notes.append(
            {
                "da": f"Med Insight har {da} mere på batteriet, når ugen er slut: "
                "den ser 7 dage frem og lader allerede til det, der kommer.",
                "en": f"With Insight {en} has more in the battery when the week is over: "
                "it looks 7 days ahead and already charges for what comes.",
            }
        )
    for week, da_kind, en_kind in (
        (without, "Uden Insight", "Without Insight"),
        (with_, "Med Insight", "With Insight"),
    ):
        short = [car for car in sc.cars if week.get("short_kwh", {}).get(car.vid)]
        if short:
            da, en = _names(short)
            notes.append(
                {
                    "da": f"{da_kind} havde {da} for lidt strøm til en af ugens ture.",
                    "en": f"{en_kind}, {en} had too little charge for one of the week's trips.",
                }
            )
    return notes


def _saving(sc: Scenario, without: dict[str, Any], with_: dict[str, Any]) -> dict[str, Any]:
    """What Insight saves over the week: kroner, the price per kWh, and what is left in the batteries at the end."""
    kr = round(without["cost"] - with_["cost"], 2)
    per_kwh, pct = None, None
    if without.get("avg_price") and with_.get("avg_price"):
        per_kwh = round(without["avg_price"] - with_["avg_price"], 3)
        pct = round(per_kwh / without["avg_price"] * 100)
    end_kwh = sum(
        (with_["end_soc"].get(car.vid, 0) - without["end_soc"].get(car.vid, 0)) / 100 * car.capacity for car in sc.cars
    )
    return {"kr": kr, "per_kwh": per_kwh, "pct": pct, "end_kwh": round(end_kwh, 1)}


def run(scenario: Mapping[str, Any]) -> dict[str, Any]:
    """The Result for a scenario: tonight and the week, each without and with Insight, and the app for each."""
    sc = parse(scenario if isinstance(scenario, Mapping) else {})
    without = simulate(sc, steer=False)
    with_ = simulate(sc, steer=True)
    end = _at(sc.start + timedelta(days=1), TONIGHT_UNTIL)
    slots: list[dict[str, Any]] = [
        {
            "t": q.t.isoformat(),
            "price": round(q.price, 4),
            "house_a": round(q.house, 1),
            "cars": {vid: round(amps, 1) for vid, amps in q.cars.items()},
            "cars_with": {vid: round(amps, 1) for vid, amps in w.cars.items()},
        }
        for q, w in zip(without.quarters, with_.quarters, strict=True)
        if q.t < end
    ]
    week_without, week_with = _week(sc, without), _week(sc, with_)
    tonight, tonight_with = _tonight(sc, without, False), _tonight(sc, with_, True)
    result: dict[str, Any] = {
        "version": VERSION,
        "start": sc.start.isoformat(),
        "fuse_a": sc.fuse,
        "prices": sc.price_name,
        "guard": sc.guard,
        "slots": slots,
        "tonight": tonight,
        "tonight_with": tonight_with,
        "week": {"without": week_without, "with": week_with},
        "saving": _saving(sc, week_without, week_with),
        "peak_a": round(max((s["house_a"] + sum(s["cars"].values()) for s in slots), default=0.0), 1),
        "peak_a_with": round(max((s["house_a"] + sum(s["cars_with"].values()) for s in slots), default=0.0), 1),
        "notes": _notes(sc, without, week_without, week_with),
    }
    result["app"] = app_state(sc, without, tonight)
    result["app_with"] = app_state(sc, with_, tonight_with)
    return result


def run_json(text: str) -> str:
    """For the browser: a scenario as JSON in, the Result as JSON out; an error as {"error": ...}, never raised."""
    try:
        return json.dumps(run(json.loads(text)), ensure_ascii=False)
    except Exception as err:  # the page keeps the grid's answer instead
        return json.dumps({"error": f"{type(err).__name__}: {err}"})
