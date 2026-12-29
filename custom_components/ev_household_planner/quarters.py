"""The week plan's charges for a car's stay, laid out in quarters: the car's plan when Insight steers (2.5.0b92).

The week plan is the one planner (PLANREGLER.md, rule 1). It says how much the car charges in each hour of its stay,
with the car's own learned speed and buffer. Here those hours become the periods the charger is on: each hour's charge
takes the time the car needs for it at the level it is at, rounded up to whole quarters, from the start of the hour.
Nothing is chosen again. With "Sammenhængende" (one period) the same time is laid as one period, at the cheapest place
in the stay. Nothing here reads Home Assistant.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from math import ceil

QUARTER = timedelta(minutes=15)
HOUR = timedelta(hours=1)
EPSILON = 1e-6


@dataclass
class Layout:
    """The periods, and what they give and cost."""

    segments: list[tuple[datetime, datetime]] = field(default_factory=list)
    grid_kwh: float = 0.0
    battery_kwh: float = 0.0
    cost: float = 0.0

    @property
    def minutes(self) -> int:
        return round(sum((end - start).total_seconds() for start, end in self.segments) / 60)


def _quarters(hours: float) -> timedelta:
    """A length rounded up to whole quarters."""
    return QUARTER * max(0, ceil(hours * 4 - EPSILON))


def _minutes(hours: float) -> timedelta:
    """A length rounded up to whole minutes."""
    return timedelta(minutes=max(0, ceil(hours * 60 - EPSILON)))


def _merge(segments: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    out: list[tuple[datetime, datetime]] = []
    for start, end in sorted(segments):
        if end <= start:
            continue
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def _cost(start: datetime, end: datetime, power: float, price_at: Callable[[datetime], float | None]) -> float | None:
    """What the charger takes from ``start`` to ``end`` costs, hour by hour (None: a price is missing)."""
    total, moment = 0.0, start
    while moment < end:
        nxt = min(end, moment.replace(minute=0, second=0, microsecond=0) + HOUR)
        price = price_at(moment)
        if price is None:
            return None
        total += price * power * (nxt - moment).total_seconds() / 3600
        moment = nxt
    return total


def lay_out(
    parts: Sequence[tuple[datetime, float]],
    now: datetime,
    *,
    soc: float,
    power: float,
    rate: Callable[[float], float],
    price_at: Callable[[datetime], float | None],
    continuous: bool = False,
    latest: datetime | None = None,
    avoid: Sequence[tuple[datetime, datetime]] = (),
    running: bool = False,
    power_at: Callable[[datetime], float] | None = None,
) -> Layout:
    """Lay out ``parts`` ((hour's start, kWh into the battery)) from ``now``; ``soc`` is the battery now (kWh).

    ``rate``: what an hour puts in the battery at a level (kWh), as the week plan had it; ``power``: what the charger
    takes from the grid (kW). ``continuous``: as one period, not after ``latest`` and clear of ``avoid``.

    The hour under way is laid from now: what it still has to charge ends when it is charged (``remaining`` takes
    what was charged since the plan was made from the first hours). ``running``: the car charges now. A period of
    less than a quarter at the end of an hour is not started for its own sake (2.5.0b96).

    ``power_at``: what the car can take from the grid in the hour from a start (kW; its share of a supply limit, rule 0's
    supply paragraph): each hour's part is laid out at that, and costs that. Left out, every hour at ``power``.
    """
    begin = now.replace(second=0, microsecond=0)
    out = Layout()
    level = soc
    pieces: list[tuple[datetime, datetime]] = []
    energy: list[float] = []
    tail = False
    for start, kwh in sorted(parts):
        if kwh <= EPSILON or start + HOUR <= begin:
            continue
        first = max(start, begin)
        room = start + HOUR - first
        speed = max(rate(level), 0.1)
        if power_at is not None and power > 0:
            speed = max(speed * min(1.0, max(0.0, power_at(start)) / power), 0.1)
        # The hour under way to the minute: in whole quarters it would move on with the clock (2.5.0b94).
        length = min(_minutes(kwh / speed) if first > start else _quarters(kwh / speed), room)
        if length <= timedelta(0):
            continue
        if not pieces:
            tail = first > start and room < QUARTER
        pieces.append((first, first + length))
        energy.append(kwh)
        level += kwh
    if pieces and not running and tail and not (len(pieces) > 1 and pieces[1][0] == pieces[0][1]):
        # Three minutes at the end of an hour, with nothing after them: a start and a stop for nothing.
        pieces, energy = pieces[1:], energy[1:]
    out.battery_kwh = sum(energy)
    if continuous and pieces:
        whole = sum((end - start for start, end in pieces), timedelta(0))
        one = _one_period(whole, begin, latest or max(end for _s, end in pieces), power, price_at, avoid)
        if one is not None:
            pieces = [one]
    out.segments = _merge(pieces)
    if power_at is not None and not continuous:
        # Each piece at its own hour's power.
        for start, end in pieces:
            at = min(power, max(0.0, power_at(start.replace(minute=0, second=0, microsecond=0))))
            out.grid_kwh += at * (end - start).total_seconds() / 3600
            out.cost += _cost(start, end, at, price_at) or 0.0
    else:
        for start, end in out.segments:
            out.grid_kwh += power * (end - start).total_seconds() / 3600
            out.cost += _cost(start, end, power, price_at) or 0.0
    out.grid_kwh, out.battery_kwh, out.cost = round(out.grid_kwh, 3), round(out.battery_kwh, 3), round(out.cost, 2)
    return out


def remaining(parts: Sequence[tuple[datetime, float]], want: float, now: datetime) -> list[tuple[datetime, float]]:
    """The hours still to charge, when the stay still needs ``want`` kWh into the battery.

    What was charged since the plan was made is taken from the first hours, the hour under way among them: the
    hours to come keep theirs. (2.5.0b94 cut the last hours and laid the rest from the hour's start: a charge
    under way ended before its target. 2.5.0b96.)
    """
    done = max(0.0, sum(kwh for _start, kwh in parts) - max(want, 0.0))
    out: list[tuple[datetime, float]] = []
    for start, kwh in sorted(parts):
        used = min(kwh, done)
        done -= used
        if start + HOUR <= now or kwh - used <= EPSILON:
            continue
        out.append((start, kwh - used))
    return out


def driven(parts: Sequence[tuple[datetime, float]], gain: float) -> float:
    """What the stay's hours charge for driving the week plan counts on within the stay (kWh).

    ``gain``: from the battery when the plan was made to the stay's target (kWh). A stay over several days has the
    days' driving in it, so its hours hold more than that: the rest is not "charged already", and is not taken from
    the first hours. (27/11: the Tesla's cheap hour on Saturday noon and a quarter of its evening were left out of
    the car's plan, while every screen had them in the week plan. 2.5.0b102.)
    """
    return max(0.0, sum(kwh for _start, kwh in parts) - max(gain, 0.0))


def _one_period(
    length: timedelta,
    begin: datetime,
    latest: datetime,
    power: float,
    price_at: Callable[[datetime], float | None],
    avoid: Sequence[tuple[datetime, datetime]],
) -> tuple[datetime, datetime] | None:
    """The cheapest single period of ``length`` from ``begin`` to ``latest``, clear of ``avoid`` (None: none fits)."""
    starts = [begin]
    aligned = begin.replace(minute=begin.minute - begin.minute % 15) + QUARTER
    while aligned + length <= latest:
        starts.append(aligned)
        aligned += QUARTER
    best: tuple[float, datetime] | None = None
    for start in starts:
        end = start + length
        if end > latest or any(start < b and a < end for a, b in avoid):
            continue
        cost = _cost(start, end, power, price_at)
        if cost is None:
            continue
        if best is None or cost < best[0] - EPSILON:
            best = (cost, start)
    return (best[1], best[1] + length) if best is not None else None
