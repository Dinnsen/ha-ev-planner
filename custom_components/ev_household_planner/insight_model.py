"""What Insight learns from its log, and what it expects: pure functions, no Home Assistant.

- ``needs``: what each of a car's days took (kWh), from its km and what a km costs at that temperature.
- ``quantile``: the kWh a weekday stays under ``p`` of the time; once a weekday has been seen a few times its own days
  weigh three quarters of the whole, and newer weeks more than old ones.
- ``reach``: how many nights a car can do without the charger and still have enough for a hard day.
- ``choose``: which of the cars that share a charger gets it tonight, or none when a cheaper
  night is likely and both can wait.

The expectation never lowers a car under what a hard day takes. Simulated on a household's real
driving, charging only what tomorrow looked like left a car short some thirty mornings a year.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import pairwise
from math import erf, sqrt
from typing import Any

DEFAULT_KWH_KM = 0.18
HALF_LIFE_WEEKS = 6.0
SAME_WEEKDAY = 3.0
# "Ugedagens egne dage bestemmer dens hårde dag" (rule 42): a weekday seen PARITY_MIN times is learned from its own days
# above all; they weigh this share of the whole, the other days the rest. Until then the same weekday counts
# SAME_WEEKDAY times as much as another day, as before. With only that, a weekday was about a third of the weight
# whatever was seen: a Saturday of 200 km every week was planned as an ordinary day at a level under two thirds (the
# car left with 27 %), and at 90 % that Saturday was every other day's hard day too.
OWN_SHARE = 0.75
# "Forskellige lige og ulige uger" (GitHub #48; 2.5.2b4): a weekday of the even or the odd weeks is learned on its
# own once it has been seen this many times; until then the weekday counts, both kinds of week together.
PARITY_MIN = 3
# Days of driving before a car's pattern is used for anything.
RIPE_DAYS = 28
RESERVE = 0.10
TOP = 0.80
LOOKAHEAD = 4
MIN_PROBABILITY = 0.70
# How careful the household wants it, from bold (0) to every night (10): what a hard day is, the reserve
# kept on top of it, how the days after tomorrow are counted, and whether a car that is not full gets the
# charger every night. Eleven steps since 2.5.0b32 (six before: an old step n is 2n now). These are the steps
# until the household's own days fit them (fitted_styles).
STYLES: tuple[dict[str, Any], ...] = (
    {"level": 0.60, "reserve": 0.05, "rest": 0.5, "every": False},
    {"level": 0.65, "reserve": 0.05, "rest": 0.5, "every": False},
    {"level": 0.70, "reserve": 0.05, "rest": 0.5, "every": False},
    {"level": 0.75, "reserve": 0.05, "rest": 0.5, "every": False},
    {"level": 0.80, "reserve": 0.05, "rest": 0.5, "every": False},
    {"level": 0.85, "reserve": 0.08, "rest": 0.5, "every": False},
    {"level": 0.90, "reserve": 0.10, "rest": 0.5, "every": False},
    {"level": 0.90, "reserve": 0.13, "rest": 0.5, "every": False},
    {"level": 0.95, "reserve": 0.15, "rest": 0.5, "every": False},
    {"level": 0.95, "reserve": 0.20, "rest": 0.5, "every": False},
    {"level": 0.90, "reserve": 0.10, "rest": 0.9, "every": True},
)
DEFAULT_STYLE = 6
# The forecast's error (relative, one standard deviation) a number of nights ahead, until it is learned.
DEFAULT_ERROR = (0.10, 0.17, 0.24, 0.31, 0.38, 0.45)
MILD = 15.0


def phi(value: float) -> float:
    return 0.5 * (1 + erf(value / sqrt(2)))


def efficiency(days: Mapping[str, Mapping[str, Any]]) -> tuple[float, float]:
    """kWh per km on a mild day, and how much more each degree under 15 °C costs (a share)."""
    rows = [
        (float(day["used"]) / float(day["km"]), day.get("temp"))
        for day in days.values()
        if (day.get("km") or 0) >= 20 and (day.get("used") or 0) > 0 and 0.08 <= day["used"] / day["km"] <= 0.45
    ]
    if len(rows) < 7:
        return DEFAULT_KWH_KM, 0.0
    mild = [value for value, temp in rows if temp is None or temp >= MILD - 5]
    base = sum(mild) / len(mild) if len(mild) >= 5 else sum(value for value, _ in rows) / len(rows)
    cold = [(MILD - float(temp), value / base - 1) for value, temp in rows if temp is not None and temp < MILD]
    slope = 0.0
    if len(cold) >= 10 and (weight := sum(degrees * degrees for degrees, _ in cold)) > 0:
        slope = sum(degrees * extra for degrees, extra in cold) / weight
    return round(base, 4), round(min(0.04, max(0.0, slope)), 4)


def cost_per_km(base: float, slope: float, temperature: float | None) -> float:
    return base * (1 + slope * max(0.0, MILD - temperature)) if temperature is not None else base


def needs(days: Mapping[str, Mapping[str, Any]], base: float, slope: float) -> list[tuple[date, float]]:
    """Each logged day as (day, kWh it took): km at that day's temperature, else what the battery fell."""
    out = []
    for key, day in days.items():
        try:
            moment = date.fromisoformat(key)
        except ValueError:
            continue
        if day.get("off") and not (day.get("km") or day.get("used")):
            continue  # "Ingen afgang", and the car stood still: not a day to learn from (rule 16)
        if day.get("km") is not None:
            out.append((moment, float(day["km"]) * cost_per_km(base, slope, day.get("temp"))))
        elif day.get("used") is not None:
            out.append((moment, float(day["used"])))
    return sorted(out)


def week_parity(day: date) -> int:
    """0 in an even week, 1 in an odd one (the ISO week's number)."""
    return day.isocalendar().week % 2


def day_row(share: Sequence[Sequence[float]], moment: datetime) -> Sequence[float]:
    """A weekday's row of how often the car is home: of its kind of week when it has both (14 rows), else the
    weekday's."""
    if len(share) == 14:
        return share[moment.weekday() + 7 * week_parity(moment.date())]
    return share[moment.weekday()]


def quantile(
    history: Sequence[tuple[date, float]], weekday: int, p: float, today: date, parity: int | None = None
) -> float | None:
    """What a weekday stays under ``p`` of the time (kWh), weighing the same weekday and newer weeks most.

    A weekday seen ``PARITY_MIN`` times weighs ``OWN_SHARE`` of the whole (its own days decide its hard day; rule 42);
    until then it counts ``SAME_WEEKDAY`` times as much as another day.

    ``parity`` (0 even, 1 odd; None: both): the same weekday of that kind of week weighs the most, once it has been
    seen ``PARITY_MIN`` times; until then the weekday does, as without it.
    """
    if (
        parity is not None
        and sum(day.weekday() == weekday and week_parity(day) == parity for day, _ in history) < PARITY_MIN
    ):
        parity = None

    def same(day: date) -> bool:
        return day.weekday() == weekday and (parity is None or week_parity(day) == parity)

    def age(day: date) -> float:
        return float(0.5 ** (max(0, (today - day).days) / 7 / HALF_LIFE_WEEKS))

    own = sum(age(day) for day, _ in history if same(day))
    rest = sum(age(day) for day, _ in history if not same(day))
    if sum(same(day) for day, _ in history) >= PARITY_MIN and own > 0 and rest > 0:
        # Seen often enough: the weekday's own days are OWN_SHARE of the whole (rule 42).
        def weigh(day: date) -> float:
            return age(day) * (OWN_SHARE / own if same(day) else (1 - OWN_SHARE) / rest)

    else:

        def weigh(day: date) -> float:
            return age(day) * (SAME_WEEKDAY if same(day) else 1)

    weighted = sorted((value, weigh(day)) for day, value in history)
    total = sum(weight for _, weight in weighted)
    if not weighted or total <= 0:
        return None
    seen = 0.0
    for value, weight in weighted:
        seen += weight
        if seen >= p * total:
            return value
    return weighted[-1][0]


@dataclass
class CarOutlook:
    """A car tonight: what it has, what the coming days are expected to take, how long it can wait."""

    vehicle_id: str
    soc_kwh: float
    capacity: float
    target_kwh: float
    history: Sequence[tuple[date, float]]
    today: date
    level: float = 0.90
    known_need: float = 0.0  # a trip in the calendar tomorrow (kWh), which the pattern cannot know
    reserve: float = RESERVE  # kept on top of a hard day, of the battery
    rest: float = 0.9  # how the days after tomorrow are counted (0.5: a typical day)
    # The price from now till the morning, and in each of the coming days (morning to morning), at the
    # hours this car is usually home: by day as well as by night. None: the household's night prices count.
    now_price: float | None = None
    later: Sequence[float | None] | None = None
    # "Forskellige lige og ulige uger": each weekday of the even and the odd weeks on its own (GitHub #48).
    parity: bool = False

    @property
    def ripe(self) -> bool:
        return len(self.history) >= RIPE_DAYS

    def need(self, ahead: int, p: float) -> float:
        day = self.today + timedelta(days=ahead)
        return quantile(self.history, day.weekday(), p, self.today, week_parity(day) if self.parity else None) or 0.0

    def floor(self, ahead: int = 1) -> float:
        """What the car must have the morning ``ahead`` days from now: a hard day and the reserve."""
        wanted = self.need(ahead, self.level) + self.reserve * self.capacity
        if ahead == 1:
            wanted = max(wanted, self.known_need)
        return min(self.target_kwh, wanted)

    @property
    def reach(self) -> int:
        """The nights the car can do without the charger (0: it must charge tonight)."""
        left = self.soc_kwh
        if left < self.floor(1) - 1e-6:
            return 0
        nights = 1
        for ahead in range(1, LOOKAHEAD):
            left -= self.need(ahead, self.rest)
            if left < self.floor(ahead + 1):
                break
            nights = ahead + 1
        return nights

    def as_dict(self) -> dict[str, Any]:
        return {
            "soc_kwh": round(self.soc_kwh, 1),
            "p50": round(self.need(1, 0.5), 1),
            "p90": round(self.need(1, 0.9), 1),
            "floor": round(self.floor(1), 1),
            "floor_pct": round(self.floor(1) / self.capacity * 100) if self.capacity else None,
            "reach": self.reach,
            "ripe": self.ripe,
            "now_price": self.now_price,
            "later": list(self.later) if self.later is not None else None,
        }


def chance_cheaper(tonight: float | None, later: Sequence[float | None], errors: Sequence[float]) -> float:
    """How likely one of the coming nights is cheaper than tonight, from the forecast and its error."""
    best = 0.0
    if tonight is None:
        return best
    for index, price in enumerate(later):
        if price is None or price <= 0:
            continue
        error = errors[min(index, len(errors) - 1)] if errors else DEFAULT_ERROR[min(index, 5)]
        best = max(best, phi((tonight - price) / (max(error, 0.01) * price)))
    return round(best, 3)


def choose(
    cars: Sequence[CarOutlook],
    tonight: float | None,
    later: Sequence[float | None],
    errors: Sequence[float],
    *,
    every: bool = True,
) -> dict[str, Any]:
    """Which car gets the charger tonight (``pick``), or none (``wait``), and why.

    Without ``every`` a car charges only the night it must, or when two would otherwise meet at the
    charger; with it, the car that is not full and reaches its floor first gets every night.
    """
    cars = [car for car in cars if car.ripe]
    if not cars:
        return {"pick": None, "wait": False, "reason": "learning", "both": False, "chance": 0.0}
    reach = {car.vehicle_id: car.reach for car in cars}
    must = [car for car in cars if reach[car.vehicle_id] == 0]
    shortest, longest = min(reach.values()), max(reach.values())

    # Each car against its own coming days, at the hours it is usually home (by day too): waiting needs a
    # cheaper chance for every car that is not full.
    def own(car: CarOutlook) -> float:
        if car.later is None:
            return chance_cheaper(tonight, later[: max(1, shortest - 1)], errors)
        mine = car.now_price if car.now_price is not None else tonight
        return chance_cheaper(mine, list(car.later)[: max(1, reach[car.vehicle_id] - 1)], errors)

    waiting = [car for car in cars if car.soc_kwh < car.target_kwh - 0.5] or cars
    chance = min(own(car) for car in waiting)
    result: dict[str, Any] = {"both": len(must) >= 2, "chance": chance, "wait": False}
    if must:
        pick = max(must, key=lambda car: (car.floor(1) - car.soc_kwh) / car.capacity)
        return {**result, "pick": pick.vehicle_id, "reason": "needed"}
    below = [car for car in cars if car.soc_kwh < car.target_kwh - 0.5]
    if not below:
        return {**result, "pick": None, "reason": "full"}
    if len(cars) > 1 and shortest <= 1 and shortest == longest:
        # Both reach their floor tomorrow night: take one of them now, so they do not meet at the charger.
        pick = min(below, key=lambda car: car.soc_kwh / car.capacity)
        return {**result, "pick": pick.vehicle_id, "reason": "apart"}
    if shortest >= 2 and (len(cars) == 1 or longest >= 3) and chance >= MIN_PROBABILITY:
        return {**result, "pick": None, "wait": True, "reason": "cheaper"}
    if not every:
        return {**result, "pick": None, "reason": "enough"}
    pick = min(below, key=lambda car: (reach[car.vehicle_id], car.soc_kwh / car.capacity))
    return {**result, "pick": pick.vehicle_id, "reason": "soonest"}


def home_share(
    trips: Iterable[tuple[datetime, datetime, str | None, str | None]],
    first: date,
    last: date,
    home: str = "home",
    parity: bool = False,
) -> list[list[float]]:
    """How often the car is home at each hour of each weekday (Monday first, 0 to 1), from its trips.

    Away from a trip that leaves home until one that comes back; ``trips`` in local time, oldest first.

    ``parity``: 14 rows, the even weeks' Monday to Sunday and then the odd weeks' (read with ``day_row``). A weekday
    of one kind of week seen fewer than ``PARITY_MIN`` times has the weekday's row (GitHub #48; 2.5.2b4).
    """
    away = [[0] * 24 for _ in range(14)]
    seen = [0] * 14
    out_at: datetime | None = None
    spans: list[tuple[datetime, datetime]] = []
    for start, end, origin, place in trips:
        if origin == home and out_at is None:
            out_at = start
        if place == home and out_at is not None:
            spans.append((out_at, end))
            out_at = None
    day = first
    while day <= last:
        seen[day.weekday() + 7 * week_parity(day)] += 1
        day += timedelta(days=1)
    for begin, end in spans:
        moment = begin.replace(minute=30, second=0, microsecond=0)
        if moment < begin:
            moment += timedelta(hours=1)
        while moment < end:
            if first <= moment.date() <= last:
                away[moment.weekday() + 7 * week_parity(moment.date())][moment.hour] += 1
            moment += timedelta(hours=1)

    def share(rows: Sequence[int]) -> list[float]:
        days = sum(seen[row] for row in rows)
        return [1.0 - sum(away[row][hour] for row in rows) / days if days else 1.0 for hour in range(24)]

    plain = [share((wd, wd + 7)) for wd in range(7)]
    if not parity:
        return plain
    return [share((row,)) if seen[row] >= PARITY_MIN else plain[row % 7] for row in range(14)]


def back_home(
    trips: Iterable[tuple[datetime, datetime, str | None, str | None]],
    left: datetime,
    home: str = "home",
    near: timedelta = timedelta(minutes=90),
    least: int = 3,
) -> datetime | None:
    """When a car that left home at ``left`` is usually back: its outings that began near that time of day.

    An outing runs from a trip that leaves home to the one that comes back. Only outings on the same kind of day
    (a weekday, or the weekend) and within ``near`` of the clock; the median of their lengths. None with fewer than
    ``least`` (PLANREGLER.md, rule 8; 2.5.0b84).
    """
    spans: list[tuple[datetime, datetime]] = []
    out_at: datetime | None = None
    for start, end, origin, place in trips:
        if origin == home and out_at is None:
            out_at = start
        if place == home and out_at is not None:
            spans.append((out_at, end))
            out_at = None
    clock = left.hour * 60 + left.minute
    lengths = []
    for begin, end in spans:
        if (begin.weekday() < 5) != (left.weekday() < 5):
            continue
        apart = abs(begin.hour * 60 + begin.minute - clock)
        if min(apart, 1440 - apart) <= near.total_seconds() / 60:
            lengths.append(end - begin)
    if len(lengths) < least:
        return None
    lengths.sort()
    middle = len(lengths) // 2
    length = lengths[middle] if len(lengths) % 2 else (lengths[middle - 1] + lengths[middle]) / 2
    return left + length


def home_price(
    prices: Mapping[str, Sequence[float | None]],
    begin: datetime,
    end: datetime,
    share: Sequence[Sequence[float]] | None,
    hours: int = 3,
) -> float | None:
    """The mean of the cheapest hours from ``begin`` to ``end`` (local) at which the car is usually home."""
    known: list[float] = []
    moment = begin.replace(minute=0, second=0, microsecond=0)
    while moment < end:
        price = (prices.get(moment.date().isoformat()) or [None] * 24)[moment.hour]
        home = share is None or day_row(share, moment)[moment.hour] >= 0.5
        if price is not None and home:
            known.append(price)
        moment += timedelta(hours=1)
    if len(known) < hours:
        return None
    known.sort()
    return round(sum(known[:hours]) / hours, 4)


def night_price(
    prices: Mapping[str, Sequence[float | None]], day: date, start: int, end: int, hours: int = 3
) -> float | None:
    """The mean of the cheapest hours of the night that begins on ``day`` (from ``start`` to ``end`` o'clock)."""
    first = prices.get(day.isoformat()) or []
    second = prices.get((day + timedelta(days=1)).isoformat()) or []
    night = list(first[start:end]) if start < end else [*first[start:], *second[:end]]
    known = sorted(price for price in night if price is not None)
    if len(known) < hours:
        return None
    return round(sum(known[:hours]) / hours, 4)


def forecast_errors(
    forecasts: Mapping[str, Mapping[str, Any]], prices: Mapping[str, Sequence[float | None]]
) -> list[float]:
    """The forecast's relative error for each day ahead, where at least 48 hours can be compared.

    Since 2.5.2b1 the error of the forecast as Insight corrects it (``forecast_quality``), its bias included: before,
    only the spread counted, and a forecast that was always half the price looked sure.
    """
    errors: list[float] = forecast_quality(forecasts, prices)["errors"]
    return errors


# ----------------------------------------------------------------------
# The forecast's correction (PLANREGLER.md, rule 19; 2.5.2b1)
#
# Energi Data Service's forecast (Carnot) is compared with the published price of the same hour once that is known.
# What it was off by, in kr, is learned for each number of days ahead and each part of the day (night, day, evening),
# newer days counting the most; the forecast Insight plans with is the forecast plus that. Few comparisons correct
# little: the correction grows with the days it is learned from.

FORECAST_LEADS = 6
# Night 21-06, day 06-17, evening 17-21 (the grid's dear hours).
PART_NAMES = ("night", "day", "evening")
CORRECTION_HALF_LIFE = 7.0
# Days of comparisons a correction is weighed against: with n days, n / (n + this) of what was found.
CORRECTION_PRIOR_DAYS = 2.0
# Days a lead (days ahead) needs of its own before it goes by itself rather than by all leads together.
CORRECTION_OWN_DAYS = 3
# Comparisons older than this are not used (their weight is under half a percent).
CORRECTION_WINDOW_DAYS = 56
# The forecasts the quality is played over (walk-forward: each corrected only by what was known when it was made).
QUALITY_SNAPSHOTS = 60
NO_CORRECTION: tuple[tuple[float, float, float], ...] = tuple((0.0, 0.0, 0.0) for _ in range(FORECAST_LEADS))


def day_part(hour: int) -> int:
    """0 night (21-06), 1 day (06-17), 2 evening (17-21)."""
    return 2 if 17 <= hour <= 20 else 1 if 6 <= hour <= 16 else 0


@dataclass(frozen=True)
class ForecastPair:
    """One hour a forecast said something about, and what it became."""

    made: date
    day: date
    hour: int
    lead: int
    expected: float
    actual: float


def forecast_pairs(
    forecasts: Mapping[str, Mapping[str, Any]], prices: Mapping[str, Sequence[float | None]]
) -> list[ForecastPair]:
    """Every hour of the kept forecasts whose published price is known."""
    out: list[ForecastPair] = []
    for made_key, forecast in forecasts.items():
        try:
            start = datetime.fromisoformat(str(forecast.get("start")))
            made = date.fromisoformat(str(forecast.get("made") or made_key)[:10])
        except ValueError:
            continue
        for index, expected in enumerate(forecast.get("prices") or []):
            moment = start + timedelta(hours=index)
            actual = (prices.get(moment.date().isoformat()) or [None] * 24)[moment.hour]
            if expected is None or actual is None:
                continue
            lead = min(FORECAST_LEADS, max(1, (moment.date() - made).days))
            out.append(ForecastPair(made, moment.date(), moment.hour, lead, float(expected), float(actual)))
    return out


def _weighted_median(items: Sequence[tuple[float, float]]) -> float:
    ordered = sorted(items)
    half = sum(weight for _, weight in ordered) / 2
    total = 0.0
    for value, weight in ordered:
        total += weight
        if total >= half:
            return value
    return ordered[-1][0]


def forecast_correction(pairs: Sequence[ForecastPair], today: date) -> tuple[tuple[float, float, float], ...]:
    """The kr to add to the forecast, for each lead (1-6 days ahead) and part of the day, from hours before today.

    Only hours whose day is before ``today`` count (on ``today`` they are what is being played against).
    """
    first = today - timedelta(days=CORRECTION_WINDOW_DAYS)
    used = [pair for pair in pairs if first <= pair.day < today]
    if not used:
        return NO_CORRECTION

    def estimate(group: Sequence[ForecastPair]) -> tuple[float, int]:
        days = len({pair.day for pair in group})
        if not days:
            return 0.0, 0
        items = [
            (pair.actual - pair.expected, 0.5 ** ((today - pair.day).days / CORRECTION_HALF_LIFE)) for pair in group
        ]
        return _weighted_median(items) * days / (days + CORRECTION_PRIOR_DAYS), days

    table = []
    for lead in range(1, FORECAST_LEADS + 1):
        row = []
        for part in range(3):
            own, days = estimate([p for p in used if p.lead == lead and day_part(p.hour) == part])
            if days < CORRECTION_OWN_DAYS:
                # Too few of its own: the nearest leads, then all leads together.
                near = [p for p in used if abs(p.lead - lead) <= 1 and day_part(p.hour) == part]
                own, days = estimate(near)
                if days < CORRECTION_OWN_DAYS:
                    own, _ = estimate([p for p in used if day_part(p.hour) == part])
            row.append(round(own, 4))
        table.append((row[0], row[1], row[2]))
    return tuple(table)


def forecast_made(forecasts: Mapping[str, Mapping[str, Any]], today: date) -> date:
    """The day the forecast in hand was made: the newest one kept, from yesterday or today (PLANREGLER.md, rule 19).

    The correction is learned by how many days a forecast reaches from the day it was made. After midnight the forecast
    in hand is yesterday's until the morning's comes: counted from today, every day of it looked a day nearer, and got
    the smaller correction of a nearer day (12/12: Sunday night 0.37 kr. cheaper at 00.00, and the night's charge
    moved there). Nothing kept that new: today, as before.
    """
    best: date | None = None
    for key, forecast in forecasts.items():
        try:
            made = date.fromisoformat(str(forecast.get("made") or key)[:10])
        except ValueError:
            continue
        if made <= today and (best is None or made > best):
            best = made
    return best if best is not None and (today - best).days <= 1 else today


def corrected_price(price: float, lead: int, hour: int, table: Sequence[Sequence[float]]) -> float:
    """A forecast price with the correction for its lead and hour."""
    row = table[min(FORECAST_LEADS, max(1, lead)) - 1] if table else (0.0, 0.0, 0.0)
    return round(price + row[day_part(hour)], 4)


# ----------------------------------------------------------------------
# The full charge (PLANREGLER.md, rule 21; the owner 7/12, 2.5.2b18)


def full_due_ahead(last: str | None, every: int, today: date) -> int:
    """How many days from today a full charge is due: from the day before ``every`` days have gone since the last.

    A full charge planned in that last day counts, so the week plan does not fill to 100 % one night and again the
    next (7/12: 100 % Monday night at 1.62 kr., and again Tuesday night at 2.21 kr. for a full charge due Wednesday).
    0 (today) when none has been seen.
    """
    try:
        due = date.fromisoformat(last) + timedelta(days=max(1, every) - 1) if last else today
    except ValueError:
        due = today
    return (due - today).days


# ----------------------------------------------------------------------
# The newest day the forecast can be checked on (PLANREGLER.md, rule 19 B; the owner 7/12, 2.5.2b17)
#
# The correction above learns slowly, on purpose. When the market's level moves, the newest day that has both the
# morning's forecast (made the day before) and its published prices says so at once: what the corrected forecast was
# off on that day, for night, day and evening, is added to the days after it, 30 % less for each day further on.

FRESH_FADE = 0.7
FRESH_MIN_HOURS = 20


def fresh_level(
    forecasts: Mapping[str, Mapping[str, Any]],
    prices: Mapping[str, Sequence[float | None]],
    table: Sequence[Sequence[float]],
) -> tuple[date, tuple[float, float, float]] | None:
    """The newest day with a morning forecast and its published prices, and what the corrected forecast was off there.

    The kr for night, day and evening (published minus corrected forecast); None while no day has both (20 hours).
    """
    best: tuple[date, tuple[float, float, float]] | None = None
    for key, forecast in forecasts.items():
        if not str(key).endswith("e"):
            continue
        try:
            made = date.fromisoformat(str(forecast.get("made") or key)[:10])
            start = datetime.fromisoformat(str(forecast.get("start")))
        except ValueError:
            continue
        day = made + timedelta(days=1)
        actual = prices.get(day.isoformat())
        if not actual or (best is not None and best[0] >= day):
            continue
        sums = [[0.0, 0], [0.0, 0], [0.0, 0]]
        for index, expected in enumerate(forecast.get("prices") or []):
            moment = start + timedelta(hours=index)
            if moment.date() != day or expected is None or moment.hour >= len(actual):
                continue
            real = actual[moment.hour]
            if real is None:
                continue
            part = sums[day_part(moment.hour)]
            part[0] += float(real) - corrected_price(float(expected), 1, moment.hour, table)
            part[1] += 1
        if sum(int(count) for _, count in sums) < FRESH_MIN_HOURS:
            continue
        night, daytime, evening = (round(total / count, 4) if count else 0.0 for total, count in sums)
        best = (day, (night, daytime, evening))
    return best


def fresh_add(level: tuple[date, tuple[float, float, float]] | None, day: date, hour: int) -> float:
    """The kr rule 19 B adds to a forecast hour: the newest day's miss, 30 % less for each day further on."""
    if level is None or day <= level[0]:
        return 0.0
    return round(level[1][day_part(hour)] * FRESH_FADE ** ((day - level[0]).days - 1), 4)


# ----------------------------------------------------------------------
# A forecast's tail of the tariffs alone (PLANREGLER.md, rule 19c; the owner 7/12, 2.5.2b17)
#
# Where Carnot's forecast ends, Energi Data Service fills the rest of the week with the tariffs alone (a spot price of
# nothing): the tariffs' few steps, hour after hour, to the very end. Those hours are no price: Insight goes by the
# usual price of the weekday and hour there instead. Cheap power is never taken for it: it varies, and it ends.

TARIFF_TAIL_HOURS = 12
TARIFF_TAIL_LEVELS = 4


def tariff_tail(prices: Sequence[float], published: float | None = None) -> int:
    """Where a forecast's tail of the tariffs alone begins: its length when there is none.

    The tail is the longest run to the forecast's end with no more than the tariffs' few steps in it (4 prices), when it
    is 12 hours or longer and all of it under ``published``, the mean of the prices known (a spot price of nothing is
    under every day's mean).
    """
    levels: set[float] = set()
    start = len(prices)
    for index in range(len(prices) - 1, -1, -1):
        level = round(float(prices[index]), 3)
        if level not in levels and len(levels) >= TARIFF_TAIL_LEVELS:
            break
        levels.add(level)
        start = index
    # A price at its front seen only once is the market's last hour, not a tariff step: it is not the tail.
    run = [round(float(price), 3) for price in prices[start:]]
    while start < len(prices) and run.count(run[0]) == 1:
        start += 1
        run.pop(0)
    if len(prices) - start < TARIFF_TAIL_HOURS or published is None or max(run) >= published:
        return len(prices)
    return start


def forecast_quality(
    forecasts: Mapping[str, Mapping[str, Any]],
    prices: Mapping[str, Sequence[float | None]],
    today: date | None = None,
) -> dict[str, Any]:
    """How far the forecast has been off, before and after the correction, and the correction now.

    Each forecast is corrected only by what was known the day it was made (walk-forward), so "after" is what the
    correction would really have done. ``errors`` is the corrected forecast's relative error (root mean square, its
    bias included) for each day ahead, where 48 hours can be compared; the default until then.
    """
    pairs = forecast_pairs(forecasts, prices)
    today = today or (max((pair.day for pair in pairs), default=date.today()) + timedelta(days=1))
    made_days = sorted({pair.made for pair in pairs})[-QUALITY_SNAPSHOTS:]
    tables = {made: forecast_correction(pairs, made) for made in made_days}
    by_lead: dict[int, list[tuple[float, float, float]]] = {}
    days: dict[date, list[tuple[float, float, float]]] = {}
    for pair in pairs:
        table = tables.get(pair.made)
        if table is None:
            continue
        fixed = corrected_price(pair.expected, pair.lead, pair.hour, table)
        by_lead.setdefault(pair.lead, []).append((pair.expected, fixed, pair.actual))
        days.setdefault(pair.day, []).append((pair.expected, fixed, pair.actual))

    def mae(rows: Sequence[tuple[float, float, float]], index: int) -> float | None:
        return round(sum(abs(row[2] - row[index]) for row in rows) / len(rows), 3) if rows else None

    leads = []
    errors = []
    for lead in range(1, FORECAST_LEADS + 1):
        rows = by_lead.get(lead) or []
        leads.append({"lead": lead, "hours": len(rows), "raw": mae(rows, 0), "fixed": mae(rows, 1)})
        # A price near nothing is left out of the relative error (it would be all error).
        rows = [row for row in rows if abs(row[2]) > 0.05]
        level = sum(abs(row[2]) for row in rows) / len(rows) if rows else 0.0
        if len(rows) >= 48 and level > 0.05:
            rmse = sqrt(sum((row[2] - row[1]) ** 2 for row in rows) / len(rows))
            errors.append(round(max(0.03, rmse / level), 3))
        else:
            errors.append(DEFAULT_ERROR[lead - 1])
    every = [row for rows in by_lead.values() for row in rows]
    history = [
        {
            "day": day.isoformat(),
            "actual": round(sum(row[2] for row in rows) / len(rows), 3),
            "raw": round(sum(row[0] for row in rows) / len(rows), 3),
            "fixed": round(sum(row[1] for row in rows) / len(rows), 3),
            "raw_err": mae(rows, 0),
            "fixed_err": mae(rows, 1),
            "hours": len(rows),
        }
        for day, rows in sorted(days.items())[-30:]
    ]
    return {
        "days": len({pair.day for pair in pairs}),
        "hours": len(pairs),
        "raw": mae(every, 0),
        "fixed": mae(every, 1),
        "leads": leads,
        "errors": errors,
        "history": history,
        "correction": [list(row) for row in forecast_correction(pairs, today)],
    }


def score(
    ledger: Mapping[str, Mapping[str, Any]],
    days: Mapping[str, Mapping[str, Mapping[str, Any]]],
    prices: Mapping[str, Sequence[float | None]],
    needs_by_car: Mapping[str, Mapping[date, float]],
    window: tuple[int, int],
) -> dict[str, Any]:
    """How the expectations held: days under the hard-day figure, and what waiting would have saved."""
    hits = total = waits = 0
    saved = 0.0
    for key, entry in ledger.items():
        try:
            evening = date.fromisoformat(key)
        except ValueError:
            continue
        after = evening + timedelta(days=1)
        for vehicle_id, car in (entry.get("cars") or {}).items():
            actual = (needs_by_car.get(vehicle_id) or {}).get(after)
            if actual is None or car.get("p90") is None or not car.get("ripe"):
                continue
            total += 1
            hits += actual <= car["p90"] + 0.05
        if not entry.get("wait"):
            continue
        tonight = night_price(prices, evening, *window)
        nights = [night_price(prices, evening + timedelta(days=ahead), *window) for ahead in range(1, 4)]
        best = min((price for price in nights if price is not None), default=None)
        charged = sum(
            float((days.get(vehicle_id) or {}).get(after.isoformat(), {}).get("charged") or 0.0)
            for vehicle_id in entry.get("cars") or {}
        )
        if tonight is not None and best is not None:
            waits += 1
            saved += charged * (tonight - best)
    return {
        "scored": total,
        "hits": hits,
        "rate": round(hits / total, 3) if total else None,
        "waits": waits,
        "saved": round(saved, 2),
        "ripe": total >= 21 and hits / total >= 0.8,
    }


def backtest(
    history: Sequence[tuple[date, float]],
    today: date,
    days: int = 30,
    levels: Sequence[float] = (0.5, 0.6, 0.7, 0.8, 0.9),
) -> tuple[list[dict[str, Any]], list[dict[str, float]]]:
    """Each of the last days as it was expected the day before against what it took, and how often each level held."""
    rows: list[dict[str, Any]] = []
    hits = dict.fromkeys(levels, 0)
    for index, (day, actual) in enumerate(history):
        if (today - day).days > days or index < RIPE_DAYS:
            continue
        before = history[:index]
        low, high = quantile(before, day.weekday(), 0.1, day) or 0.0, quantile(before, day.weekday(), 0.9, day) or 0.0
        rows.append({"day": day.isoformat(), "p10": round(low, 1), "p90": round(high, 1), "actual": round(actual, 1)})
        for level in levels:
            hits[level] += actual <= (quantile(before, day.weekday(), level, day) or 0.0) + 0.05
    return rows, [{"said": level, "hit": round(hits[level] / len(rows), 3)} for level in levels] if rows else []


# A correction counts from this many days tested.
CALIBRATE_DAYS = 20
CALIBRATE_TOP = 0.99


def calibrated(level: float, held: Sequence[Mapping[str, float]], tested: int) -> float:
    """The level to ask the car's days for, so a hard day holds as often as ``level`` promises (2.5.0b93).

    ``held``: how often each level held over the last days, played as the day before had it (``backtest``). When a
    level holds less often than it says (the Tesla: 80 % held on 63 % of the days), the days are asked a higher one,
    found between the levels tested. Never a lower one: a level that holds more often than it says is kept.
    """
    if tested < CALIBRATE_DAYS or len(held) < 2:
        return level
    points = sorted((float(row["said"]), float(row["hit"])) for row in held)
    for (s0, h0), (s1, h1) in pairwise(points):
        if h0 <= level <= h1 and h1 > h0:
            return max(level, min(CALIBRATE_TOP, s0 + (level - h0) * (s1 - s0) / (h1 - h0)))
    (s0, h0), (s1, h1) = points[-2], points[-1]
    if level > h1:
        if h1 <= h0:
            return max(level, CALIBRATE_TOP)
        return max(level, min(CALIBRATE_TOP, s1 + (level - h1) * (s1 - s0) / (h1 - h0)))
    return level


# ----------------------------------------------------------------------
# How careful: the steps fitted to the household's own driving.

STEP_DAYS = 90


def _pick(values: Sequence[float], p: float) -> float:
    """The value ``p`` of the way up the sorted values (as the panel picks it)."""
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = int(p * (len(ordered) - 1) + 0.5)
    return ordered[min(max(index, 0), len(ordered) - 1)]


def nights_a_week(style: Mapping[str, Any], cars: Sequence[Mapping[str, Any]]) -> float | None:
    """How many nights a week the cars would have charged with ``style``, played over their own days.

    ``cars``: each ``{"used": [kWh of each day, oldest first], "cap": kWh, "full": kWh, "weekday": the first
    day's weekday}``. The same rule as the evening's choice, and as the panel plays it.
    """
    if not cars:
        return None
    count = min(len(car["used"]) for car in cars)
    if count < 15:
        return None
    by_weekday = []
    for car in cars:
        lists: list[list[float]] = [[] for _ in range(7)]
        for day, used in enumerate(car["used"][:count]):
            lists[(car["weekday"] + day) % 7].append(used)
        by_weekday.append(lists)

    def need(i: int, day: int, p: float) -> float:
        return _pick(by_weekday[i][(cars[i]["weekday"] + day) % 7], p)

    soc = [float(car["full"]) for car in cars]
    charged = 0
    for day in range(count - 1):

        def floor(i: int, ahead: int, day: int = day) -> float:
            return float(min(cars[i]["full"], need(i, day + ahead, style["level"]) + style["reserve"] * cars[i]["cap"]))

        def reach(i: int, day: int = day) -> int:
            left = soc[i]
            if left < floor(i, 1) - 1e-6:
                return 0
            nights = 1
            for ahead in range(1, 4):
                left -= need(i, day + ahead, style["rest"])
                if left < floor(i, ahead + 1):
                    break
                nights = ahead + 1
            return nights

        nights = [reach(i) for i in range(len(cars))]
        must = [i for i, value in enumerate(nights) if value == 0]
        below = [i for i in range(len(cars)) if soc[i] < cars[i]["full"] - 0.5]

        def share(i: int) -> float:
            return float(soc[i] / cars[i]["cap"])

        pick = None
        if must:
            pick = max(must, key=lambda i: (floor(i, 1) - soc[i]) / cars[i]["cap"])
        elif len(cars) > 1 and min(nights) <= 1 and min(nights) == max(nights) and below:
            pick = min(below, key=share)
        elif style["every"] and below:
            pick = min(below, key=lambda i: (nights[i], share(i)))
        if pick is not None:
            soc[pick] = max(soc[pick], cars[pick]["full"])
            charged += 1
        for i, car in enumerate(cars):
            soc[i] = max(0.0, soc[i] - car["used"][day + 1])
    return charged / ((count - 1) / 7)


def fitted_styles(cars: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]] | None:
    """Steps 0-9 so that each is about half a night a week more than the one before, on the household's own days.

    "Every night" stays the last step. None without enough driving to play over.
    """
    every = nights_a_week(STYLES[-1], cars)
    if every is None:
        return None
    # What a hard day is, and above all the reserve kept on top of it, decide how often a car charges.
    tried: list[tuple[float, dict[str, Any]]] = []
    for level in (0.6, 0.7, 0.8, 0.9, 0.95):
        for percent in range(5, 61):
            style = {"level": level, "reserve": percent / 100, "rest": 0.5, "every": False}
            nights = nights_a_week(style, cars)
            if nights is not None:
                tried.append((nights, style))
    if not tried:
        return None
    low = min(nights for nights, _ in tried)
    high = min(every - 0.5, max(nights for nights, _ in tried))
    fitted = len(STYLES) - 1
    step = 0.5 if high - low >= 0.5 * (fitted - 1) else max(0.0, high - low) / (fitted - 1)
    chosen: list[dict[str, Any]] = []
    last = low
    for k in range(fitted):
        want = low + k * step
        later = [(nights, style) for nights, style in tried if nights >= last - 1e-9]
        nights, style = min(later, key=lambda item: (abs(item[0] - want), item[1]["reserve"], item[1]["level"]))
        chosen.append(style)
        last = nights
    return [*chosen, dict(STYLES[-1])]
