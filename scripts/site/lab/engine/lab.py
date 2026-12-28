"""The Lab on EV Planner's page: the real planning code, run on a household made up in the browser.

    run(scenario: dict) -> dict

Pure Python, no Home Assistant: it runs here (the tests, ``make_presets.py``) and in the visitor's browser under
Pyodide. The planning is EV Planner's own, from copies of the released modules in ``py/evp/`` (``bundle.py`` makes
them; a test checks they equal the originals):

- ``rules.plan_vehicle``: each car's own plan, the cheapest quarters to its target by its ready-by time
  (``rules.next_deadline``; a Fast day's own target).
- ``supply.plan_supply``: the cars behind one fuse planned together, the house first (``supply.HouseForecast``
  learned from a meter, else the reserve), and with a meter and the guard the live current shared by
  ``supply.share_room`` (the plan only starts and stops the cars).
- ``weekplan.plan_week`` (Insight's week plan) from the cars' km per day, laid out in quarters by
  ``quarters.lay_out`` for the stay the car is in, as Insight hands it on.

What is made up here, and said so on the page: the prices (example profiles), the house's draw (from three
numbers), the cars' days (km per day, home from a fixed time) and that every car is plugged in when it is home.
The week is simulated a quarter at a time: the plans are made again every hour and when a car comes home (the
week plan every three hours, and when a car's periods from it are over before its target), as EV Planner makes
them again on changes. Insight's step is its default (careful 6 of 10); a hard day is the km entered times
``HARD_DAY``, as Insight would learn it from the car's own days.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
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

from evp import planner, quarters, rules, supply, weekplan  # noqa: E402
from lab_app import app_state  # noqa: E402

VERSION = 1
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
    # Worked out
    use_phases: int = 3
    max_amps: float = 16.0
    power: float = 11.0

    def kwh(self, day: str) -> float:
        return self.km.get(day, 0.0) * self.kwh_100 / 100


@dataclass
class Scenario:
    start: datetime
    insight: bool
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
        insight=bool(scenario.get("insight")),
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
        plugged=state.home,
    )


def _flat(power: float) -> Callable[[float], float]:
    """What an hour puts in the battery at any level: the charger's power (the speed estimated from it)."""

    def rate(_level: float) -> float:
        return power

    return rate


def _week_plan(sc: Scenario, states: Mapping[str, CarState], now: datetime) -> dict[str, dict[str, Any]]:
    """Insight's week plan for every charger's cars, and what it hands on for the stay each car is in."""
    hours, day_of = _week_hours(sc, now)
    out: dict[str, dict[str, Any]] = {}
    groups: dict[str, list[CarState]] = {}
    for state in states.values():
        if state.car.plugged:
            groups.setdefault(state.car.charger.cid, []).append(state)
    window = weekplan.stretches(hours, INSIGHT_WINDOW)
    for group in groups.values():
        cars = [_week_car(sc, state, hours, day_of) for state in group]
        holder = next((state.car.vid for state in group if state.home), None)
        weeks = weekplan.plan_week(cars, hours, day_of, window=window, holder=holder, keep=True)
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
                }
            )
    return out


def _shared(
    sc: Scenario,
    states: Mapping[str, CarState],
    now: datetime,
    forecast: supply.HouseForecast | None,
    steer: bool,
) -> supply.SupplyPlan | None:
    """The joint plan under the fuse, as ``SupplyControl.replan`` makes it."""
    cars: list[supply.SharedCar] = []
    for state in states.values():
        car = state.car
        if not state.home or not state.segments or state.soc >= state.target - planner.FULL_WITHIN:
            continue
        try:
            want = planner.charge_need(state.soc, state.target, car.capacity, car.power).grid_kwh
        except planner.PlanError:
            continue
        deadline = state.deadline
        if deadline is not None and deadline - supply.BUFFER > now:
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


def simulate(sc: Scenario, steer: bool) -> Run:
    """The week from the start, a quarter at a time."""
    forecast = house_forecast(sc) if sc.meter and sc.fuse > 0 else None
    states = {car.vid: CarState(car, car.soc) for car in sc.cars}
    for state in states.values():
        state.home = is_home(state.car, sc.start, sc.start)
    out = Run([], states, {}, None, {}, {})
    joint: supply.SupplyPlan | None = None
    week: dict[str, dict[str, Any]] = {}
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
        if index == 0 or arrived or now.minute == 0:
            if steer and (index == 0 or arrived or now.hour % 3 == 0 or _stalled(states, week, now)):
                week = _week_plan(sc, states, now)
            taken: dict[str, list[dict[str, datetime]]] = {}
            for state in states.values():
                if not state.car.plugged:
                    state.segments, state.target = [], state.soc  # not in a charger: nothing to plan
                    continue
                if not state.home:
                    state.segments = []
                    continue
                blocked = taken.get(state.car.charger.cid, [])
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
            joint = _shared(sc, states, now, forecast, steer) if sc.fuse > 0 else None
            if index == 0:
                out.supply_plan = joint
                for state in states.values():
                    out.tonight_plans[state.car.vid] = {
                        "target": state.target,
                        "deadline": state.deadline,
                        "plan": state.plan,
                        "error": state.plan_error,
                        "segments": list(state.segments),
                        "week_target": state.week_target,
                        "why": state.week_why,
                    }
        house = house_amps(sc, now)
        price = sc.price_at(now)
        planned: dict[str, float] = {}
        busy: set[str] = set()
        for state in sorted(states.values(), key=lambda s: (not s.car.first, s.deadline or now + timedelta(days=9))):
            car = state.car
            if not state.home or not car.plugged or state.soc >= state.target - 1e-9 or car.charger.cid in busy:
                planned[car.vid] = 0.0
                continue
            if joint is not None and car.vid in joint.amps:
                amps = joint.amps_at(car.vid, now) or 0.0
            else:
                amps = car.max_amps if any(begin <= now < end for begin, end in state.segments) else 0.0
            if amps > 0:
                busy.add(car.charger.cid)  # one car at a time at a charger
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
    # The time is the car's own ready-by time (the week plan's deadline is the hour it leaves in).
    at, at_da = car.departure.strftime("%H:%M"), car.departure.strftime("%H.%M")
    target = round(float(info.get("target") or car.target))
    if not car.plugged:
        return ("Ikke sat i en lader, så den lader ikke.", "Not plugged in, so it does not charge.")
    reached = round(end_soc)
    if steer and charged and end_soc < target - 1:
        # The week plan wanted more tonight than the night gave (the fuse shared, or the time ran out).
        return (
            f"Ugeplanen: mod {target} % i nat; den når {reached} % inden kl. {at_da}.",
            f"Week plan: towards {target} % tonight; it reaches {reached} % by {at}.",
        )
    if steer:
        if not charged:
            return (
                "Ugeplanen: intet i nat, bilen har nok til i morgen, og andre timer i ugen er billigere.",
                "Week plan: nothing tonight; the car has enough for tomorrow, and other hours of the week are cheaper.",
            )
        why = info.get("why")
        if why == weekplan.WHY_NEED:
            return (
                f"Ugeplanen: det i morgen kræver (plus reserve), til {target} %, i nattens billigste timer.",
                f"Week plan: what tomorrow takes (plus a reserve), to {target} %, in the night's cheapest hours.",
            )
        return (
            f"Ugeplanen: til {target} % nu, fordi nattens timer er blandt ugens billigste.",
            f"Week plan: to {target} % now, because tonight's hours are among the week's cheapest.",
        )
    error = info.get("error")
    if error == "limit_not_above_soc":
        return (f"Allerede ved målet ({target} %).", f"Already at the target ({target} %).")
    if error:
        return ("Ingen plan endnu: venter på priser.", "No plan yet: waiting for prices.")
    if not charged:
        return ("Intet at lade.", "Nothing to charge.")
    if end_soc < target - 1:
        return (
            f"Når ikke {target} % inden kl. {at_da}: sikringen giver ikke plads nok.",
            f"Does not reach {target} % by {at}: the fuse leaves too little room.",
        )
    return (
        f"Nattens billigste kvarterer frem til kl. {at_da}, til {target} %.",
        f"The night's cheapest quarters until {at}, to {target} %.",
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
        if steer and not ready and isinstance(deadline, datetime):
            # The week plan may move the rest to a cheaper night: ready is having what the next day takes.
            day = WEEKDAYS[deadline.weekday()]
            need = car.kwh(day) * HARD_DAY + STYLE["reserve"] * car.capacity
            ready = end_soc / 100 * car.capacity >= max(need, car.min_soc / 100 * car.capacity) - 0.05
        out[car.vid] = {
            "start": _iso(charged[0].t) if charged else None,
            "end": _iso(charged[-1].t + QUARTER) if charged else None,
            "kwh": round(kwh, 1),
            "cost": round(cost, 2),
            "end_soc": round(end_soc, 1),
            "target": round(target, 1),
            "deadline": _iso(deadline) if isinstance(deadline, datetime) else None,
            "ready": ready,
            "reason_da": da,
            "reason_en": en,
        }
    return out


def _da(value: float) -> str:
    """A number as Danish writes it: 18,5 (a whole number without decimals)."""
    return f"{value:g}" if float(value).is_integer() else f"{value:.1f}".replace(".", ",")


def _notes(sc: Scenario, run: Run, without: dict[str, Any], with_: dict[str, Any]) -> list[dict[str, str]]:
    notes = list(sc.notes)
    notes.append(
        {
            "da": "Priserne er et eksempel (spot, nettarif og moms), ikke dagens marked.",
            "en": "The prices are an example (spot, grid tariff and VAT), not today's market.",
        }
    )
    if sc.fuse > 0 and not sc.meter:
        notes.append(
            {
                "da": f"Uden måler regner EV Planner med, at huset bruger {_da(RESERVE_A)} A.",
                "en": f"Without a meter EV Planner counts on the house drawing {RESERVE_A:g} A.",
            }
        )
    peak = max((q.house + sum(q.cars.values()) for q in run.quarters[:72]), default=0.0)
    if sc.fuse > 0 and peak > sc.fuse + 0.05:
        over = next(q for q in run.quarters if q.house + sum(q.cars.values()) > sc.fuse + 0.05)
        notes.append(
            {
                "da": f"Over sikringen kl. {over.t:%H.%M} ({_da(peak)} A af {_da(sc.fuse)} A): det fanger vagten med en måler.",
                "en": f"Over the fuse at {over.t:%H:%M} ({peak:.1f} A of {sc.fuse:g} A): the guard with a meter catches that.",
            }
        )
    lower = [car.name for car in sc.cars if with_["end_soc"].get(car.vid, 0) < without["end_soc"].get(car.vid, 0) - 5]
    if lower:
        notes.append(
            {
                "da": "Med Insight slutter ugen med mindre på batteriet: den lader kun det, ugen kræver (plus reserve).",
                "en": "With Insight the week ends with less in the battery: it charges only what the week takes (plus a reserve).",
            }
        )
    fuller = [car.name for car in sc.cars if with_["end_soc"].get(car.vid, 0) > without["end_soc"].get(car.vid, 0) + 5]
    if fuller:
        notes.append(
            {
                "da": "Med Insight slutter ugen fuldere: ugeplanen ser altid 7 dage frem og lader allerede til det, der kommer efter.",
                "en": "With Insight the week ends fuller: the week plan always looks 7 days ahead and already charges for what comes next.",
            }
        )
    if run.short or with_.get("short_kwh") or without.get("short_kwh"):
        notes.append(
            {
                "da": "En bil kørte med for lidt: se ugens dage.",
                "en": "A car left with too little: see the week's days.",
            }
        )
    return notes


def run(scenario: Mapping[str, Any]) -> dict[str, Any]:
    """The Result for a scenario (see the contract): tonight, the week without and with Insight, and the app."""
    sc = parse(scenario if isinstance(scenario, Mapping) else {})
    without = simulate(sc, steer=False)
    with_ = simulate(sc, steer=True)
    shown = with_ if sc.insight else without
    end = _at(sc.start + timedelta(days=1), TONIGHT_UNTIL)
    slots: list[dict[str, Any]] = [
        {
            "t": q.t.isoformat(),
            "price": round(q.price, 4),
            "house_a": round(q.house, 1),
            "cars": {vid: round(amps, 1) for vid, amps in q.cars.items()},
        }
        for q in shown.quarters
        if q.t < end
    ]
    week_without, week_with = _week(sc, without), _week(sc, with_)
    result: dict[str, Any] = {
        "version": VERSION,
        "fuse_a": sc.fuse,
        "prices": sc.price_name,
        "insight": sc.insight,
        "guard": sc.guard,
        "slots": slots,
        "tonight": _tonight(sc, shown, sc.insight),
        "week": {"without": week_without, "with": week_with},
        "peak_a": round(max((s["house_a"] + sum(s["cars"].values()) for s in slots), default=0.0), 1),
        "notes": _notes(sc, shown, week_without, week_with),
    }
    result["app"] = app_state(sc, shown, result)
    return result


def run_json(text: str) -> str:
    """For the browser: a scenario as JSON in, the Result as JSON out; an error as {"error": ...}, never raised."""
    try:
        return json.dumps(run(json.loads(text)), ensure_ascii=False)
    except Exception as err:  # the page shows the presets instead
        return json.dumps({"error": f"{type(err).__name__}: {err}"})
