"""Shared supply: several cars behind one fuse, planned together.

Pure Python, no Home Assistant. The house comes first: what it is expected
to draw (learned from a meter, or a fixed reserve) is taken from the limit,
and the rest is shared between the cars, a slot at a time, cheapest slots
first. Every car first gets what it must have by its ready-by time, then
what it would like, in order of priority.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from .planner import PriceSlot

VOLTS = 230.0
MIN_AMPS = 6.0  # the least a charger can give (IEC 61851)
# The house: the 80th percentile of what it drew at the same hour on recent days.
FORECAST_SHARE = 0.8
FORECAST_DAYS = 14
# The weather: how many more amps the house draws for each degree colder, learned from its own
# hours. Only with enough hours and enough spread in the temperature, never more than MAX_SLOPE,
# and never further than WEATHER_REACH degrees beyond the temperatures it has seen.
MIN_WEATHER_HOURS = 24
MIN_WEATHER_SPREAD = 1.0  # °C, as a standard deviation around each hour's own mean
MAX_SLOPE = 1.0  # A per °C
WEATHER_REACH = 10.0  # °C
# A plan on a shared supply aims to be done this long before the ready-by time,
# so the house can take what it needs on the way; the last stretch is for catching up.
BUFFER = timedelta(hours=1)
EPSILON = 1e-6


def share_room(wants: Sequence[tuple[float, float]], room: float, tiers: Sequence[int] | None = None) -> list[float]:
    """The room on a supply shared between chargers, in whole amps (rounded down).

    ``wants`` is (the least, the most) of each, the one to keep its current longest first. Each gets its
    least first, as long as there is room for it (0 for one there is none for: it has to stop). What is left
    is shared evenly, up to the most each takes: the chargers of the first tier (``tiers``, 0 first; a car
    set to come first) before the others.
    """
    out = [0.0] * len(wants)
    left = room
    for index, (low, high) in enumerate(wants):
        if high >= low and left >= low - EPSILON:
            out[index] = low
            left -= low
    levels = list(tiers) if tiers is not None else [0] * len(wants)
    for tier in sorted(set(levels)):
        open_ = [i for i in range(len(wants)) if levels[i] == tier and out[i] > 0 and out[i] < wants[i][1]]
        while open_ and left > EPSILON:
            each = left / len(open_)
            full = [i for i in open_ if wants[i][1] - out[i] <= each + EPSILON]
            if not full:
                for i in open_:
                    out[i] += each
                left = 0.0
                break
            for i in full:
                left -= wants[i][1] - out[i]
                out[i] = wants[i][1]
            open_ = [i for i in open_ if i not in full]
    return [float(int(value + EPSILON)) for value in out]


def hour_shares(room: float, cars: Sequence[tuple[float, int]]) -> list[float]:
    """What each car can charge at in an hour on a supply it shares (kW, on average over the hour).

    ``room``: the amps on the busiest phase the cars may have in all (the limit, less the house and the margin);
    ``cars``: (the most it takes in amps, its phases) of each car that charges then. The room is shared evenly, a
    car that takes less leaving the rest to the others. With room for less than the least a charger gives (6 A)
    no car charges; with room for one only, they take turns, which over the hour is the same energy.
    """
    if room < MIN_AMPS - EPSILON or not cars:
        return [0.0] * len(cars)
    out = [0.0] * len(cars)
    open_ = list(range(len(cars)))
    left = room
    while open_ and left > EPSILON:
        each = left / len(open_)
        full = [i for i in open_ if cars[i][0] <= each + EPSILON]
        if not full:
            for i in open_:
                out[i] = each
            break
        for i in full:
            out[i] = cars[i][0]
            left -= cars[i][0]
        open_ = [i for i in open_ if i not in full]
    return [kw(amps, phases) for amps, (_most, phases) in zip(out, cars, strict=True)]


def kw(amps: float, phases: int) -> float:
    """Power in kW at ``amps`` per phase."""
    return amps * VOLTS * phases / 1000


def amps_for(kw_value: float, phases: int) -> float:
    return kw_value * 1000 / (VOLTS * phases)


def phase_shape(before: list[float], after: list[float], kw_value: float) -> tuple[int, int | None] | None:
    """How a car that has just started charging draws, from the place's three phase meters before and after the start
    (GitHub #49): (1, the phase) when one phase rose by about all of it, (3, None) when all three rose by about a third,
    None when it cannot be told (the house changed at the same time, or the car draws too little to tell).
    """
    if len(before) != 3 or len(after) != 3 or kw_value < 1.0:
        return None
    rise = [b - a for a, b in zip(before, after, strict=True)]
    one = amps_for(kw_value, 1)
    top = max(range(3), key=lambda i: rise[i])
    others = [rise[i] for i in range(3) if i != top]
    if rise[top] >= 0.6 * one and all(abs(value) <= 0.3 * one for value in others):
        return 1, top
    third = amps_for(kw_value, 3)
    if all(value >= 0.5 * third for value in rise) and max(rise) <= 1.8 * third:
        return 3, None
    return None


# ----------------------------------------------------------------------
# The house


@dataclass(slots=True)
class HouseForecast:
    """What the house draws (amps on its busiest phase), learned per hour.

    Kept apart for cheap hours (the cheapest third of the day's prices), since
    a heat pump or a water heater on a price plan runs then, and for the rest.
    With the weather, each hour also keeps the temperature it had, and the
    house's answer to the cold (amps per degree) is learned from all hours
    together: a cold night after mild weeks is then expected to draw more.
    """

    samples: dict[str, list[float]] = field(default_factory=dict)
    temps: dict[str, list[float | None]] = field(default_factory=dict)  # line up with the last samples
    slope: float | None = None  # amps per °C (negative: more when colder), None until it is known

    @staticmethod
    def _key(hour: int, cheap: bool) -> str:
        return f"{hour:02d}{'c' if cheap else 'n'}"

    def add(self, hour: int, cheap: bool, amps: float, temperature: float | None = None) -> None:
        key = self._key(hour, cheap)
        values = self.samples.setdefault(key, [])
        values.append(round(max(0.0, amps), 2))
        del values[:-FORECAST_DAYS]
        temps = self.temps.setdefault(key, [])
        temps.append(None if temperature is None else round(temperature, 1))
        del temps[: max(0, len(temps) - len(values))]
        self.slope = self._slope()

    def _pairs(self, key: str) -> list[tuple[float, float]]:
        """(temperature, amps) for the hours of ``key`` that have both."""
        temps = self.temps.get(key) or []
        values = self.samples.get(key) or []
        if not temps or len(temps) > len(values):
            return []
        return [(t, a) for t, a in zip(temps, values[-len(temps) :], strict=True) if t is not None]

    def _slope(self) -> float | None:
        """Amps per °C from all hours, each around its own mean, or None without enough to go on."""
        top = bottom = 0.0
        count = 0
        for key in self.samples:
            pairs = self._pairs(key)
            if len(pairs) < 3:
                continue
            mean_t = sum(t for t, _a in pairs) / len(pairs)
            mean_a = sum(a for _t, a in pairs) / len(pairs)
            top += sum((t - mean_t) * (a - mean_a) for t, a in pairs)
            bottom += sum((t - mean_t) ** 2 for t, _a in pairs)
            count += len(pairs)
        if count < MIN_WEATHER_HOURS or bottom / count < MIN_WEATHER_SPREAD**2:
            return None
        return max(-MAX_SLOPE, min(0.0, top / bottom))

    def predict(self, hour: int, cheap: bool, reserve: float, temperature: float | None = None) -> float:
        """The house at ``hour``: the 80th percentile of its days, else of the other kind of hour, else ``reserve``.

        With the temperature expected then, the hour is moved by the house's
        answer to the cold, from the temperature its days had.
        """
        for key in (self._key(hour, cheap), self._key(hour, not cheap)):
            values = sorted(self.samples.get(key, []))
            if len(values) >= 3:
                amps = values[min(len(values) - 1, int(FORECAST_SHARE * len(values)))]
                pairs = self._pairs(key)
                if temperature is None or self.slope is None or len(pairs) < 3:
                    return amps
                seen = [t for t, _a in pairs]
                temperature = max(min(seen) - WEATHER_REACH, min(max(seen) + WEATHER_REACH, temperature))
                return max(0.0, amps + self.slope * (temperature - sum(seen) / len(seen)))
        return reserve

    def to_dict(self) -> dict[str, Any]:
        return {
            **{key: list(values) for key, values in self.samples.items()},
            "temps": {key: list(values) for key, values in self.temps.items()},
        }

    @classmethod
    def from_dict(cls, data: Any) -> HouseForecast:
        if not isinstance(data, dict):
            return cls()
        forecast = cls(
            {
                str(k): [float(v) for v in values][-FORECAST_DAYS:]
                for k, values in data.items()
                if isinstance(values, list)
            }
        )
        temps = data.get("temps")
        if isinstance(temps, dict):
            for key, values in temps.items():
                count = len(forecast.samples.get(str(key)) or [])
                if count and isinstance(values, list):
                    clean = [float(v) if isinstance(v, int | float) else None for v in values]
                    forecast.temps[str(key)] = clean[-count:]
        forecast.slope = forecast._slope()
        return forecast


def cheap_hours(slots: Sequence[PriceSlot]) -> set[datetime]:
    """The starts of the cheapest third of the slots of each day."""
    days: dict[Any, list[PriceSlot]] = {}
    for slot in slots:
        days.setdefault(slot.start.date(), []).append(slot)
    cheap: set[datetime] = set()
    for day in days.values():
        ranked = sorted(day, key=lambda slot: slot.price)
        cheap.update(slot.start for slot in ranked[: max(1, len(ranked) // 3)])
    return cheap


# ----------------------------------------------------------------------
# The plan


@dataclass(slots=True)
class SharedCar:
    """A plugged-in car on the shared supply."""

    vehicle_id: str
    must_kwh: float  # from the wall, by the ready-by time
    want_kwh: float  # from the wall, to the target (at least ``must_kwh``)
    max_amps: float
    deadline: datetime | None
    priority: int = 1  # 0 comes first
    phases: int = 3
    adjustable: bool = True  # False: the charger can only be on (at full current) or off
    min_amps: float = MIN_AMPS
    # The car's own rules: True for a slot it would rather not charge in (over its price ceiling, before
    # its earliest start, a forecast when it plans on published prices only).
    avoid: Callable[[PriceSlot], bool] | None = None
    # True for a slot the car never charges in beyond what it must have (a departure that charges at
    # the cheapest prices only).
    never: Callable[[PriceSlot], bool] | None = None
    # Charging now in its plan (GitHub #55, #56; PLANREGLER.md, rule 23): what the last joint plan gave it in the slot
    # it charges in now, (start, end, amps). It keeps that, as far as it still needs it and the limit allows, before
    # the cheapest slots are shared; from the next slot on the joint plan shares as before. Before, a new joint plan
    # could lay what was left in a later, slightly cheaper slot, and the car was stopped now and started again a
    # little later. (Kept to the end of its period, a car the plan misjudged could end short; 12/12, a system test.)
    running: tuple[tuple[datetime, datetime, float], ...] = ()
    # "Én periode", or "Lad færdig i ét stræk" that made the car's own plan one period (PLANREGLER.md, rule 25): what
    # the joint plan gives it is laid in one stretch from the first slot it gets, as far as the limit allows, not in the
    # cheapest slots of its period with gaps between. Before, a car ahead of its plan needed fewer slots than its
    # period had, got the cheapest of them, and was stopped and started again at an hour's end (GitHub #55, #56).
    one_go: bool = False
    # Charging now (PLANREGLER.md, rule 29; 2.5.2b28): with no more left than the rest of this slot and
    # ``FINISH_WITHIN`` at its current, it finishes now, before another car takes the room, when no car ends shorter. Two cars taking turns behind
    # a limit: the one charging was stopped at the hour's end with a few minutes left, and started again hours later.
    finishing: bool = False
    # Steered by Insight's week plan (2.5.2bNN; a charger that counts its commands): charging now, it keeps the current
    # it had in the slot it charges in until it is done, not turned down a step each quarter as what is left falls
    # (9, 8, 7, 6 A in one hour). It is done sooner in the slot; the others' share of the slot is as it was.
    steady: bool = False
    # Steered by the week plan behind a supply limit (rule 41; 2.5.2bNN): what the week gives the car from the grid in a
    # slot (kWh). In the week's hours the joint plan first gives it no more than that, so a car before it in the queue
    # does not take the part of the room the week gave this one (29/12: the first car took all 12 A at 00-01, and the
    # other car's week hours 23-01 went to 05-07, where the week plan was made again and it got 5 of 14 kWh). What it
    # needs besides comes after, as before. None: as before.
    week: Callable[[PriceSlot], float] | None = None
    # With ``week``, no guard to set the chargers by the meter: rounded down where the whole amps would take more than
    # the room in a slot.
    whole: bool = False


# A car charging now with this little left finishes before another car takes its turn (rule 29).
FINISH_WITHIN = timedelta(minutes=30)


@dataclass(slots=True)
class SupplyPlan:
    """Amps per car per slot, and what could not be fitted."""

    amps: dict[str, list[tuple[datetime, datetime, float]]]
    short_kwh: dict[str, float]
    capacity: list[tuple[datetime, datetime, float, float]]  # start, end, limit, expected house

    def segments(self, vehicle_id: str) -> list[dict[str, datetime]]:
        merged: list[dict[str, datetime]] = []
        for start, end, amps in sorted(self.amps.get(vehicle_id, [])):
            if amps <= 0:
                continue
            if merged and merged[-1]["end"] == start:
                merged[-1]["end"] = end
            else:
                merged.append({"start": start, "end": end})
        return merged

    def amps_at(self, vehicle_id: str, moment: datetime) -> float | None:
        for start, end, amps in self.amps.get(vehicle_id, []):
            if start <= moment < end:
                return amps
        return None


def _by_need(
    wanted: dict[str, float], need: dict[str, float], floor: dict[str, float], room: float
) -> dict[str, float]:
    """Share ``room`` amps between cars by the kWh each still needs.

    No car gets more than it wants, and none less than a charger can give:
    when there is not room for all of them at that, the car that needs the
    least waits. What a car does not take goes to the others.
    """
    cars = [vid for vid in wanted if wanted[vid] > EPSILON]
    while cars:
        if sum(floor[vid] for vid in cars) > room + EPSILON:
            # Not room for all of them at the least: the one that needs the least waits.
            cars.remove(min(cars, key=lambda vid: need[vid]))
            continue
        given = {vid: floor[vid] for vid in cars}
        left = room - sum(given.values())
        open_cars = [vid for vid in cars if wanted[vid] > given[vid] + EPSILON]
        while left > EPSILON and open_cars:
            total = sum(need[vid] for vid in open_cars) or float(len(open_cars))
            shares = {vid: left * (need[vid] / total if total else 1 / len(open_cars)) for vid in open_cars}
            for vid in list(open_cars):
                extra = min(shares[vid], wanted[vid] - given[vid])
                given[vid] += extra
                left -= extra
                if wanted[vid] - given[vid] <= EPSILON:
                    open_cars.remove(vid)
            if all(shares[vid] <= EPSILON for vid in shares):
                break
        return given
    return {}


def plan_supply(
    slots: Sequence[PriceSlot],
    cars: Sequence[SharedCar],
    now: datetime,
    *,
    limit: float,
    house: Callable[[PriceSlot], float],
    share: str = "queue",
) -> SupplyPlan:
    """Share ``limit`` amps (per phase) between ``cars`` over ``slots``, the house first.

    Rounds over the slots, cheapest first (earlier first at the same price):
    every car's ``must_kwh``, then the rest up to ``want_kwh``. Each of the
    two first in the slots the car's own rules allow, then what is still
    missing in the slots it would rather ``avoid``: its rules are followed as
    far as its target allows, and the target comes first. In a
    slot the cars take their turn by priority, then by the earliest ready-by
    time. A car takes what it still needs, at most its own maximum, and never
    less than a charger can give; a car that can only be on or off takes its
    full current or waits.

    With ``share="need"`` the cars of the same priority share a slot there is
    not room for all of them in by the kWh each still needs, instead of the
    first taking its fill. That plan is used only when it leaves no car
    further from what it must have than taking turns does.
    """
    queue = _best(slots, cars, now, limit=limit, house=house, by_need=False)
    if share != "need" or len(cars) < 2:
        return queue
    need = _best(slots, cars, now, limit=limit, house=house, by_need=True)
    worse = any(need.short_kwh.get(vid, 0.0) > queue.short_kwh.get(vid, 0.0) + 0.1 for vid in need.short_kwh)
    return queue if worse else need


def _worse(plan: SupplyPlan, than: SupplyPlan) -> bool:
    return any(plan.short_kwh.get(vid, 0.0) > than.short_kwh.get(vid, 0.0) + 0.1 for vid in plan.short_kwh)


def _best(
    slots: Sequence[PriceSlot],
    cars: Sequence[SharedCar],
    now: datetime,
    *,
    limit: float,
    house: Callable[[PriceSlot], float],
    by_need: bool,
) -> SupplyPlan:
    """The joint plan, where a car charging now with a little left finishes first (rule 29), when no car ends
    shorter for it; else as before."""
    plain = _plan_supply(slots, cars, now, limit=limit, house=house, by_need=by_need, finish=False)
    if len(cars) < 2 or not any(car.finishing for car in cars):
        return plain
    finish = _plan_supply(slots, cars, now, limit=limit, house=house, by_need=by_need, finish=True)
    return plain if _worse(finish, plain) else finish


def _plan_supply(
    slots: Sequence[PriceSlot],
    cars: Sequence[SharedCar],
    now: datetime,
    *,
    limit: float,
    house: Callable[[PriceSlot], float],
    by_need: bool,
    finish: bool = False,
) -> SupplyPlan:
    usable = [slot for slot in slots if slot.end > now]
    capacity: dict[datetime, float] = {}
    shown: list[tuple[datetime, datetime, float, float]] = []
    for slot in usable:
        expected = max(0.0, house(slot))
        capacity[slot.start] = max(0.0, limit - expected)
        shown.append((slot.start, slot.end, limit, expected))
    amps: dict[str, dict[datetime, float]] = {car.vehicle_id: {} for car in cars}
    left_must = {car.vehicle_id: max(0.0, car.must_kwh) for car in cars}
    left_want = {car.vehicle_id: max(0.0, car.want_kwh - car.must_kwh) for car in cars}
    order = sorted(cars, key=lambda car: (car.priority, car.deadline or datetime.max.replace(tzinfo=now.tzinfo)))
    ranked = sorted(usable, key=lambda slot: (slot.price, slot.start))

    def ask(car: SharedCar, slot: PriceSlot, need: float, hours: float) -> float:
        """What the car would take of the slot when it had it to itself."""
        room = capacity[slot.start]
        given = amps[car.vehicle_id].get(slot.start, 0.0)
        top = min(car.max_amps - given, room)
        if car.adjustable:
            wanted = min(top, amps_for(need / hours, car.phases))
            if given + wanted < car.min_amps:
                wanted = car.min_amps - given if top >= car.min_amps - given else 0.0
            return wanted
        return car.max_amps if given == 0 and room >= car.max_amps - EPSILON else 0.0

    def give(car: SharedCar, slot: PriceSlot, wanted: float, left: dict[str, float], hours: float) -> None:
        if wanted <= EPSILON:
            return
        vid = car.vehicle_id
        amps[vid][slot.start] = amps[vid].get(slot.start, 0.0) + wanted
        capacity[slot.start] -= wanted
        left[vid] = max(0.0, left[vid] - kw(wanted, car.phases) * hours)

    # A car charging now in its plan keeps what it had in this slot: the other cars' share in it is as it was.
    by_start = {slot.start: slot for slot in usable}
    for car in order:
        for start, _end, had in car.running:
            held = by_start.get(start)
            if held is None or (car.deadline is not None and held.end > car.deadline + timedelta(seconds=1)):
                continue
            span = (held.end - max(held.start, now)).total_seconds() / 3600
            if span <= EPSILON:
                continue
            for part in (left_must, left_want):
                if part[car.vehicle_id] > EPSILON:
                    given = amps[car.vehicle_id].get(held.start, 0.0)
                    keep = min(ask(car, held, part[car.vehicle_id], span), max(0.0, had - given))
                    if car.steady and car.adjustable:
                        keep = max(keep, min(max(0.0, had - given), car.max_amps - given, capacity[held.start]))
                    give(car, held, keep, part, span)

    if finish:
        # A car charging now with a little left finishes now: this slot, and the next for what is left, before the
        # other cars take them (rule 29).
        later = sorted((slot for slot in usable if slot.end > now), key=lambda slot: slot.start)
        for car in order:
            if not car.finishing or not later:
                continue
            span = (later[0].end - max(later[0].start, now)).total_seconds() / 3600
            cap = kw(car.max_amps, car.phases) * (span + FINISH_WITHIN.total_seconds() / 3600)
            if left_must[car.vehicle_id] + left_want[car.vehicle_id] > cap + EPSILON:
                continue
            for slot in later[:2]:
                if car.deadline is not None and slot.end > car.deadline + timedelta(seconds=1):
                    break
                hours = (slot.end - max(slot.start, now)).total_seconds() / 3600
                for part in (left_must, left_want):
                    if part[car.vehicle_id] > EPSILON and hours > EPSILON:
                        give(car, slot, ask(car, slot, part[car.vehicle_id], hours), part, hours)

    def near(car: SharedCar, slot: PriceSlot) -> bool:
        """The slot is next to one the car has: what it gets there makes a time it charges longer, not a new one."""
        mine = amps[car.vehicle_id]
        return any(
            value > EPSILON and (start == slot.end or slot_ends.get(start) == slot.start)
            for start, value in mine.items()
        )

    slot_ends = {slot.start: slot.end for slot in usable}
    # Steered by the week plan (``steady``), what a car still needs beyond the week's hours goes first in the slots
    # next to the ones it has, cheapest first, and only then anywhere (2.5.2bNN: a new time to charge is a start, a
    # stop and a current for a charger that counts its commands). Without a steered car the passes are as before.
    steered = any(car.steady for car in cars)
    passes: list[tuple[dict[str, float], str]] = []
    # A car with the week's parts (``week``) first gets its part of each of its hours ("part"), so a car before it in
    # the queue does not take the room the week gave it; then its own hours as before ("strict"), for what the week's
    # parts did not hold.
    parted = any(car.week is not None for car in cars)
    for part in (left_must, left_want):
        if parted:
            passes.append((part, "part"))
        passes.append((part, "strict"))
        if steered:
            passes.append((part, "near"))
        passes.append((part, "any"))

    def due(car: SharedCar, slot: PriceSlot, left: dict[str, float], hours: float, mode: str) -> float:
        """What the car still needs that the slot may give it: in the "part" pass its week part at most. A part under
        what a charger gives at the least is the week's turns in that hour (``share.hour_shares``): not given here, or
        the car took its least for the whole hour and the other car had no room; the strict pass shares it as before."""
        need = left[car.vehicle_id]
        if mode == "part":
            if car.week is None or not car.adjustable or hours <= EPSILON:
                return 0.0
            had = kw(amps[car.vehicle_id].get(slot.start, 0.0), car.phases) * hours
            part = car.week(slot)
            if part < kw(car.min_amps, car.phases) * hours - EPSILON:
                return 0.0
            need = min(need, max(0.0, part - had))
        return need

    def sweep(left: dict[str, float], mode: str) -> bool:
        given_any = False
        strict = mode in ("strict", "part")
        for slot in ranked:
            start = max(slot.start, now)
            hours = (slot.end - start).total_seconds() / 3600
            if hours <= EPSILON:
                continue
            takers = [
                car
                for car in order
                if left[car.vehicle_id] > EPSILON
                and not (car.deadline is not None and slot.end > car.deadline + timedelta(seconds=1))
                and not (strict and car.avoid is not None and car.avoid(slot))
                and not (left is left_want and car.never is not None and car.never(slot))
                and (mode != "near" or (car.steady and near(car, slot)))
            ]
            if mode == "part":
                # The week's parts only where they fit the room at once, each at least at its least current: where
                # they do not, the week has the cars take turns in the hour, and the strict pass gives the slot to one
                # at a time as before (29/12: the first car took its least for every hour of the night and the other
                # car was put in the evening).
                takers = [car for car in takers if due(car, slot, left, hours, mode) > EPSILON]
                drawn = sum(
                    max(car.min_amps, amps_for(due(car, slot, left, hours, mode) / hours, car.phases))
                    + amps[car.vehicle_id].get(slot.start, 0.0)
                    for car in takers
                )
                if len(takers) > 1 and drawn > capacity[slot.start] + EPSILON:
                    continue
            if not takers:
                continue
            before = {car.vehicle_id: left[car.vehicle_id] for car in takers}
            if not by_need:
                for car in takers:
                    if (need := due(car, slot, left, hours, mode)) > EPSILON:
                        give(car, slot, ask(car, slot, need, hours), left, hours)
            else:
                for priority in sorted({car.priority for car in takers}):
                    group = [car for car in takers if car.priority == priority]
                    # A car that is only on or off takes its turn as before.
                    for car in group:
                        if not car.adjustable:
                            give(car, slot, ask(car, slot, left[car.vehicle_id], hours), left, hours)
                    flexible = [car for car in group if car.adjustable]
                    wanted = {
                        car.vehicle_id: ask(car, slot, need, hours)
                        if (need := due(car, slot, left, hours, mode)) > EPSILON
                        else 0.0
                        for car in flexible
                    }
                    if sum(wanted.values()) <= capacity[slot.start] + EPSILON:
                        shares = wanted
                    else:
                        floor = {
                            car.vehicle_id: max(0.0, car.min_amps - amps[car.vehicle_id].get(slot.start, 0.0))
                            for car in flexible
                        }
                        shares = _by_need(wanted, {vid: left[vid] for vid in wanted}, floor, capacity[slot.start])
                    for car in flexible:
                        give(car, slot, shares.get(car.vehicle_id, 0.0), left, hours)
            given_any = given_any or any(left[vid] < value - EPSILON for vid, value in before.items())
        return given_any

    for left, mode in passes:
        if mode != "near":
            sweep(left, mode)
            continue
        for _round in range(len(ranked)):  # each slot it gets can make the next one near
            if not sweep(left, mode):
                break

    # In one go: the same kWh, from the first slot the car got, slot after slot (rule 25). Its own slots are among
    # them, so it gets at least what it had, and ends no later.
    def slot_hours(slot: PriceSlot) -> float:
        return (slot.end - max(slot.start, now)).total_seconds() / 3600

    for car in order:
        mine = amps[car.vehicle_id]
        had_amps = {start: value for start, value in mine.items() if value > EPSILON}
        if not car.one_go or len(had_amps) < 2:
            continue
        first = min(had_amps)
        total = sum(kw(value, car.phases) * slot_hours(by_start[start]) for start, value in had_amps.items())
        for start, value in had_amps.items():
            capacity[start] += value
        mine.clear()
        rest = {car.vehicle_id: total}
        for slot in usable:
            if rest[car.vehicle_id] <= EPSILON:
                break
            hours = slot_hours(slot)
            if slot.start < first or hours <= EPSILON:
                continue
            if slot.start not in had_amps and (
                (car.deadline is not None and slot.end > car.deadline + timedelta(seconds=1))
                or (car.never is not None and car.never(slot))
            ):
                continue
            room = capacity[slot.start]
            if car.adjustable:
                take = min(car.max_amps, room, amps_for(rest[car.vehicle_id] / hours, car.phases))
                if take < car.min_amps:
                    take = car.min_amps if room >= car.min_amps else 0.0
            else:
                take = car.max_amps if room >= car.max_amps - EPSILON else 0.0
            give(car, slot, take, rest, hours)
        short = left_must[car.vehicle_id] + left_want[car.vehicle_id] + rest[car.vehicle_id]
        left_must[car.vehicle_id] = 0.0
        left_want[car.vehicle_id] = short

    # Whole amps where the chargers are set to the plan (no guard, ``whole``): two cars at 9.5 A each on 19 A of room
    # were set to 10 A each (rule 41; 29/12: 25 A without a meter, 20 quarters over the limit). In a slot the rounded
    # currents would take more than the room, the cars with the week's parts are rounded down, the last in the queue
    # first.
    whole = [car for car in order if car.week is not None and car.whole and car.adjustable]
    if whole:
        for start, _end, top, house_amps in shown:
            room = max(0.0, top - house_amps)
            for car in reversed(whole):
                if sum(float(int(per.get(start, 0.0) + 0.5)) for per in amps.values()) <= room + EPSILON:
                    break
                value = amps[car.vehicle_id].get(start, 0.0)
                if value > EPSILON and value != int(value):
                    low = float(int(value))
                    amps[car.vehicle_id][start] = low if low >= car.min_amps - EPSILON else 0.0

    ends = {slot.start: slot.end for slot in usable}
    return SupplyPlan(
        amps={
            vid: sorted((start, ends[start], round(value, 1)) for start, value in per.items() if value > EPSILON)
            for vid, per in amps.items()
        },
        short_kwh={vid: round(left_must[vid] + left_want[vid], 2) for vid in amps},
        capacity=shown,
    )
