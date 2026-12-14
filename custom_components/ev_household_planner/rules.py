"""Charging rules for the household's own cars.

Pure Python without Home Assistant imports, like ``planner.py``, so every
rule can be tested and reasoned about on its own.

A car's plan is EV Guest's cheapest plan (``planner.py``) with EV Smart
Charging's rules on top:

* a deadline from a weekday schedule or a calendar event,
* an earliest start,
* a price ceiling, optionally lowered by the price at the end of the known
  prices (opportunistic charging),
* a minimum charge level that is always reached, whatever the price,
* periods taken by another car or a guest on the same charger.

``decide`` then says what the charger should do right now: charge for a low
charge level or a low price, follow the plan, keep the charger on after the
plan, or pause.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from math import ceil
from typing import Any

from .planner import (
    EPSILON,
    FULL_WITHIN,
    MODE_CONTINUOUS,
    MODE_SPLIT,
    ChargeNeed,
    Curve,
    PlanError,
    PriceSlot,
    Segment,
    charge_need,
    contiguous_runs,
    continuous_candidates,
    energy_cost,
    fill_earliest,
    floor_minute,
    limit_slots,
    merge_segments,
    price_at,
    select_continuous,
    select_split,
)

OPPORTUNISTIC_OFF = "off"
OPPORTUNISTIC_LOWER = "lower_ceiling"
OPPORTUNISTIC_FOLLOW = "follow_end_price"

MODE_SMART = "smart"
MODE_CHARGE_NOW = "charge_now"
MODE_PAUSE = "pause"
MODE_OFF = "off"

CONTROL_RELEASED = "released"
CONTROL_CHARGE = "charge"
CONTROL_PAUSE = "pause"

# How far ahead a car without a ready-by time looks for cheap hours.
NO_DEADLINE_HORIZON = timedelta(hours=24)
# A new plan replaces the one from before only when it saves more than this (or this share of it).
STABLE_KR = 0.5
STABLE_SHARE = 0.02
# Topping up before departure looks this much further back than the top-up takes, for cheaper hours.
TOPUP_SLACK = timedelta(hours=2)
# Without prices, the charge is planned to end this long before the deadline.
FALLBACK_MARGIN = timedelta(minutes=30)
# A running plan without prices is kept while its end moves less than this.
FALLBACK_KEEP = timedelta(minutes=15)

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
# "Lad ved lav pris" in steps (2.5.0b110; PLANREGLER.md, rule 18): the first step and at most this many more.
LOW_PRICE_STEPS_MAX = 4
SCHEDULE_DEFAULT = "default"
SCHEDULE_NONE = "none"


@dataclass(frozen=True, slots=True)
class Rules:
    """EV Smart Charging's rules, all optional."""

    min_soc: float = 0.0
    """Always reach this charge level, whatever the price."""
    ceiling: float | None = None
    """Never plan charging at a higher price (None: no ceiling)."""
    ceiling_above: float | None = None
    """The ceiling is the average price up to the ready-by time plus this many percent (replaces ``ceiling``)."""
    opportunistic: str = OPPORTUNISTIC_OFF
    opportunistic_level: float = 50.0
    """``lower_ceiling``: use this share (%) of the ceiling when the last known price is below it."""
    follow_level: float = 90.0
    """``follow_end_price``: the ceiling is this share (%) of the last known price."""
    low_price_level: float | None = None
    """Charge right away whenever the price is at or below this."""
    low_price_soc: float = 0.0
    """The level the first low-price step charges to (0: the target)."""
    low_price_steps: tuple[tuple[float, float], ...] = ()
    """More low-price steps: (price, level), each like the first (rule 18; 2.5.0b110)."""
    low_price_top: float | None = None
    """No low-price step charges over this: a Fast target, the car's own limit (rule 11)."""
    low_soc_level: float | None = None
    """Charge right away while the charge level is below this."""
    keep_on: bool = False
    """Keep the charger on after the plan, so the car can precondition from the grid."""
    join_within: float | None = None
    """Finish in one go (from now, or in one period) when that costs at most this much more per kWh than the cheapest plan (None: off)."""
    early_within: float | None = None
    """Charge as early as possible when that costs at most this much more per kWh than the cheapest plan (None: off)."""
    topup_level: float | None = None
    """Charge to this level at the cheapest prices and the rest just before the deadline (None: off)."""


@dataclass(frozen=True, slots=True)
class Car:
    """What the planner needs to know about a car."""

    soc: float
    target: float
    capacity: float
    """Usable battery capacity (kWh)."""
    power: float
    """Charging power drawn from the grid (kW)."""
    speed: float | None = None
    """Charge level gained per hour (%), as the car has shown it; None estimates it from the power."""
    curve: Curve = ()
    """The speed the car has shown in bands of the charge level (slower near the top)."""


@dataclass(slots=True)
class VehiclePlan:
    """A car's charging plan and what it costs."""

    segments: list[Segment]
    cost: float
    energy: float
    """Energy planned from the grid (kWh)."""
    battery_energy: float
    """Energy planned into the battery (kWh)."""
    minutes: int
    mode: str
    speed: float
    """Charge level gained per hour (%)."""
    end_soc: float
    """The charge level the plan reaches (%)."""
    charge_now_cost: float | None = None
    ceiling: float | None = None
    """The ceiling the plan used, after opportunistic lowering."""
    opportunistic: bool = False
    """True when opportunistic charging changed the ceiling."""
    limited: bool = False
    """True when the ceiling keeps the car from reaching its target."""
    min_only: bool = False
    """True when only the minimum charge level is planned (the ceiling allows too little)."""
    short: bool = False
    """True when there is not enough time before the deadline to reach the target."""
    joined: bool = False
    """True when ``join_within`` chose one period over the cheapest plan."""
    joined_extra: float = 0.0
    """What that one period costs more than the cheapest plan."""
    early: bool = False
    """True when the plan charges earlier than the cheapest plan would (``early_within``)."""
    topup: bool = False
    """True when the last part (above ``topup_level``) is planned just before the deadline."""
    fallback: bool = False
    """True for a plan without prices: charging that ends at the deadline, in case no prices come."""
    kept: bool = False
    """True when the plan from before was kept, because a new one would hardly be cheaper."""

    @property
    def savings(self) -> float | None:
        """Saved compared with charging the same energy right away."""
        if self.charge_now_cost is None:
            return None
        return max(0.0, self.charge_now_cost - self.cost)

    @property
    def average_price(self) -> float | None:
        return self.cost / self.energy if self.energy > EPSILON else None

    @property
    def start(self) -> datetime | None:
        return self.segments[0]["start"] if self.segments else None

    @property
    def end(self) -> datetime | None:
        return self.segments[-1]["end"] if self.segments else None

    def to_dict(self) -> dict[str, Any]:
        """The plan for storage, so a plan that is charging survives a restart."""
        return {
            "segments": [{"start": seg["start"].isoformat(), "end": seg["end"].isoformat()} for seg in self.segments],
            "cost": self.cost,
            "energy": self.energy,
            "battery_energy": self.battery_energy,
            "minutes": self.minutes,
            "mode": self.mode,
            "speed": self.speed,
            "end_soc": self.end_soc,
            "charge_now_cost": self.charge_now_cost,
            "ceiling": self.ceiling,
            "opportunistic": self.opportunistic,
            "limited": self.limited,
            "min_only": self.min_only,
            "short": self.short,
            "joined": self.joined,
            "joined_extra": self.joined_extra,
            "early": self.early,
            "topup": self.topup,
            "fallback": self.fallback,
        }

    @classmethod
    def from_dict(cls, data: Any) -> VehiclePlan | None:
        """A stored plan; None when it is missing or unreadable."""
        if not isinstance(data, Mapping):
            return None
        try:
            segments: list[Segment] = []
            for item in data["segments"]:
                start, end = datetime.fromisoformat(item["start"]), datetime.fromisoformat(item["end"])
                if start.tzinfo is None or end <= start:
                    return None
                segments.append({"start": start, "end": end})
            optional = {key: data.get(key) for key in ("charge_now_cost", "ceiling")}
            return cls(
                segments=segments,
                cost=float(data["cost"]),
                energy=float(data["energy"]),
                battery_energy=float(data["battery_energy"]),
                minutes=int(data["minutes"]),
                mode=str(data["mode"]),
                speed=float(data["speed"]),
                end_soc=float(data["end_soc"]),
                charge_now_cost=None if optional["charge_now_cost"] is None else float(optional["charge_now_cost"]),
                ceiling=None if optional["ceiling"] is None else float(optional["ceiling"]),
                opportunistic=bool(data.get("opportunistic")),
                limited=bool(data.get("limited")),
                min_only=bool(data.get("min_only")),
                short=bool(data.get("short")),
                joined=bool(data.get("joined")),
                joined_extra=float(data.get("joined_extra") or 0.0),
                early=bool(data.get("early")),
                topup=bool(data.get("topup")),
                fallback=bool(data.get("fallback")),
            )
        except (KeyError, TypeError, ValueError):
            return None


@dataclass(frozen=True, slots=True)
class Decision:
    """What the charger should do now, and why."""

    control: str
    reason: str


# ----------------------------------------------------------------------
# Time


def parse_hhmm(value: object) -> time | None:
    """``HH:MM`` (or ``HH:MM:SS``) to a time; None for anything else."""
    if isinstance(value, time):
        return value
    if not isinstance(value, str):
        return None
    parts = value.strip().split(":")
    if len(parts) not in (2, 3):
        return None
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if not (0 <= hour < 24 and 0 <= minute < 60):
        return None
    return time(hour, minute)


def at_time(day: date, moment: time, like: datetime) -> datetime:
    """``day`` at ``moment`` in the time zone of ``like``."""
    return datetime.combine(day, moment, like.tzinfo)


def next_deadline(
    now: datetime,
    *,
    default: time | None,
    use_default: bool,
    schedule: Mapping[str, str] | None = None,
    event: datetime | None = None,
) -> datetime | None:
    """The next moment the car must be ready.

    ``schedule`` maps weekdays (``mon`` ... ``sun``) to ``default`` (use the
    default time), ``none`` (no deadline that day) or ``HH:MM``. Without
    ``use_default`` the schedule is not used at all. A calendar ``event``
    earlier than the scheduled deadline wins.
    """
    found: datetime | None = None
    if use_default:
        schedule = schedule or {}
        for offset in range(8):
            day = (now + timedelta(days=offset)).date()
            entry = schedule.get(WEEKDAYS[day.weekday()], SCHEDULE_DEFAULT)
            if entry == SCHEDULE_NONE:
                continue
            moment = default if entry == SCHEDULE_DEFAULT else parse_hhmm(entry)
            if moment is None:
                continue
            candidate = at_time(day, moment, now)
            if candidate > now:
                found = candidate
                break
    if event is not None and event > now and (found is None or event < found):
        return event
    return found


def trip_deadline(
    kind: str,
    now: datetime,
    *,
    morning: time,
    afternoon: time,
    midday: time = time(12),
    evening: time = time(17),
    day: date | None = None,
) -> datetime | None:
    """When a preset trip must be ready.

    ``morning``, ``midday``, ``evening``: the next time of that (today's, before it has come); ``afternoon``: this
    afternoon, or tomorrow's once it has passed; ``tomorrow_afternoon``: tomorrow afternoon;
    ``weekend``: Monday morning; ``holiday``: the morning of ``day``, the day home again.
    """
    today = now.date()

    def first(moment: time, *days: date) -> datetime | None:
        return next((at for day in days if (at := at_time(day, moment, now)) > now), None)

    if kind == "morning":
        return first(morning, today, today + timedelta(days=1))
    if kind == "afternoon":
        return first(afternoon, today, today + timedelta(days=1))
    if kind == "midday":
        return first(midday, today, today + timedelta(days=1))
    if kind == "evening":
        return first(evening, today, today + timedelta(days=1))
    if kind == "tomorrow_afternoon":
        return at_time(today + timedelta(days=1), afternoon, now)
    if kind == "weekend":
        monday = today + timedelta(days=(7 - today.weekday()) % 7)
        return first(morning, monday, monday + timedelta(days=7))
    if kind == "holiday" and day is not None:
        return first(morning, day)
    return None


def cheap_ceiling(kind: str, prices: Sequence[PriceSlot], until: datetime | None) -> float | None:
    """The highest price a weekend or holiday charges at (None for other trips).

    The weekend: at most 10 % above the lowest published price. A holiday: the cheapest
    tenth of the hours up to the day home again.
    """
    window = [slot for slot in prices if until is None or slot.start < until]
    if kind == "weekend":
        known = [slot.price for slot in window if not slot.forecast]
        if not known:
            return None
        low = min(known)
        return low + abs(low) * 0.10
    if kind == "holiday":
        if not window:
            return None
        ranked = sorted(slot.price for slot in window)
        return ranked[max(0, ceil(len(ranked) * 0.10) - 1)]
    return None


def window_start(now: datetime, earliest: time | None, deadline: datetime | None) -> datetime:
    """When charging may start: now, or the next earliest start.

    The earliest start only applies with a deadline. Inside the window that
    opened at the last earliest start (less than a day before the deadline)
    charging may start right away.
    """
    if earliest is None or deadline is None:
        return now
    last = at_time(now.date(), earliest, now)
    if last > now:
        last -= timedelta(days=1)
    if deadline - last < timedelta(days=1):
        return now
    following = last + timedelta(days=1)
    return following if following < deadline else now


# ----------------------------------------------------------------------
# Prices


def average_ceiling(window: Sequence[PriceSlot], above: float) -> float | None:
    """The average price of ``window`` (by time) plus ``above`` percent of it.

    A ceiling that follows the prices: on a dear day it rises with them, so
    the car still charges; on a cheap day it falls. For a negative average,
    the ceiling is above it by the same share.
    """
    hours = sum(slot.hours for slot in window)
    if hours <= 0:
        return None
    average = sum(slot.price * slot.hours for slot in window) / hours
    return average + abs(average) * above / 100


def effective_ceiling(rules: Rules, prices: Sequence[PriceSlot]) -> tuple[float | None, bool]:
    """The ceiling to plan with, and whether opportunistic charging changed it.

    Like EV Smart Charging, opportunistic charging looks at the last
    published price (late tomorrow evening once tomorrow's prices are out),
    never at a forecast:

    * ``lower_ceiling``: when that price is below ``opportunistic_level`` %
      of the ceiling, the ceiling drops to that level, since cheap prices are
      coming.
    * ``follow_end_price``: the ceiling is ``follow_level`` % of that price
      (for a negative price: ``200 - follow_level`` %), but never above the
      price ceiling itself.
    """
    ceiling = rules.ceiling
    published = [slot for slot in prices if not slot.forecast]
    if not published:
        return ceiling, False
    last = published[-1].price
    if rules.opportunistic == OPPORTUNISTIC_LOWER and ceiling is not None:
        lowered = ceiling * rules.opportunistic_level / 100
        if last < lowered:
            return lowered, True
        return ceiling, False
    if rules.opportunistic == OPPORTUNISTIC_FOLLOW:
        level = rules.follow_level if last >= 0 else 200 - rules.follow_level
        follow = last * level / 100
        if ceiling is not None and ceiling < follow:
            return ceiling, False
        return follow, True
    return ceiling, False


def cut_slots(slots: Sequence[PriceSlot], blocked: Iterable[Segment]) -> list[PriceSlot]:
    """Remove the ``blocked`` periods (taken by others) from the slots."""
    blocks = sorted(((seg["start"], seg["end"]) for seg in blocked), key=lambda block: block[0])
    if not blocks:
        return list(slots)
    result: list[PriceSlot] = []
    for slot in slots:
        pieces = [(slot.start, slot.end)]
        for b_start, b_end in blocks:
            next_pieces: list[tuple[datetime, datetime]] = []
            for p_start, p_end in pieces:
                if b_end <= p_start or b_start >= p_end:
                    next_pieces.append((p_start, p_end))
                    continue
                if b_start > p_start:
                    next_pieces.append((p_start, b_start))
                if b_end < p_end:
                    next_pieces.append((b_end, p_end))
            pieces = next_pieces
        result.extend(PriceSlot(start, end, slot.price, slot.forecast) for start, end in pieces if end > start)
    return result


def slot_hours(slots: Iterable[PriceSlot]) -> float:
    return sum(slot.hours for slot in slots)


def segments_cost(slots: Sequence[PriceSlot], segments: Iterable[Segment], power_kw: float) -> float:
    """What drawing ``power_kw`` during ``segments`` costs at the slots' prices."""
    total = 0.0
    for segment in segments:
        for slot in slots:
            begin = max(slot.start, segment["start"])
            stop = min(slot.end, segment["end"])
            if stop > begin:
                total += slot.price * (stop - begin).total_seconds() / 3600 * power_kw
    return total


def segments_hours(segments: Iterable[Segment]) -> float:
    return sum((seg["end"] - seg["start"]).total_seconds() / 3600 for seg in segments)


def _all_of(slots: Sequence[PriceSlot]) -> list[Segment]:
    return merge_segments([{"start": slot.start, "end": slot.end} for slot in slots])


def _select(slots: list[PriceSlot], need: ChargeNeed, power: float, continuous: bool) -> tuple[list[Segment], str]:
    if continuous:
        segments, _cost = select_continuous(slots, need, power)
        if segments:
            return segments, MODE_CONTINUOUS
    segments, _cost = select_split(slots, need, power)
    return segments, MODE_SPLIT


def _overlaps(segments: Iterable[Segment], others: Iterable[Segment]) -> bool:
    return any(a["start"] < b["end"] and b["start"] < a["end"] for a in segments for b in others)


def _select_joined(
    slots: list[PriceSlot],
    need: ChargeNeed,
    power: float,
    within: float,
    now: datetime,
    reserved: Sequence[Segment] = (),
) -> tuple[list[Segment], str, float]:
    """The cheapest plan, or one that finishes sooner when it costs at most ``within`` more per kWh.

    A split plan may stop at dawn and finish the next night for a few øre less.
    With ``within`` the car instead charges in one go: from now when that is
    within ``within`` per kWh of the cheapest plan (it goes on charging), else
    in the cheapest single period when that is. Returns the segments, the plan
    mode and what it costs more than the cheapest plan (0 for the cheapest).

    ``reserved`` are the periods other cars plugged in on the same charger
    have planned: finishing in one go never takes them.
    """
    cheapest, cheapest_cost = select_split(slots, need, power)
    if need.grid_kwh <= EPSILON or not cheapest:
        return cheapest, MODE_SPLIT, 0.0
    free = cut_slots(slots, reserved)
    candidates: list[tuple[list[Segment], float]] = []
    run = contiguous_runs(free)[0] if free else []
    if run and run[0].start <= now + timedelta(minutes=1):
        end = run[0].start + timedelta(hours=need.hours)
        if end <= run[-1].end + timedelta(seconds=1):
            from_now: list[Segment] = [{"start": run[0].start, "end": end}]
            candidates.append((from_now, segments_cost(run, from_now, power)))
    if len(merge_segments(cheapest)) > 1:
        joined, joined_cost = select_continuous(free, need, power)
        if joined:
            candidates.append((joined, joined_cost))
    for segments, cost in candidates:
        if _overlaps(segments, reserved):
            continue
        extra = cost - cheapest_cost
        if extra / need.grid_kwh <= within + EPSILON:
            if merge_segments(segments) == merge_segments(cheapest):
                break  # the cheapest plan is this already
            return segments, MODE_CONTINUOUS, max(0.0, extra)
    return cheapest, MODE_SPLIT, 0.0


def select_early(
    slots: list[PriceSlot], need: ChargeNeed, power: float, continuous: bool, within: float
) -> tuple[list[Segment], str, bool]:
    """The plan that is done soonest while it costs at most ``within`` more per kWh than the cheapest.

    Prices that are almost the same (a tenth of an øre cheaper at four in the
    morning) then do not push the charge late into the night. Returns the
    segments, the mode and whether that is earlier than the cheapest plan.
    """
    cheapest, mode = _select(slots, need, power, continuous)
    if not cheapest:
        return cheapest, mode, False
    allowance = within * need.grid_kwh + EPSILON
    best, best_end = cheapest, cheapest[-1]["end"]
    if mode == MODE_CONTINUOUS:
        candidates = continuous_candidates(slots, need, power)
        budget = min(cost for _begin, _finish, cost in candidates) + allowance
        for begin, finish, cost in candidates:
            if cost <= budget and finish < best_end:
                best, best_end = [{"start": begin, "end": finish}], finish
        return best, mode, best is not cheapest
    budget = segments_cost(slots, cheapest, power) + allowance
    ordered = sorted(slots, key=lambda slot: slot.start)
    for cutoff in sorted({slot.price for slot in slots}):
        segments = fill_earliest([slot for slot in ordered if slot.price <= cutoff + EPSILON], need)
        if segments and segments[-1]["end"] < best_end and segments_cost(slots, segments, power) <= budget:
            best, best_end = segments, segments[-1]["end"]
    return best, mode, best is not cheapest


def keep_previous(
    old: VehiclePlan | None,
    new: VehiclePlan,
    prices: Sequence[PriceSlot],
    now: datetime,
    *,
    power: float,
    deadline: datetime | None,
    blocked: Sequence[Segment] = (),
) -> VehiclePlan:
    """The plan from before, when the new one is hardly cheaper.

    A plan that moves for a few øre every time a price or a reading changes is
    hard to trust and wakes the car for nothing. The old plan stays while what
    is left of it still charges as long as the new one, fits before the
    deadline, is free on the charger and under the ceiling, and costs at most
    ``STABLE_KR`` (or ``STABLE_SHARE`` of the plan) more at today's prices.
    """
    if old is None or old.fallback or not old.segments or not new.segments:
        return new
    if (old.mode, old.topup) != (new.mode, new.topup):
        return new
    if new.mode == MODE_CONTINUOUS and not new.topup and len(merge_segments(old.segments)) > 1:
        # One period is never kept in two (GitHub #33; 2.5.1b2): a plan the joint supply plan had cut in two.
        return new
    start = floor_minute(now)
    left: list[Segment] = [
        {"start": max(seg["start"], start), "end": seg["end"]} for seg in old.segments if seg["end"] > start
    ]
    hours, needed = segments_hours(left), segments_hours(new.segments)
    if not left or hours + EPSILON < needed or hours > needed + 0.25 + EPSILON:
        return new
    if (deadline is not None and left[-1]["end"] > deadline) or _overlaps(left, blocked):
        return new
    cost = 0.0
    for segment in left:
        part = energy_cost(list(prices), segment["start"], segment["end"], power)
        if part is None:
            return new
        cost += part
    if new.ceiling is not None and any(
        slot.price > new.ceiling + EPSILON
        for slot in prices
        for seg in left
        if slot.start < seg["end"] and seg["start"] < slot.end
    ):
        return new
    if cost > new.cost + max(STABLE_KR, STABLE_SHARE * new.cost):
        return new
    return replace(new, segments=merge_segments(left), cost=cost, kept=True)


def _need_for_hours(need: ChargeNeed, hours: float) -> ChargeNeed:
    """The same need, but charging only ``hours``."""
    share = hours / need.hours if need.hours > EPSILON else 0.0
    return ChargeNeed(
        battery_kwh=need.battery_kwh * share,
        grid_kwh=need.grid_kwh * share,
        hours=hours,
        minutes=ceil(hours * 60 - EPSILON),
        speed_pct_per_hour=need.speed_pct_per_hour,
    )


# ----------------------------------------------------------------------
# Planning


def no_deadline_end(prices: Sequence[PriceSlot], now: datetime) -> datetime:
    """How far a plan without a deadline looks ahead.

    Only as far as the published prices: waiting for a forecast price is a
    bet that may not come true, and a forecast reaching a little further
    every minute pushed a started charge on to the next night. At most one
    day ahead, and always to the end of a price slot, so the end does not
    creep forward minute by minute and drag the plan along with it.
    """
    published = [slot for slot in prices if not slot.forecast] or list(prices)
    end = min(published[-1].end, now + NO_DEADLINE_HORIZON)
    for slot in prices:
        if slot.start < end < slot.end:
            return max(slot.start, now)
    return end


def plan_vehicle(
    prices: Sequence[PriceSlot],
    car: Car,
    rules: Rules,
    now: datetime,
    *,
    deadline: datetime | None,
    earliest: time | None = None,
    continuous: bool = False,
    blocked: Iterable[Segment] = (),
    reserved: Iterable[Segment] = (),
) -> VehiclePlan:
    """The cheapest plan for one car under its rules.

    Raises ``PlanError`` with a status key when no plan can be made:
    ``no_price_data``, ``limit_not_above_soc`` (already at the target),
    ``invalid_input``, or ``not_enough_prices`` when the prices do not reach
    the deadline yet (tomorrow's prices usually arrive in the early
    afternoon).
    """
    if not prices:
        raise PlanError("no_price_data")
    need = charge_need(car.soc, car.target, car.capacity, car.power, speed=car.speed, curve=car.curve)
    last_price_end = prices[-1].end
    if deadline is not None and last_price_end < deadline:
        raise PlanError("not_enough_prices")
    end = deadline if deadline is not None else no_deadline_end(prices, now)
    start = window_start(now, earliest, deadline)
    window = cut_slots(limit_slots(list(prices), start, end), blocked)
    if not window:
        raise PlanError("no_window")

    if rules.ceiling_above is not None:
        rules = replace(rules, ceiling=average_ceiling(window, rules.ceiling_above))
    ceiling, opportunistic = effective_ceiling(rules, prices)
    allowed = window if ceiling is None else [slot for slot in window if slot.price <= ceiling + EPSILON]
    short = slot_hours(window) + EPSILON < need.hours
    limited = False
    min_only = False

    joined = False
    joined_extra = 0.0
    early = False
    topup = False
    if slot_hours(allowed) + EPSILON >= need.hours:
        top = _plan_topup(list(allowed), car, rules, now, deadline, continuous)
        if top is not None:
            segments, mode, hours, early = top
            topup = True
        else:
            if not continuous and rules.join_within is not None:
                segments, mode, joined_extra = _select_joined(
                    list(allowed), need, car.power, rules.join_within, now, list(reserved)
                )
                joined = mode == MODE_CONTINUOUS
            else:
                segments, mode = _select(list(allowed), need, car.power, continuous)
            if rules.early_within is not None and not joined:
                segments, mode, early = select_early(list(allowed), need, car.power, continuous, rules.early_within)
            hours = need.hours
    else:
        # The ceiling (or the time left) does not allow the whole charge.
        min_need = None
        if rules.min_soc > car.soc + EPSILON:
            min_need = charge_need(
                car.soc, min(rules.min_soc, car.target), car.capacity, car.power, speed=car.speed, curve=car.curve
            )
        if min_need is not None and slot_hours(allowed) + EPSILON < min_need.hours:
            min_only = True
            if slot_hours(window) + EPSILON >= min_need.hours:
                segments, mode = _select(list(window), min_need, car.power, continuous)
                hours = min_need.hours
            else:
                segments, mode = _all_of(window), MODE_SPLIT
                hours = segments_hours(segments)
        else:
            segments, mode = _all_of(allowed), MODE_SPLIT
            hours = segments_hours(segments)
        limited = ceiling is not None and not short
        if not segments:
            # There is time, but every price is over the ceiling (and no minimum level asks for more).
            raise PlanError("ceiling_too_low" if ceiling is not None and window else "no_window")

    planned = _need_for_hours(need, hours) if abs(hours - need.hours) > EPSILON else need
    cost = segments_cost(window, segments, car.power)

    charge_now_cost = None
    upcoming = limit_slots(list(prices), now, None)
    if upcoming and upcoming[0].start == floor_minute(now):
        begin = upcoming[0].start
        charge_now_cost = energy_cost(upcoming, begin, begin + timedelta(hours=planned.hours), car.power)

    return VehiclePlan(
        segments=merge_segments(segments),
        cost=cost,
        energy=planned.grid_kwh,
        battery_energy=planned.battery_kwh,
        minutes=planned.minutes,
        mode=mode,
        speed=need.speed_pct_per_hour,
        end_soc=min(car.target, 100.0, car.soc + planned.hours * need.speed_pct_per_hour),
        charge_now_cost=charge_now_cost,
        ceiling=ceiling,
        opportunistic=opportunistic,
        limited=limited,
        min_only=min_only,
        short=short,
        joined=joined,
        joined_extra=joined_extra,
        early=early,
        topup=topup,
    )


def keep_fallback(old: VehiclePlan | None, new: VehiclePlan | None, now: datetime) -> VehiclePlan | None:
    """The running plan without prices, unless the new one ends more than a quarter of an hour apart.

    Without it the end would move a few minutes every time the charge level
    rises (the time left is counted in whole quarters).
    """
    if old is None or new is None or not (old.fallback and new.fallback) or not old.segments:
        return new
    start, end = old.segments[0]["start"], old.segments[-1]["end"]
    if not start <= now < end or abs(end - new.segments[-1]["end"]) > FALLBACK_KEEP:
        return new
    return old


def fallback_plan(car: Car, now: datetime, deadline: datetime | None) -> VehiclePlan | None:
    """A plan for when the prices do not come: charge just in time for the deadline.

    It ends ``FALLBACK_MARGIN`` before the deadline (or starts now, when
    that is too late), so a price sensor that stops does not leave the car
    empty in the morning. New prices replace it with a real plan, usually
    long before it starts. None without a deadline or when nothing is needed.
    """
    if deadline is None or car.target <= car.soc + EPSILON:
        return None
    try:
        need = charge_need(car.soc, car.target, car.capacity, car.power, speed=car.speed, curve=car.curve)
    except PlanError:
        return None
    start = max(floor_minute(now), deadline - FALLBACK_MARGIN - timedelta(minutes=need.minutes))
    return VehiclePlan(
        segments=[{"start": start, "end": start + timedelta(minutes=need.minutes)}],
        cost=0.0,
        energy=need.grid_kwh,
        battery_energy=need.battery_kwh,
        minutes=need.minutes,
        mode=MODE_CONTINUOUS,
        speed=need.speed_pct_per_hour,
        end_soc=min(car.target, 100.0),
        fallback=True,
    )


def _plan_topup(
    allowed: list[PriceSlot],
    car: Car,
    rules: Rules,
    now: datetime,
    deadline: datetime | None,
    continuous: bool,
) -> tuple[list[Segment], str, float, bool] | None:
    """Up to ``topup_level`` at the cheapest prices, the rest in the last hours before the deadline.

    The car then does not stand at 100 % all night, and the battery is warm
    when it leaves. Returns the segments, the mode, the charging hours and
    whether the first part was moved earlier; None when it does not apply or
    the hours before the deadline are not enough (the plan is then the usual one).
    """
    level = rules.topup_level
    if level is None or deadline is None or car.target <= level + EPSILON:
        return None
    from_level = max(car.soc, level)
    top_need = charge_need(from_level, car.target, car.capacity, car.power, speed=car.speed, curve=car.curve)
    top_start = max(now, deadline - timedelta(hours=top_need.hours) - TOPUP_SLACK)
    top_slots = limit_slots(allowed, top_start, deadline)
    if slot_hours(top_slots) + EPSILON < top_need.hours:
        return None
    top_segments, mode = _select(top_slots, top_need, car.power, continuous)
    if not top_segments:
        return None
    hours = top_need.hours
    base_segments: list[Segment] = []
    early = False
    if from_level > car.soc + EPSILON:
        base_need = charge_need(car.soc, from_level, car.capacity, car.power, speed=car.speed, curve=car.curve)
        base_slots = cut_slots(allowed, top_segments)
        if slot_hours(base_slots) + EPSILON < base_need.hours:
            return None
        if rules.early_within is not None:
            base_segments, _mode, early = select_early(base_slots, base_need, car.power, continuous, rules.early_within)
        else:
            base_segments, _mode = _select(base_slots, base_need, car.power, continuous)
        if not base_segments:
            return None
        hours += base_need.hours
    return merge_segments(base_segments + top_segments), mode, hours, early


# ----------------------------------------------------------------------
# What to do now


def low_price_steps(value: object) -> tuple[tuple[float, float], ...]:
    """The extra low-price steps as stored ([price, level] pairs), the ones that can be read (rule 18; 2.5.0b110)."""
    out: list[tuple[float, float]] = []
    for entry in value if isinstance(value, (list, tuple)) else ():
        try:
            price, level = float(entry[0]), float(entry[1])
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        out.append((price, max(0.0, min(100.0, level))))
    return tuple(out[:LOW_PRICE_STEPS_MAX])


def low_price_step(rules: Rules, price: float | None, target: float) -> tuple[float, float] | None:
    """The low-price step the price is at or under, and the level it charges to: (its price, the level).

    PLANREGLER.md, rule 18 (2.5.0b110; bands in 2.5.2b24): the highest level among the steps whose price is at or
    over ``price`` (0 is the target), in any order; the step's own price is the lowest of those with that level. A
    step never charges over ``low_price_top`` (rule 11). It charges only to its own level, also under the target:
    "2 kr. → 20 %" is "under 20 %, charge at 2 kr. or less"; the plan takes the car on to the target.
    None: no step applies (the rule is off, no price, or the price is over every step).
    """
    if rules.low_price_level is None or price is None:
        return None
    best: tuple[float, float] | None = None
    for step_price, level in ((rules.low_price_level, rules.low_price_soc), *rules.low_price_steps):
        if price > step_price + EPSILON:
            continue
        to = level if level > 0 else target
        if rules.low_price_top is not None:
            to = min(to, rules.low_price_top)
        if best is None or to > best[1] + EPSILON or (to > best[1] - EPSILON and step_price < best[0]):
            best = (step_price, to)
    return best


def in_segments(segments: Iterable[Segment], now: datetime) -> bool:
    return any(seg["start"] <= now < seg["end"] for seg in segments)


# A car warmed on its battery this far under its target is not started for it while the warmth runs (rule 26).
WARM_DROP = 3.0


def decide(
    now: datetime,
    *,
    mode: str,
    connected: bool | None,
    home: bool | None = None,
    soc: float | None,
    target: float,
    segments: Sequence[Segment],
    rules: Rules,
    price_now: float | None,
    plan_done: bool = False,
    charger_free: bool = True,
    late: bool = False,
    preheat: bool = False,
    warming: bool = False,
) -> Decision:
    """What the charger should do for this car right now.

    ``connected`` and ``home`` are None when unknown (no sensor): then the car
    is taken to be plugged in at home. ``plan_done`` is True when the car's
    last plan has ended with the car plugged in (for keeping the charger on).
    ``charger_free`` is False when a guest or another car has the charger
    now. ``late`` is True when the ready-by time came before the target.
    ``preheat`` is True when the car preconditions now and may have warmth from
    the grid (rule 26): the charger is on where it would be paused. ``warming``
    is True when it preconditions on its battery instead: the few percent the
    warmth takes under the target do not start it while it does (rule 26).
    """
    if mode == MODE_OFF:
        return Decision(CONTROL_RELEASED, "off")
    if connected is False:
        return Decision(CONTROL_RELEASED, "unplugged")
    if home is False:
        return Decision(CONTROL_RELEASED, "away")
    if mode == MODE_PAUSE:
        return Decision(CONTROL_PAUSE, "paused")
    # Full within a tenth or so: a car that shows 99.9 of 100 is not started for a few minutes more
    # (many cars never show the last decimal).
    full = soc is not None and soc + FULL_WITHIN >= target
    low = low_price_step(rules, price_now, target)
    if mode == MODE_CHARGE_NOW:
        if full:
            if rules.keep_on:
                return Decision(CONTROL_CHARGE, "keep_on")
            return Decision(CONTROL_CHARGE, "preheat") if preheat else Decision(CONTROL_PAUSE, "full")
        return Decision(CONTROL_CHARGE, "charge_now")
    if not charger_free:
        return Decision(CONTROL_PAUSE, "charger_busy")
    if full:
        if low is not None and soc is not None and soc + FULL_WITHIN < low[1]:
            # At the target, but a low-price step goes higher: on to the step's level (rule 18; 2.5.0b110). Before,
            # the target stopped it, and "Til" over the target only worked in Insight's week plan.
            return Decision(CONTROL_CHARGE, "low_price")
        if rules.keep_on:
            return Decision(CONTROL_CHARGE, "keep_on")
        # Preconditioning at the target: warmth from the grid, not from the battery (rule 26; 2.5.2b29).
        return Decision(CONTROL_CHARGE, "preheat") if preheat else Decision(CONTROL_PAUSE, "full")
    if warming and not preheat and soc is not None and soc + WARM_DROP >= target:
        # Warmed on its battery a little under the target: not started and stopped again every few minutes for the
        # percent the warmth takes; what is left is charged after it (rule 26; 2.5.2b29).
        return Decision(CONTROL_PAUSE, "full")
    if rules.low_soc_level is not None and soc is not None and soc < rules.low_soc_level:
        return Decision(CONTROL_CHARGE, "low_soc")
    if low is not None and (soc is None or soc + FULL_WITHIN < low[1]):
        # Under the step's level: charge at the low price, to that level only (rule 18, in bands; 2.5.2b24). Over it,
        # the car's own plan as without the step.
        return Decision(CONTROL_CHARGE, "low_price")
    if in_segments(segments, now):
        return Decision(CONTROL_CHARGE, "planned")
    if late:
        # The ready-by time came before the target: on to it, while the car is plugged in.
        return Decision(CONTROL_CHARGE, "late")
    if rules.keep_on and plan_done:
        return Decision(CONTROL_CHARGE, "keep_on")
    if preheat:
        # Preconditioning while it waits for its plan: the charger on for the warmth, the car's own limit at its level
        # (or charging allowed) so it does not charge ahead of the plan (rule 26; 2.5.2b29).
        return Decision(CONTROL_CHARGE, "preheat")
    return Decision(CONTROL_PAUSE, "waiting")


def current_price(prices: Sequence[PriceSlot], now: datetime) -> float | None:
    return price_at(list(prices), now)
