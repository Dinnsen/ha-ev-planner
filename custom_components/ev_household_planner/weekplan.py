"""The week plan: which car charges in which hour of the coming week, and how much.

One plan for each charger, hour by hour for seven days, worked out in one place. Every screen shows it,
and only the part for the car's current stay at home is handed on: as a target and a time to be done by,
to the planner that picks the hours and the control that runs the charger, which do not change.

How it is worked out, for each car at a charger:

- The week is split into stays: the hours the car is expected home, from coming home to leaving.
- Each day the car leaves, it takes what that weekday takes on a hard day (as careful as chosen). Before
  that it must have that, the reserve on top, and never less than its own minimum.
- Those needs are met in order of time with the cheapest hours at home before each departure. Two cars at
  one charger never get the same hour.
- Then, only in free hours: the hours under the low-price limit up to that level (the highest of the steps the
  hour is at or under); a full charge when one is due, in the cheapest stay ending in a departure; and with
  "always cheapest" the week's cheapest hours up to the preferred level when that is a worthwhile charge, or
  with "fill up" every stay to it.

Nothing here reads Home Assistant: it is fed plain numbers, so it can be tested on its own.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from itertools import product
from typing import Any

HOURS = 168
# A forecast price counts for a bit more than it says: the further ahead, the less sure.
FORECAST_RISK = 0.5
PATTERN_ERROR = 0.45
# "Always cheapest" also takes the cheapest quarter of the week's hours at home, for a charge worth starting.
CHEAP_SHARE = 0.25
CHEAP_MIN_KWH = 2.0
CHEAP_MIN_SHARE = 0.10
EPSILON = 1e-6

WHY_NEED = "need"
WHY_FULL = "full"
WHY_LOW = "low_price"
WHY_CHEAP = "cheap"
WHY_FILL = "fill"
ORDER = (WHY_FULL, WHY_NEED, WHY_LOW, WHY_FILL, WHY_CHEAP)


@dataclass
class Hour:
    """One hour of the week: when it starts, its price, and how sure that price is."""

    start: datetime
    price: float | None
    kind: str = "known"  # known, forecast, pattern or none
    error: float = 0.0  # the price's expected error, relative
    share: float = 1.0  # the part of the hour that is left (the first hour is under way)

    @property
    def cost(self) -> float:
        """The price the choice goes by: a guess counts for a bit more than it says."""
        price = 1.0 if self.price is None else self.price
        return price + FORECAST_RISK * self.error * abs(price)


@dataclass
class WeekCar:
    """What the plan needs to know about a car, in kWh and in the week's hours."""

    vehicle_id: str
    capacity: float
    soc: float
    power: float
    minimum: float  # never less than this when it leaves
    preferred: Sequence[float]  # the level it is normally filled to, for each hour (its weekday's)
    hard: Sequence[float]  # what each day from today takes on a hard day
    typical: Sequence[float]  # and on a typical one
    reserve: float
    home: Sequence[bool]
    low_price: float | None = None
    low_level: float | None = None
    # More low-price steps (2.5.0b110; PLANREGLER.md, rule 18): (price, level in kWh), each like the first. Left out,
    # the plan is as before.
    low_steps: Sequence[tuple[float, float]] = ()
    # EV Planner raises the car's own limit for a low-price step (as for a trip): its hours may go over ``top``, never
    # over a Fast target at its ready-by time (rules 11 and 18; 2.5.0b110). Left out, the plan is as before.
    low_over_top: bool = False
    full_level: float | None = None
    full_due: int | None = None  # the hour from which a full charge is due; None: none due this week
    fill: bool = False  # fill up every stay instead of "always cheapest"
    ceiling: float | None = None  # never dearer than this, except for what it must have at the least
    blocked: Sequence[bool] | None = None  # hours it may not charge in (before its earliest start)
    # A level the car must have when it leaves on a day, whatever the price: a Fast day's own target (kWh, for each
    # day from today; 0: none). PLANREGLER.md, rule 4: a requirement, before the week's needs (2.5.0b82).
    required: Sequence[float] | None = None
    # 2.5.0b91 (PLANREGLER.md, rules 10-13). Left out, the plan is as before.
    gone: Sequence[bool] | None = None  # the hours it is known to have left in: its only departures
    ready: Sequence[bool] | None = None  # the hours of the household's own ready-by times
    top: float | None = None  # the car's own charge limit (kWh): never planned over it
    rate: Callable[[float], float] | None = None  # what an hour puts in the battery at a level (kWh), learned
    part: Sequence[float] | None = None  # the share of each hour it may charge in (the learned buffer)
    ripe: bool = True  # its days are known: until then only the minimum and Fast are requirements
    # 2.5.0b92 (PLANREGLER.md, rules 1 and 14). Left out, the plan is as before.
    lift: Sequence[bool] | None = (
        None  # departures that are a trip or a calendar's: its target goes over the car's limit
    )
    urgent: float | None = None  # "Lad straks": below this it charges at once, whatever the price (kWh)
    # 2.5.0b98 (PLANREGLER.md, rule 15). Left out, the plan is as before.
    held: Sequence[float] = ()  # a period under way: what it charges on in the hours from now (kWh each)
    # 2.5.0b101 (PLANREGLER.md, rule 2). Left out, the plan is as before.
    plugged: bool | None = None  # False: known not to be plugged in, so it cannot charge in the hour that is now
    # 2.5.0b105 (PLANREGLER.md, rules 1, 4, 11 and 16). Left out, the plan is as before.
    # What the car must have at each departure, by hour (kWh; 0: none). Given, a requirement is its departure's, not
    # its day's, and every ready-by and trip hour is a departure of its own, even a second one in a day.
    required_at: Sequence[float] | None = None
    off_days: Sequence[bool] | None = None  # the days set to "Ingen afgang": only the minimum is asked of them
    # Its share of a supply limit it shares with cars at other chargers (kWh each hour at the most; rule 0's supply
    # paragraph). Left out, the plan is as before.
    supply: Sequence[float] | None = None


@dataclass
class CarWeek:
    """A car's week: what it charges each hour and why, and where its battery is expected to be."""

    vehicle_id: str
    charge: list[float]
    why: list[str | None]
    soc_hard: list[float]  # with a hard day every day (for the screens)
    soc_typical: list[float]  # with a typical day every day: what the plan goes by between departures
    leaves: list[tuple[int, int, float]]  # (hour, day, what that day takes on a hard day)
    short: list[int] = field(default_factory=list)  # hours it leaves without enough, nothing to be done
    full_at: int | None = None  # the departure a full charge is planned before
    # The hours the charger is another car's: it charges then, or the cable is not moved in its night (rule 2).
    taken: list[bool] = field(default_factory=list)


def leaving(car: WeekCar, hours: Sequence[Hour], day_of: Sequence[int]) -> list[tuple[int, int, float]]:
    """When the car takes each day's driving: the first time it leaves that day.

    A day it is expected home all day takes it at the end of the day (it may still drive a little). Today
    counts only when it still leaves today.
    """
    out: list[tuple[int, int, float]] = []
    count = len(hours)
    seen: set[int] = set()
    for hour in range(1, count):
        day = day_of[hour]
        # A ready-by time and a trip are always departures (2.5.0b105, rules 1 and 4): a second one in a day takes
        # nothing more of the day's driving, which is taken at its first departure.
        own = car.required_at is not None and car.ready is not None and car.ready[hour]
        if (day in seen and not own) or day >= len(car.hard):
            continue
        # Known departures only, where they are given (rule 10): an hour it is only sometimes out in is none.
        leaves = own or (
            (car.gone[hour] and not car.gone[hour - 1])
            if car.gone is not None
            else (car.home[hour - 1] and not car.home[hour])
        )
        if leaves:
            out.append((hour, day, 0.0 if day in seen else car.hard[day]))
            seen.add(day)
    days = sorted(set(day_of))
    for day in days:
        if day in seen or day == 0 or day >= len(car.hard):
            continue
        last = max(hour for hour in range(count) if day_of[hour] == day)
        if last + 1 < count:
            out.append((last + 1, day, car.hard[day]))
    return sorted(out)


class _Plan:
    """The plan as it is built: the charge in each hour, and who has the charger then."""

    def __init__(
        self,
        cars: Sequence[WeekCar],
        hours: Sequence[Hour],
        day_of: Sequence[int],
        window: Sequence[int | None] | None = None,
        holder: str | None = None,
        owners: Mapping[int, str] | None = None,
    ) -> None:
        self.cars = list(cars)
        # The hours the cable is not moved (a night, by default): each such stretch is one car's at a shared charger.
        self.window = list(window) if window is not None and len(cars) > 1 else [None] * len(hours)
        self.stretch: dict[int, list[int]] = {}
        for hour, key in enumerate(self.window):
            if key is not None:
                self.stretch.setdefault(key, []).append(hour)
        # The car plugged in now keeps the stretch it is in.
        self.owner: dict[int, str] = {}
        if holder is not None and self.window and self.window[0] is not None:
            self.owner[self.window[0]] = holder
        # A night the household has given a car (Insight's question, "keep it plugged in"; 2.5.0b83).
        for key, vid in (owners or {}).items():
            if key in self.stretch and any(car.vehicle_id == vid for car in cars):
                self.owner.setdefault(key, vid)
        self.hours = list(hours)
        self.day_of = list(day_of)
        self.count = len(hours)
        self.charge = {car.vehicle_id: [0.0] * self.count for car in cars}
        self.why: dict[str, list[str | None]] = {car.vehicle_id: [None] * self.count for car in cars}
        self.holder: list[str | None] = [None] * self.count
        # The cap each charged hour was planned under: a charge earlier must not push it over.
        self.limit = {car.vehicle_id: [car.capacity] * self.count for car in cars}
        self.leaves = {car.vehicle_id: leaving(car, hours, day_of) for car in cars}
        # The most each hour may charge to: the car's own limit, and a Fast target at the ready-by time the stay
        # ends with (rule 11: Fast is a ceiling as well as a requirement).
        self.top = {car.vehicle_id: self._tops(car, car.top) for car in cars}
        # The same without the car's own limit, for a low-price step EV Planner raises the limit for (2.5.0b110).
        self.low_top = {car.vehicle_id: self._tops(car, None if car.low_over_top else car.top) for car in cars}
        # Between departures a day takes what it typically does; only the day ahead is counted as a hard one.
        self.used = {car.vehicle_id: [0.0] * self.count for car in cars}
        for car in cars:
            counted: set[int] = set()
            for hour, day, _need in self.leaves[car.vehicle_id]:
                if day in counted:
                    continue  # a second departure that day (2.5.0b105): the day's driving is taken once
                counted.add(day)
                self.used[car.vehicle_id][hour] += car.typical[day] if day < len(car.typical) else 0.0

    def _tops(self, car: WeekCar, limit: float | None) -> list[float]:
        top = min(car.capacity, limit) if limit is not None else car.capacity
        out = [top] * self.count
        if car.ready is None or (car.required is None and car.required_at is None):
            return out
        departures = sorted(hour for hour, _day, _need in self.leaves[car.vehicle_id])
        nxt = 0
        for hour in range(self.count):
            while nxt < len(departures) and departures[nxt] <= hour:
                nxt += 1
            if nxt >= len(departures):
                break
            leave = departures[nxt]
            day = self.day_of[leave]
            if car.required_at is not None:
                # The departure's own requirement (2.5.0b105): a trip's 90 % is the ceiling before the trip only.
                need = car.required_at[leave] if car.ready[leave] and leave < len(car.required_at) else 0.0
            else:
                need = car.required[day] if car.required is not None and 0 <= day < len(car.required) else 0.0
            if car.ready[leave] and need > EPSILON:
                # A trip's own target goes over the car's limit (EV Planner raises the limit for it).
                lifted = car.lift is not None and car.lift[leave]
                out[hour] = min(car.capacity, need) if lifted else min(top, need)
        return out

    def level(self, car: WeekCar) -> list[float]:
        """The battery at the end of each hour: driving taken as it leaves, then what the hour charges."""
        out = []
        soc = car.soc
        charge, used = self.charge[car.vehicle_id], self.used[car.vehicle_id]
        for hour in range(self.count):
            soc = soc - used[hour] + charge[hour]
            out.append(soc)
        return out

    def before(self, car: WeekCar, hour: int) -> float:
        """The battery just before the car leaves in ``hour``."""
        if hour <= 0:
            return car.soc
        return self.level(car)[hour - 1]

    def context(self, car: WeekCar) -> tuple[list[float], list[float], list[float]]:
        """The battery each hour, and from each hour on: its highest until the car leaves, and at all."""
        levels = self.level(car)
        count = self.count
        used = self.used[car.vehicle_id]
        stay_top = [0.0] * count
        all_top = [0.0] * count
        top = run = -1e9
        for hour in range(count - 1, -1, -1):
            top = max(top, levels[hour])
            all_top[hour] = top
            run = levels[hour] if hour + 1 >= count or used[hour + 1] > 0 else max(run, levels[hour])
            stay_top[hour] = run
        return levels, stay_top, all_top

    def taken(self, car: WeekCar, hour: int) -> bool:
        """Whether the stretch the cable is not moved in, that ``hour`` is in, is another car's."""
        key = self.window[hour]
        if key is None:
            return False
        owner = self.owner.get(key)
        if owner is None:
            owner = next(
                (
                    other.vehicle_id
                    for other in self.cars
                    for h in self.stretch[key]
                    if self.charge[other.vehicle_id][h] > EPSILON
                ),
                None,
            )
        return owner is not None and owner != car.vehicle_id

    def room(
        self,
        car: WeekCar,
        hour: int,
        cap: float,
        ctx: tuple[list[float], ...],
        *,
        displace: bool = False,
        dear: bool = False,
        low: bool = False,
    ) -> float:
        """How much more ``hour`` can give the car: its power, and the caps from then on.

        A later charge that would go over its own cap gives way to this one (it is trimmed when this is
        added), unless it is cheaper: then it stays and this hour gives less. ``displace``: it always gives way.
        ``low``: a low-price step's hour, under the car's own limit only when EV Planner cannot raise it (rule 18).
        """
        here = self.hours[hour]
        if not car.home[hour] or (here.price is None and here.kind != "none"):
            return 0.0
        if car.blocked is not None and car.blocked[hour]:
            return 0.0
        if hour == 0 and car.plugged is False:
            return 0.0  # no cable in it: the hour that is now is not its (rule 2)
        if not dear and car.ceiling is not None and here.price is not None and here.price > car.ceiling + EPSILON:
            return 0.0
        holder = self.holder[hour]
        if (holder is not None and holder != car.vehicle_id) or self.taken(car, hour):
            return 0.0
        levels, stay_top, all_top = ctx
        full = car.power * here.share
        if car.part is not None:
            full *= car.part[hour]
        if car.rate is not None:
            # What the hour puts in the battery at the level it starts at: the car's own learned speed (rule 11).
            start = car.soc if hour == 0 else levels[hour - 1]
            full = min(full, car.rate(start) * here.share * (car.part[hour] if car.part is not None else 1.0))
        if car.supply is not None and hour < len(car.supply):
            # Its share of the supply limit in that hour: two cars behind one fuse do not both get their full power.
            # The share is from the grid; the battery gets it as the car's learned rate has its power.
            start = car.soc if hour == 0 else levels[hour - 1]
            into = min(1.0, car.rate(start) / car.power) if car.rate is not None and car.power > 0 else 1.0
            full = min(full, car.supply[hour] * into * here.share * (car.part[hour] if car.part is not None else 1.0))
        left = full - self.charge[car.vehicle_id][hour]
        if left <= EPSILON:
            return 0.0
        cap = min(cap, (self.low_top if low else self.top)[car.vehicle_id][hour])
        charged, limit = self.charge[car.vehicle_id], self.limit[car.vehicle_id]
        kept = car.capacity
        if not displace:
            for later in range(hour + 1, self.count):
                if charged[later] > EPSILON and self.hours[later].cost < here.cost - EPSILON:
                    kept = min(kept, limit[later] - levels[later])
        # Under the cap until the car leaves, never over full, and no cheaper later charge pushed over its cap.
        return max(0.0, min(left, cap - stay_top[hour], car.capacity - all_top[hour], kept))

    def add(self, car: WeekCar, hour: int, kwh: float, why: str, cap: float, *, low: bool = False) -> None:
        vid = car.vehicle_id
        cap = min(cap, (self.low_top if low else self.top)[vid][hour])
        if self.charge[vid][hour] <= EPSILON:
            self.limit[vid][hour] = cap
        else:
            self.limit[vid][hour] = max(self.limit[vid][hour], cap)
        self.charge[vid][hour] += kwh
        self.holder[hour] = vid
        if self.why[vid][hour] is None:
            self.why[vid][hour] = why
        # Later charges now over their cap give way, the earliest first.
        levels = self.level(car)
        lowered = 0.0
        for later in range(hour + 1, self.count):
            if self.charge[vid][later] <= EPSILON:
                continue
            over = levels[later] - lowered - self.limit[vid][later]
            if over > EPSILON:
                cut = min(self.charge[vid][later], over)
                self.charge[vid][later] -= cut
                lowered += cut
                if self.charge[vid][later] <= EPSILON:
                    self.charge[vid][later] = 0.0
                    self.why[vid][later] = None
                    if self.holder[later] == vid:
                        self.holder[later] = None

    def fill(
        self,
        car: WeekCar,
        hours: Sequence[int],
        wanted: float,
        cap: float,
        why: str,
        until: int,
        *,
        displace: bool = False,
        dear: bool = False,
    ) -> float:
        """Raise the battery just before ``until`` by ``wanted`` kWh with the cheapest of ``hours``.

        ``dear``: hours over the car's price ceiling count too (for what it must have at the least).
        """
        got = 0.0
        order = sorted((h for h in hours if h < until), key=lambda h: (self.hours[h].cost, -h))
        done: set[int] = set()
        while wanted - got > EPSILON:
            ctx = self.context(car)
            for hour in order:
                if hour in done:
                    continue
                give = self.room(car, hour, cap, ctx, displace=displace, dear=dear)
                if give <= EPSILON:
                    done.add(hour)
                    continue
                give = min(give, wanted - got)
                self.add(car, hour, give, why, cap)
                got += give
                done.add(hour)
                break
            else:
                break
        return got

    def stay(self, car: WeekCar, until: int) -> list[int]:
        """The hours at home in the stay that ends with leaving in ``until``."""
        out = []
        hour = until - 1
        while hour >= 0 and car.home[hour]:
            out.append(hour)
            hour -= 1
        return out[::-1]


def _keep_charger(
    cars: Sequence[WeekCar],
    hours: Sequence[Hour],
    day_of: Sequence[int],
    window: Sequence[int | None] | None,
    holder: str,
    owners: Mapping[int, str] | None,
    always: bool,
    wait: bool = False,
) -> tuple[list[WeekCar], Mapping[int, str] | None]:
    """Rule 2 as before (2.5.0b101-2.5.1b3): the car in the charger keeps the hours it would charge in itself while
    it is home, and the nights they are in; a night another car requires is not kept for a wish.

    ``wait`` (proposal fix2, the owner 29/12): until the household has answered the evening question, the car in the
    charger keeps it: no night is handed over for the other car, and the other cars get no hour outside the nights
    while it is home (nobody is asked to move the cable then)."""
    # The car in the charger keeps it until the plug is moved (rule 2; 2.5.0b101): what it would charge by itself
    # while it is home is its own, and the other cars are planned around those hours. (27/11: the Mercedes was
    # plugged in under its minimum for five hours and never charged; each hour went to the Tesla, which was not.)
    mine = next((car for car in cars if car.vehicle_id == holder), None)
    if mine is not None:
        own = plan_week([mine], hours, day_of, always=always, window=window, holder=holder, owners=owners)[holder]
        until = next((index for index in range(1, len(hours)) if not mine.home[index]), len(hours))
        given = owners or {}

        def another(index: int) -> bool:
            """The hour is in a night that was given to another car (rule 2)."""
            key = window[index] if window is not None else None
            return key is not None and given.get(key, holder) != holder

        # All it would charge in, its cheap hours too (the user, 28/11: "også de billige timer").
        kept = {index for index in range(until) if own.charge[index] > EPSILON and not another(index)}
        if kept and window is not None and not wait:
            # A night another car requires is not kept for a wish (rule 2, the user 1/12; 2.5.1b3): when the other
            # car leaves without enough unless it has the night, and the car in the charger has what it needs
            # without it, the car in the charger charges before the night and the night is the other car's.
            # (1/12: the Mercedes, plugged in at 20 % for 30 %, kept the night for its cheapest 45 minutes; the
            # Tesla, which must have 100 % at 07.00, got 17-20 and left with 63 %.)
            given = dict(given)
            others = [car for car in cars if car.vehicle_id != holder]

            def blocked(car: WeekCar, taken: set[int]) -> WeekCar:
                return replace(
                    car,
                    blocked=[
                        bool(car.blocked[index] if car.blocked is not None else False) or index in taken
                        for index in range(len(hours))
                    ],
                )

            def shorts(taken: set[int]) -> set[tuple[str, int]]:
                # The other cars, around the hours and the nights the car in the charger keeps.
                nights = {key for index in taken if (key := window[index]) is not None}
                every = taken | {index for index in range(len(hours)) if window[index] in nights}
                weeks = plan_week(
                    [blocked(car, every) for car in others],
                    hours,
                    day_of,
                    always=always,
                    window=window,
                    owners=given,
                )
                return {(vid, hour) for vid, week in weeks.items() for hour in week.short}

            keys: set[int] = {key for index in kept if (key := window[index]) is not None}
            for key in sorted(keys):
                span = {index for index in range(len(hours)) if window[index] == key}
                if key in given or window[0] == key or not span & kept:
                    continue  # the household's own choice, or the night it is in: the cable is not moved
                lacking = shorts(kept)
                if not lacking:
                    break
                fixed = lacking - shorts(kept - span)
                if not fixed:
                    continue
                without = plan_week(
                    [blocked(mine, span)], hours, day_of, always=always, window=window, holder=holder, owners=given
                )[holder]
                if set(without.short) - set(own.short):
                    continue  # the car in the charger needs the night itself
                own = without
                given[key] = min(fixed)[0]
                kept = {index for index in range(until) if own.charge[index] > EPSILON and not another(index)}
        # Waiting for the answer: its hours at home outside the nights are its own as well.
        # The hour it leaves in too: the cable is in it until it has actually left (rule 2).
        day = (
            {index for index in range(min(until + 1, len(hours))) if window is None or window[index] is None}
            if wait
            else set()
        )
        if kept:
            # A night it charges in is its night: not given to another car by need (rule 2), which had the
            # car in the charger wait for the morning while the night stood unused (27/11, 2.5.0b103).
            nights = {window[index] for index in kept} if window is not None else set()
            owners = {**{key: holder for key in nights if key is not None}, **given}
        if kept or day:
            cars = [
                car
                if car.vehicle_id == holder
                else replace(
                    car,
                    blocked=[
                        bool(car.blocked[index] if car.blocked is not None else False) or index in kept or index in day
                        for index in range(len(hours))
                    ],
                )
                for car in cars
            ]
    return list(cars), owners


NIGHTS_AHEAD = 3  # the nights shared in turn; later ones go by need, and the plan is made again before them
MAX_TRIES = 9  # the most ways to give the coming nights that are tried together (two cars: three nights)
MOVE_COST = 3.0  # what moving the cable is worth (kr.): a night is moved to another car only for a bigger saving


def _nights_in_turn(
    cars: Sequence[WeekCar],
    hours: Sequence[Hour],
    day_of: Sequence[int],
    window: Sequence[int | None] | None,
    holder: str,
    owners: Mapping[int, str] | None,
    always: bool,
    swap: int | None,
) -> tuple[dict[int, str], list[WeekCar]]:
    """The coming nights at a shared charger, one car each, and every car planned around the cable.

    The car in the charger keeps it, the night too, unless another car would otherwise leave without enough, or the
    nights cost less given in turn: each night goes, in order, to the car for which the week then has the fewest
    departures without enough, then the lowest cost; on a tie it stays with the car the cable is in (fewer moves).
    A night the household has given a car, and the night that has begun, are not moved. Returns the nights' owners
    and the cars, each blocked from the hours it has no cable in.
    """
    count = len(hours)
    by_id = {car.vehicle_id: car for car in cars}
    given = dict(owners or {})
    keys: list[int] = []
    spans: dict[int, list[int]] = {}
    for index in range(count):
        key = window[index] if window is not None else None
        if key is not None:
            if key not in spans:
                keys.append(key)
            spans.setdefault(key, []).append(index)
    if keys and window is not None and window[0] is not None:
        given.setdefault(window[0], holder)  # the night it is in: the cable is not moved
    if by_id.get(holder) is not None and window is not None:
        # A period under way that runs into a night: that night is the car in the charger's (rules 2 and 15).
        running = by_id[holder].held
        for index in range(min(count, len(running))):
            if running[index] <= EPSILON or not by_id[holder].home[index]:
                break
            if (night := window[index]) is not None:
                given.setdefault(night, holder)

    def handover(key: int) -> int:
        """The hour the cable goes to the car of the night ``key``: the evening question, or the night's start."""
        begin = spans[key][0]
        if swap is not None:
            for index in range(begin - 1, max(-1, begin - 12), -1):
                if window is not None and window[index] is not None:
                    break
                if hours[index].start.hour == swap:
                    return index
        return begin

    # A period under way in the charger is charged to its end (rule 15): the cable is not moved before it ends.
    mine = by_id.get(holder)
    under_way = 0
    if mine is not None:
        while under_way < min(count, len(mine.held)) and mine.held[under_way] > EPSILON and mine.home[under_way]:
            under_way += 1

    # When each car leaves: a known departure, the end of a stay at home, or a ready-by time; not leaving()'s end of
    # a day it is home all day, which is no departure (the cable stays in it).
    departs: dict[str, set[int]] = {}
    for car in cars:
        out_at: set[int] = set()
        for index in range(1, count):
            if car.gone is not None:
                if car.gone[index] and not car.gone[index - 1]:
                    out_at.add(index)
            elif car.home[index - 1] and not car.home[index]:
                out_at.add(index)
            if car.required_at is not None and car.ready is not None and car.ready[index]:
                out_at.add(index)
        departs[car.vehicle_id] = out_at

    def begins(key: int) -> int:
        """The hour the cable is moved for the night ``key``: its hand-over, not before a period under way ends."""
        return max(handover(key), under_way)

    def cable(assigned: Mapping[int, str]) -> list[str | None]:
        """Who has the cable in each hour: the car in it now, then each night's car from its hand-over until it
        leaves; None where it is not known (the charger is free, or a night has no car yet)."""
        out: list[str | None] = [None] * count
        moves = {begins(key): key for key in keys if key in assigned}
        who: str | None = holder
        for index in range(count):
            key = window[index] if window is not None else None
            if index in moves:
                who = assigned[moves[index]]
            elif key is not None and key not in assigned and index >= under_way:
                who = None
            if who is not None and (not by_id[who].home[index] or index in departs[who]):
                if index and out[index - 1] == who:
                    # The hour it leaves in is still its own: the cable is in it until it has actually left, and
                    # nobody has said they will put another car in after it (rule 2; 29/12: the car without the
                    # cable was planned 07-08 while the car in the cable left at 07.30, and looked not short).
                    out[index] = who
                    who = None
                    continue
                who = None  # it has left: the charger is free, and who is put in next is not known
            out[index] = who
        return out

    def blocked(car: WeekCar, assigned: Mapping[int, str], held: Sequence[str | None]) -> WeekCar:
        vid = car.vehicle_id
        theirs = {index for key, owner in assigned.items() if owner != vid for index in spans.get(key, [])}
        return replace(
            car,
            blocked=[
                bool(car.blocked[index] if car.blocked is not None else False)
                or index in theirs
                or (held[index] is not None and held[index] != vid)
                for index in range(count)
            ],
        )

    # What is left in the batteries at the end is worth the week's middle price: a plan is not cheaper for charging less.
    known = sorted(hour.cost for hour in hours if hour.price is not None)
    worth = known[len(known) // 2] if known else 1.0

    def score(assigned: Mapping[int, str]) -> tuple[dict[str, list[int]], float, float]:
        """The cars planned together around the cable, the nights not given yet by need (as the plan would):
        departures without enough for each car, how much they lack, and the cost."""
        held = cable(assigned)
        weeks = plan_week(
            [blocked(car, assigned, held) for car in cars], hours, day_of, always=always, window=window, owners=assigned
        )
        short: dict[str, list[int]] = {}
        lacking, cost = 0.0, 0.0
        for car in cars:
            week = weeks[car.vehicle_id]
            # Only the departures before the nights that are not shared in turn: those nights go by need in this
            # plan, from the levels at its start, and the plan is made again before them.
            short[car.vehicle_id] = [hour for hour in week.short if hour < horizon]
            for hour in short[car.vehicle_id]:
                lacking += max(0.0, car.preferred[min(hour, count - 1)] - (week.soc_typical[hour - 1] if hour else 0))
            cost += sum(kwh * hours[index].cost for index, kwh in enumerate(week.charge))
            cost -= (week.soc_typical[-1] if week.soc_typical else car.soc) * worth
        return short, round(lacking, 1), cost

    # The coming nights not given yet, each with the cars home for most of it; as many as can be tried together.
    ahead: list[tuple[int, list[str]]] = []
    tries = 1
    for key in keys:
        if key in given:
            continue
        members = spans[key]
        options = [car.vehicle_id for car in cars if sum(car.home[index] for index in members) * 2 >= len(members)]
        if not options:
            continue
        if len(ahead) >= NIGHTS_AHEAD or tries * len(options) > MAX_TRIES:
            break
        ahead.append((key, options))
        tries *= len(options)
    if not ahead:
        held = cable(given)
        return given, [blocked(car, given, held) for car in cars]
    later = [key for key in keys if key > ahead[-1][0] and key not in given]
    horizon = spans[later[0]][0] if later else count
    nexts = {car.vehicle_id: sorted(hour for hour, _day, _need in leaving(car, hours, day_of)) for car in cars}

    def first_after(vid: str, hour: int) -> int | None:
        return next((leave for leave in nexts[vid] if leave > hour), None)

    # Every way to give the coming nights, each planned with the cars around the cable.
    tried: dict[tuple[str, ...], tuple[dict[str, list[int]], float, float, list[str | None]]] = {}
    for choice in product(*(options for _key, options in ahead)):
        assigned = {**given, **{key: vid for (key, _options), vid in zip(ahead, choice, strict=True)}}
        held = cable(assigned)
        # The car the cable is in when each night begins (None: the charger is free, nobody is in it).
        keepers = [held[begins(key) - 1] if begins(key) > 0 else holder for key, _options in ahead]
        tried[choice] = (*score(assigned), keepers)
    best: tuple[int, float, float, tuple[str, ...]] | None = None
    for choice, (short, lacking, cost, keepers) in tried.items():
        moves = 0
        allowed = True
        for night, ((key, _options), vid, keeper) in enumerate(zip(ahead, choice, keepers, strict=True)):
            if keeper is None or keeper == vid:
                continue
            moves += 1
            # The car the cable is in needs the night itself when, without it, it leaves without enough the next
            # time it leaves (not some day later, which a later night can still give it): it keeps it (rule 2).
            leave = first_after(keeper, spans[key][0])
            if leave is None or leave not in short.get(keeper, []):
                continue
            if any(
                other[:night] == choice[:night] and other[night] == keeper and leave not in found[0].get(keeper, [])
                for other, found in tried.items()
            ):
                allowed = False
                break
        if not allowed:
            continue
        # Fewest departures without enough, then the least lacking, then the cost; moving the cable is worth
        # something too, so it moves only for a real saving.
        total = sum(len(hours_short) for hours_short in short.values())
        rank = (total, lacking, round(cost + moves * MOVE_COST, 2), choice)
        if best is None or rank < best:
            best = rank
    if best is not None:
        given.update({key: vid for (key, _options), vid in zip(ahead, best[3], strict=True)})
    held = cable(given)
    return given, [blocked(car, given, held) for car in cars]


def _nights_by_need(plan: _Plan, cars: Sequence[WeekCar], free: frozenset[int] = frozenset()) -> set[int]:
    """A night not begun goes to the car that lacks the most when it next leaves (PLANREGLER.md, rule 2; 2.5.0b91).

    The car plugged in keeps the night it is in, and a night the household gave a car stays that car's. A car that
    lacks nothing, or is not home for most of the night, does not get it this way.
    """
    given: set[int] = set()
    if len(cars) < 2:
        return given
    days = {(car.vehicle_id, hour): day for car in cars for hour, day, _need in plan.leaves[car.vehicle_id]}
    for key, members in plan.stretch.items():
        if key in plan.owner or key in free or not members:
            continue
        first = members[0]
        best: tuple[float, str] | None = None
        for car in cars:
            if car.gone is None or sum(car.home[h] for h in members) * 2 < len(members):
                continue
            after = next(((h, n) for h, _d, n in plan.leaves[car.vehicle_id] if h > first), None)
            if after is None:
                continue
            leave, need = after
            _must, wanted = _wanted(plan, car, leave, days.get((car.vehicle_id, leave), -1), need)
            lack = wanted - plan.before(car, first)
            if lack > EPSILON and (best is None or lack > best[0] + EPSILON):
                best = (lack, car.vehicle_id)
        if best is not None:
            plan.owner[key] = best[1]
            given.add(key)
    return given


def _wanted(plan: _Plan, car: WeekCar, hour: int, day: int, need: float) -> tuple[float, float]:
    """What the car must have when it leaves in ``hour`` (whatever the price), and what it should have."""
    required = car.required[day] if car.required is not None and 0 <= day < len(car.required) else 0.0
    if car.ready is not None and not car.ready[hour]:
        # A Fast target holds at the day's ready-by time; another departure that day is not held to it.
        required = 0.0
    if car.required_at is not None:
        # The departure's own requirement, not its day's (2.5.0b105, rules 4 and 11).
        required = car.required_at[hour] if 0 <= hour < len(car.required_at) else 0.0
    must = max(car.minimum, required)
    off = car.off_days is not None and 0 <= day < len(car.off_days) and car.off_days[day]
    if not car.ripe or (off and not (car.gone is not None and car.gone[hour])):
        # Its days are not known yet: only what the household has set is a requirement (rule 12). A day without a
        # departure ("Ingen afgang") asks only the minimum, not the reserve (rule 16; 2.5.0b105).
        wanted = must
    else:
        if day == 0 and car.ready is not None and not car.ready[hour] and len(car.typical) > 0:
            # A trip later today, not at a ready-by time: what a typical day takes, not the hard day's whole.
            need = min(need, car.typical[0])
        wanted = max(must, need + car.reserve)
    # Never planned over the car's own limit, nor over a Fast target at its ready-by time (rule 11).
    # (A day that takes more than the battery holds is still told as short.)
    top = plan.top[car.vehicle_id][max(0, hour - 1)]
    if top < car.capacity - EPSILON:
        wanted = min(wanted, top)
    return min(must, wanted), wanted


def plan_week(
    cars: Sequence[WeekCar],
    hours: Sequence[Hour],
    day_of: Sequence[int],
    *,
    always: bool = False,
    window: Sequence[int | None] | None = None,
    holder: str | None = None,
    owners: Mapping[int, str] | None = None,
    keep: bool = False,
    free: frozenset[int] = frozenset(),
    swap: int | None = None,
    wait: bool = False,
) -> dict[str, CarWeek]:
    """The cheapest week for cars that share one charger (or one car alone).

    ``always``: every stay is filled to the preferred level (the old "every night"), for every car.
    ``window``: for each hour, the stretch it belongs to of hours the cable is not moved in (None: it may be);
    at a shared charger each stretch is one car's, the ``holder`` (plugged in now) keeping the one it is in.
    ``keep``: the car in the charger has the charger (rule 2; when Insight steers): the hours it would charge in
    while it is home are its own, and so are the nights they are in. A night that went to a car by need, and that
    the car then charges nothing in, is free for the other car (``free``: those nights, the plan is made again).
    ``swap``: the hour of the day the household is asked to move the cable for a night (Insight's evening question):
    from then the cable is in the night's car (None: from the night's start).
    ``wait``: no answer to the evening question yet (the owner 29/12): the car in the charger keeps it, the night too,
    and the other cars get no hour outside the nights while it is home. With ``swap`` the nights after tonight are
    shared in turn (each is asked about on its evening); without, ``_keep_charger``.
    """
    if keep and holder is not None and len(cars) > 1:
        # One charger, one cable: a car whose cable is not known is not in it, when another car is (2.5.0b104).
        cars = [
            replace(car, plugged=False) if car.vehicle_id != holder and car.plugged is None else car for car in cars
        ]
        if wait and window is not None:
            # Waiting for the answer (the owner 29/12): tonight is the car in the charger's while it is home for it,
            # whether it charges in it or not; the plan never counts on a cable nobody has said they will move. With
            # the question (``swap``) the nights after are shared in turn, as they are asked about on their evenings.
            tonight = next((key for key in window if key is not None), None)
            mine = next((car for car in cars if car.vehicle_id == holder), None)
            if tonight is not None and tonight not in (owners or {}) and mine is not None:
                span = [index for index, key in enumerate(window) if key == tonight]
                if sum(mine.home[index] for index in span) * 2 >= len(span):
                    owners = {**(owners or {}), tonight: holder}
        if swap is not None and any(car.vehicle_id == holder for car in cars):
            # The nights in turn (rule 2, proposal fix2), when the household is asked in the evening (``swap``): the
            # car in the charger has it, also the night, until the plug is moved; the coming nights are shared so that
            # each car leaves with enough, at the lowest cost, moving the cable as seldom as possible. A car that is
            # home without the cable charges only in a night it is given and after it, while the cable is in it.
            owners, cars = _nights_in_turn(cars, hours, day_of, window, holder, owners, always, swap)
        else:
            cars, owners = _keep_charger(cars, hours, day_of, window, holder, owners, always, wait)
    plan = _Plan(cars, hours, day_of, window, holder, owners)
    needed = _nights_by_need(plan, cars, free)

    # A period under way is charged to its end: a new plan is for the periods after it (rule 15).
    for car in cars:
        level = car.soc
        for hour, kwh in enumerate(car.held):
            if kwh <= EPSILON or hour >= plan.count or not car.home[hour]:
                break
            level += kwh
            give = plan.room(car, hour, level, plan.context(car), displace=True, dear=True)
            if give > EPSILON:
                plan.add(car, hour, min(give, kwh), WHY_NEED, level)

    # 0. "Lad straks": under its level the car charges from now, hour by hour, whatever the price (rule 14).
    for car in cars:
        if car.urgent is None or car.soc >= car.urgent - EPSILON:
            continue
        for hour in range(plan.count):
            missing = car.urgent - plan.level(car)[hour - 1] if hour else car.urgent - car.soc
            if missing <= EPSILON:
                break
            if not car.home[hour]:
                break
            give = plan.room(car, hour, car.urgent, plan.context(car), displace=True, dear=True)
            if give > EPSILON:
                plan.add(car, hour, min(give, missing), WHY_NEED, car.urgent)
    count = len(hours)
    every = range(count)
    short: dict[str, list[int]] = {car.vehicle_id: [] for car in cars}

    # 1. Enough at every departure: the hard day, the reserve and the minimum. In order of time.
    events = sorted(
        ((hour, index, need) for index, car in enumerate(cars) for hour, _day, need in plan.leaves[car.vehicle_id]),
        key=lambda event: (event[0], event[1]),
    )
    days = {(car.vehicle_id, hour): day for car in cars for hour, day, _need in plan.leaves[car.vehicle_id]}
    for hour, index, need in events:
        car = cars[index]
        day = days.get((car.vehicle_id, hour), -1)
        must, wanted = _wanted(plan, car, hour, day, need)
        missing = wanted - plan.before(car, hour)
        if missing <= EPSILON:
            continue
        cap = max(car.preferred[min(hour, count - 1)], wanted)
        got = plan.fill(car, every, missing, cap, WHY_NEED, hour)
        # Under the price ceiling if it can be; what it must have at the least, whatever the price.
        least = must - plan.before(car, hour)
        if missing - got > EPSILON and least > EPSILON:
            got += plan.fill(car, every, min(least, missing - got), cap, WHY_NEED, hour, dear=True)
        if missing - got > 0.05:
            short[car.vehicle_id].append(hour)

    # 2. Under the low-price limit: up to that level, at the published prices only. In steps (rule 18; 2.5.0b110):
    # each hour up to the highest level of the steps it is at or under; a forecast price never counts (the owner,
    # 28/11). With the one step it is as before.
    for car in cars:
        steps = list(car.low_steps)
        if car.low_price is not None and car.low_level is not None:
            steps.insert(0, (car.low_price, car.low_level))
        if not steps:
            continue
        under: dict[int, float] = {}
        for h in every:
            price = hours[h].price
            if hours[h].kind != "known" or price is None:
                continue
            levels = [level for limit_price, level in steps if price <= limit_price + EPSILON]
            if levels:
                under[h] = max(levels)
        for hour in sorted(under, key=lambda h: (hours[h].cost, h)):
            room = plan.room(car, hour, under[hour], plan.context(car), low=True)
            if room > EPSILON:
                plan.add(car, hour, room, WHY_LOW, under[hour], low=True)

    # 3. A full charge when one is due: before the departure whose stay does it cheapest.
    full_at: dict[str, int | None] = {car.vehicle_id: None for car in cars}
    for car in cars:
        if car.full_level is None or car.full_due is None:
            continue
        best = None
        for hour, _day, _need in plan.leaves[car.vehicle_id]:
            if hour < car.full_due:
                continue
            stay = plan.stay(car, hour)
            missing = car.full_level - plan.before(car, hour)
            if not stay:
                continue
            slots = max(1, int(missing / max(car.power, 0.1)) + 1)
            prices = sorted(hours[h].cost for h in stay if plan.holder[h] in (None, car.vehicle_id))
            if len(prices) * car.power < missing:
                continue
            cost = sum(prices[:slots]) / slots
            if best is None or cost < best[0] - EPSILON:
                best = (cost, hour, stay, missing)
        if best is not None:
            _cost, hour, stay, missing = best
            if missing > EPSILON:
                plan.fill(car, stay, missing, car.full_level, WHY_FULL, hour, displace=True)
            full_at[car.vehicle_id] = hour

    # 4. The rest: every stay to the preferred level, or the week's cheapest hours when worth a charge.
    for car in cars:
        if car.fill or always:
            for hour, _day, _need in plan.leaves[car.vehicle_id]:
                stay = plan.stay(car, hour)
                cap = car.preferred[max(0, hour - 1)]
                missing = cap - plan.before(car, hour)
                if stay and missing > EPSILON:
                    plan.fill(car, stay, missing, cap, WHY_FILL, hour, displace=True)
            continue
        home = sorted(hours[h].cost for h in every if car.home[h] and hours[h].price is not None)
        if len(home) < 8:
            continue
        limit = home[int(len(home) * CHEAP_SHARE)]
        least = max(CHEAP_MIN_KWH, CHEAP_MIN_SHARE * car.capacity)
        cheap = sorted(
            (h for h in every if car.home[h] and hours[h].cost <= limit + EPSILON), key=lambda h: (hours[h].cost, -h)
        )
        # A run of cheap hours is one charge: only worth it when it adds enough together.
        ctx = plan.context(car)
        gain = {h: plan.room(car, h, car.preferred[h], ctx) for h in cheap}
        if sum(gain.values()) < least:
            continue
        for hour in cheap:
            give = plan.room(car, hour, car.preferred[hour], plan.context(car))
            if give > EPSILON:
                plan.add(car, hour, give, WHY_CHEAP, car.preferred[hour])
        # Small leftovers alone are not a charge: a stay that only gets a little of it gets none.
        for stay in stays(car.home):
            extra = [h for h in stay if plan.why[car.vehicle_id][h] == WHY_CHEAP]
            if extra and sum(plan.charge[car.vehicle_id][h] for h in extra) < least:
                for h in extra:
                    plan.charge[car.vehicle_id][h] = 0.0
                    plan.why[car.vehicle_id][h] = None
                    if plan.holder[h] == car.vehicle_id:
                        plan.holder[h] = None

    out = {}
    for car in cars:
        typical = plan.level(car)
        hard_used = [0.0] * count
        for hour, _day, need in plan.leaves[car.vehicle_id]:
            hard_used[hour] += need
        soc, hard = car.soc, []
        for hour in range(count):
            soc = min(car.capacity, max(0.0, soc - hard_used[hour] + plan.charge[car.vehicle_id][hour]))
            hard.append(soc)
        out[car.vehicle_id] = CarWeek(
            vehicle_id=car.vehicle_id,
            charge=[round(v, 3) for v in plan.charge[car.vehicle_id]],
            why=plan.why[car.vehicle_id],
            soc_hard=[round(v, 3) for v in hard],
            soc_typical=[round(max(0.0, v), 3) for v in typical],
            leaves=plan.leaves[car.vehicle_id],
            short=short[car.vehicle_id],
            full_at=full_at[car.vehicle_id],
            taken=[
                (plan.holder[h] is not None and plan.holder[h] != car.vehicle_id) or plan.taken(car, h)
                for h in range(count)
            ],
        )
    if keep or free:
        # A night given by need to a car that charges nothing in it serves nobody: the other car may have it.
        unused = {
            key for key in needed if sum(plan.charge[plan.owner[key]][hour] for hour in plan.stretch[key]) <= EPSILON
        }
        if unused:
            return plan_week(
                cars, hours, day_of, always=always, window=window, holder=holder, owners=owners, free=free | unused
            )  # the cars are already planned around the cable (keep is not passed again)
    return out


def spans(hours: Sequence[Hour], flags: Sequence[bool]) -> list[list[str]]:
    """The runs of flagged hours, as [start, end] in ISO, in order."""
    out: list[list[str]] = []
    run: int | None = None
    for index in range(len(flags) + 1):
        on = index < len(flags) and flags[index]
        if on and run is None:
            run = index
        elif not on and run is not None:
            end = hours[index].start if index < len(hours) else hours[-1].start + timedelta(hours=1)
            out.append([hours[run].start.isoformat(), end.isoformat()])
            run = None
    return out


def stretches(hours: Sequence[Hour], window: tuple[int, int] | None) -> list[int | None] | None:
    """For each hour, the night (or other stretch) of hours the cable is not moved in that it belongs to.

    ``window``: from and to (hours of the day); a stretch over midnight belongs to the evening it starts.
    """
    if window is None:
        return None
    start, end = window
    out: list[int | None] = []
    for hour in hours:
        hod = hour.start.hour
        day = hour.start.date().toordinal()
        if start < end:
            out.append(day if start <= hod < end else None)
        elif hod >= start:
            out.append(day)
        elif hod < end:
            out.append(day - 1)
        else:
            out.append(None)
    return out


def stays(home: Sequence[bool]) -> list[list[int]]:
    """The runs of hours at home."""
    out: list[list[int]] = []
    for hour, here in enumerate(home):
        if not here:
            continue
        if out and out[-1][-1] == hour - 1:
            out[-1].append(hour)
        else:
            out.append([hour])
    return out


def runs(week: CarWeek) -> list[tuple[int, int]]:
    """The charges as runs of hours (start, end), a gap of an hour or less joined."""
    out: list[tuple[int, int]] = []
    for hour, kwh in enumerate(week.charge):
        if kwh <= EPSILON:
            continue
        if out and hour - out[-1][1] <= 1:
            out[-1] = (out[-1][0], hour + 1)
        else:
            out.append((hour, hour + 1))
    return out


def stay_end(home: Sequence[bool], hour: int = 0) -> int | None:
    """The hour the car next leaves, from ``hour`` on (None: home to the end of the week)."""
    for later in range(hour + 1, len(home)):
        if home[later - 1] and not home[later]:
            return later
    return None


def summary(week: CarWeek, car: WeekCar, hours: Sequence[Hour]) -> dict[str, Any]:
    """What the screens show of a car's week, in plain values."""
    charges: list[dict[str, Any]] = []
    for start, end in runs(week):
        kwh = sum(week.charge[start:end])
        cost = sum(week.charge[h] * (hours[h].price or 0.0) for h in range(start, end))
        whys = [week.why[h] for h in range(start, end) if week.why[h]]
        main = next((why for why in ORDER if why in whys), WHY_NEED)
        charges.append(
            {
                "start": hours[start].start.isoformat(),
                "end": (hours[end - 1].start + timedelta(hours=1)).isoformat(),
                "from": start,
                "to": end,
                "kwh": round(kwh, 1),
                "cost": round(cost, 2),
                "price": round(cost / kwh, 3) if kwh > EPSILON else None,
                "why": main,
                "level": round(week.soc_typical[end - 1] / car.capacity * 100, 1) if car.capacity else None,
                "guess": any(hours[h].kind != "known" for h in range(start, end)),
            }
        )
    return {
        "charges": charges,
        "kwh": [round(v, 2) for v in week.charge],
        "why": week.why,
        "hard": [round(v / car.capacity * 100, 1) for v in week.soc_hard] if car.capacity else [],
        "typical": [round(v / car.capacity * 100, 1) for v in week.soc_typical] if car.capacity else [],
        "home": [bool(v) for v in car.home],
        # ``level``: what the car has when it leaves then, before the day's driving (2.5.0b103).
        "leaves": [
            {
                "hour": h,
                "day": d,
                "need": round(n, 1),
                "level": round(week.soc_typical[h - 1] / car.capacity * 100, 1) if car.capacity and h > 0 else None,
                # Not a departure: a day it is home all day takes its driving at the day's end (2.5.0b104).
                "end_of_day": not (car.gone[h] if car.gone is not None else not car.home[h]),
            }
            for h, d, n in week.leaves
        ],
        "short": week.short,
        "full_at": week.full_at,
        "cost": round(sum(c["cost"] for c in charges), 2),
    }


def replay(
    cars: Sequence[dict[str, Any]],
    prices: dict[str, Sequence[float | None]],
    first: datetime,
    days: int,
    style: dict[str, Any],
    *,
    horizon: int = 48,
    window: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """The week plan played over days gone by: each noon a plan for the next two days, the first day of it done.

    ``cars``: each with its ``id``, ``capacity``, ``power``, ``minimum`` and ``target`` (kWh), what each day
    took (``used``: {iso day: kWh}), what each weekday takes on a hard and a typical day (``hard``,
    ``typical``: 7 values, Monday first) and when it is home (``home``: 7 by 24). What each day really took
    is driven; a day the battery did not have that (and a full battery would have) is a short day.
    """
    soc = {car["id"]: car["target"] for car in cars}
    charged: list[tuple[str, str]] = []
    short: list[tuple[str, str]] = []
    morning: list[float] = []
    for offset in range(days):
        start = first + timedelta(days=offset)
        hours, day_of = [], []
        for index in range(horizon):
            moment = start + timedelta(hours=index)
            row = prices.get(moment.date().isoformat()) or []
            price = row[moment.hour] if moment.hour < len(row) else None
            hours.append(Hour(moment, price, "known" if price is not None else "none"))
            day_of.append((moment.date() - start.date()).days)
        week_cars = []
        for car in cars:
            hard = [car["hard"][(start + timedelta(days=n)).weekday()] for n in range(4)]
            typical = [car["typical"][(start + timedelta(days=n)).weekday()] for n in range(4)]
            week_cars.append(
                WeekCar(
                    vehicle_id=car["id"],
                    capacity=car["capacity"],
                    soc=soc[car["id"]],
                    power=car["power"],
                    minimum=car["minimum"],
                    preferred=[car["target"]] * horizon,
                    hard=hard,
                    typical=typical,
                    reserve=style["reserve"] * car["capacity"],
                    home=[bool(car["home"][h.start.weekday()][h.start.hour]) for h in hours],
                    fill=bool(style.get("every")),
                )
            )
        plan = plan_week(week_cars, hours, day_of, always=bool(style.get("every")), window=stretches(hours, window))
        for car, week_car in zip(cars, week_cars, strict=True):
            week = plan[car["id"]]
            level = soc[car["id"]]
            leaves = {hour: day for hour, day, _need in week.leaves if hour < 24}
            done = False
            for hour in range(24):
                if hour in leaves:
                    day = (start + timedelta(days=leaves[hour])).date().isoformat()
                    took = float(car["used"].get(day) or 0.0)
                    morning.append(level / car["capacity"] * 100 if car["capacity"] else 0.0)
                    if took > level - 0.05 * car["capacity"] and took <= car["target"] - 0.05 * car["capacity"]:
                        short.append((day, car["id"]))
                    level = max(0.0, level - took)
                if week.charge[hour] > EPSILON:
                    level = min(week_car.capacity, level + week.charge[hour])
                    if not done:
                        charged.append((start.date().isoformat(), car["id"]))
                        done = True
            soc[car["id"]] = level
    weeks = max(days / 7, 1e-9)
    return {
        "per_week": round(len(charged) / weeks, 2),
        "per": {car["id"]: round(sum(1 for _, vid in charged if vid == car["id"]) / weeks, 2) for car in cars},
        "short": len(short),
        "short_days": short,
        "charged": charged,
        "morning": round(sum(morning) / len(morning), 1) if morning else 0.0,
        "days": days,
    }
