"""Cars behind a supply limit in the week plan: what each car can charge at in each hour (rule 0's supply paragraph).

Pure Python, no Home Assistant. Insight's week plan is made for each charger on its own; behind a supply limit each
car is planned at its share of the room there is in each hour (the limit, less the margin, the house and a guest):

1. First every car at home counts: the shares then never add up to more than the room.
2. Then only the cars the plan charges in that hour, so a car that is away or has nothing to do takes no share. Is
   any hour then given out more than once, it is planned again with the cars that charge in either plan, and an hour
   still given out too much keeps the first, safe share.
3. Where the room is too little for the cars to charge at once (each needs 6 A), they take turns in whole blocks: the
   car that leaves first has the first hours, the other the hours after, not a switch every hour.

The shares are in kW from the grid. What they put in the battery is the week plan's own: ``weekplan._Plan.room``
takes the car's learned rate in proportion.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from .supply import MIN_AMPS, amps_for, hour_shares, kw
from .weekplan import EPSILON, CarWeek, Hour, WeekCar

OVER = 0.05  # amps over the room that count as given out too much


@dataclass(frozen=True)
class Sharer:
    """A car on the supply: its charger (the week plan's group), the most it takes (A), its phases, and whether its
    charger's current can be set (else it takes its most or nothing)."""

    group: int
    most: float
    phases: int
    adjustable: bool = True


def caps(
    cars: Mapping[str, WeekCar],
    sharers: Mapping[str, Sharer],
    room: Sequence[float],
    charging: Mapping[str, Sequence[bool]] | None = None,
) -> dict[str, list[float]]:
    """What each car can charge at in each hour (kW): its share of ``room`` (A) with one car from each other charger
    at home then (``charging``: one that charges then)."""
    out: dict[str, list[float]] = {}
    for vid, car in cars.items():
        me = sharers[vid]
        row: list[float] = []
        for hour in range(len(room)):
            if not car.home[hour]:
                row.append(car.power)
                continue
            others: dict[int, Sharer] = {}
            for other_id, other in cars.items():
                them = sharers[other_id]
                if them.group == me.group or not other.home[hour]:
                    continue
                if charging is not None and not _charges(charging, other_id, hour):
                    continue
                seen = others.get(them.group)
                if seen is None or them.most > seen.most:
                    others[them.group] = them  # one car at a time at a charger: its most
            row.append(min(car.power, _share(room[hour], me, list(others.values()))))
        out[vid] = row
    return out


def _share(room: float, me: Sharer, others: Sequence[Sharer]) -> float:
    """The car's share of ``room`` with ``others`` (kW, on average over the hour). A charger that can only be switched
    takes its most or nothing (M1): with less room than that it gets none."""
    drawing = [me, *[other for other in others if other.adjustable or other.most <= room + EPSILON]]
    if not me.adjustable and me.most > room + EPSILON:
        return 0.0
    return hour_shares(room, [(s.most, s.phases) for s in drawing])[0]


def _charges(charging: Mapping[str, Sequence[bool]], vid: str, hour: int) -> bool:
    row = charging.get(vid) or ()
    return hour < len(row) and bool(row[hour])


def ratio(car: WeekCar, week: CarWeek, hour: int) -> float:
    """What the car puts in the battery for each kWh from the grid in ``hour``, as the week plan counts it."""
    if car.rate is None or car.power <= 0:
        return 1.0
    level = car.soc if hour == 0 else week.soc_typical[hour - 1]
    return max(0.05, min(1.0, car.rate(level) / car.power))


def drawn(car: WeekCar, week: CarWeek, hour: Hour, index: int) -> float:
    """The car's draw from the grid in hour ``index`` on average (kW)."""
    kwh = week.charge[index]
    if kwh <= EPSILON:
        return 0.0
    return kwh / max(hour.share, EPSILON) / ratio(car, week, index)


def overcommitted(
    cars: Mapping[str, WeekCar],
    sharers: Mapping[str, Sharer],
    weeks: Mapping[str, CarWeek],
    room: Sequence[float],
    hours: Sequence[Hour],
) -> set[int]:
    """The hours the cars' plans together take more than the room."""
    out = set()
    for index, hour in enumerate(hours):
        amps = sum(
            amps_for(drawn(car, weeks[vid], hour, index), sharers[vid].phases)
            for vid, car in cars.items()
            if vid in weeks
        )
        if amps > room[index] + OVER:
            out.add(index)
    return out


def turns(
    cars: Mapping[str, WeekCar],
    sharers: Mapping[str, Sharer],
    weeks: Mapping[str, CarWeek],
    room: Sequence[float],
    given: Mapping[str, Sequence[float]],
) -> dict[str, list[float]] | None:
    """Where the room is too little for the cars that charge to charge at once, the hours in whole blocks, one car at
    a time: the car that leaves first the first hours (S4: not a switch at every hour). None: no such hours."""
    count = len(room)

    def charging(hour: int) -> list[str]:
        return [vid for vid in cars if vid in weeks and weeks[vid].charge[hour] > EPSILON]

    def tight(hour: int) -> bool:
        vids = charging(hour)
        groups = {sharers[vid].group for vid in vids}
        need = sum(MIN_AMPS if sharers[vid].adjustable else sharers[vid].most for vid in vids)
        return len(groups) > 1 and need > room[hour] + EPSILON

    runs: list[list[int]] = []
    for hour in range(count):
        if tight(hour):
            if runs and runs[-1][-1] == hour - 1:
                runs[-1].append(hour)
            else:
                runs.append([hour])
    if not runs:
        return None
    out = {vid: list(row) for vid, row in given.items()}
    for run in runs:
        vids = sorted(
            {vid for hour in run for vid in charging(hour)}, key=lambda vid: (_leaves(cars[vid], run[-1]), vid)
        )
        energy = {vid: sum(weeks[vid].charge[hour] for hour in run) for vid in vids}
        total = sum(energy.values()) or 1.0
        free = list(run)
        for position, vid in enumerate(vids):
            car, me = cars[vid], sharers[vid]
            # Its part of the run's hours, as its part of what the run charges: each car about what it had.
            count = (
                len(free)
                if position == len(vids) - 1
                else min(len(free), max(1, round(energy[vid] / total * len(run))))
            )
            mine, free = free[:count], free[count:]
            for hour in run:
                out[vid][hour] = min(car.power, kw(min(room[hour], me.most), me.phases)) if hour in mine else 0.0
    return out


def _leaves(car: WeekCar, after: int) -> int:
    """The hour the car leaves after hour ``after`` (the end of the week when it does not)."""
    return next((hour for hour in range(after + 1, len(car.home)) if not car.home[hour]), len(car.home))


def plan_shared(
    groups: Sequence[Sequence[WeekCar]],
    sharers: Mapping[str, Sharer],
    room: Sequence[float],
    hours: Sequence[Hour],
    plan: Callable[[int, list[WeekCar]], Mapping[str, CarWeek]],
) -> tuple[dict[str, CarWeek], dict[str, list[float]]]:
    """The week plans of the chargers behind one supply limit, each car at its share (see the module), and the shares
    (kW each hour) the plans were made with. ``plan(index, cars)`` plans the cars of charger ``index``."""
    cars = {car.vehicle_id: car for group in groups for car in group}

    def made(given: Mapping[str, Sequence[float]]) -> dict[str, CarWeek]:
        weeks: dict[str, CarWeek] = {}
        for index, group in enumerate(groups):
            weeks.update(plan(index, [replace(car, supply=list(given[car.vehicle_id])) for car in group]))
        return weeks

    def ok(weeks: Mapping[str, CarWeek]) -> bool:
        return not overcommitted(cars, sharers, weeks, room, hours)

    safe = caps(cars, sharers, room)
    weeks = made(safe)
    best = (weeks, safe)
    if len(groups) < 2:
        return best
    charging = {vid: [kwh > EPSILON for kwh in week.charge] for vid, week in weeks.items()}

    for _round in range(3):
        given = caps(cars, sharers, room, charging)
        tried = made(given)
        bad = overcommitted(cars, sharers, tried, room, hours)
        if not bad:
            best = (tried, given)
            break
        # Given out too much (S3): the cars that charge in either plan count; at the last, those hours are safe.
        charging = {
            vid: [a or kwh > EPSILON for a, kwh in zip(charging[vid], tried[vid].charge, strict=True)]
            for vid in charging
        }
        if _round == 2:
            mixed = {vid: [safe[vid][h] if h in bad else row[h] for h in range(len(row))] for vid, row in given.items()}
            tried = made(mixed)
            if ok(tried):
                best = (tried, mixed)

    blocks = turns(cars, sharers, best[0], room, best[1])
    if blocks is not None:
        tried = made(blocks)
        if ok(tried):
            best = (tried, blocks)
    return best
