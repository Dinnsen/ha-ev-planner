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
    made: datetime | None = None,
) -> Layout:
    """Lay out ``parts`` ((hour's start, kWh into the battery)) from ``now``; ``soc`` is the battery now (kWh).

    ``rate``: what an hour puts in the battery at a level (kWh), as the week plan had it; ``power``: what the charger
    takes from the grid (kW). ``continuous``: as one period, not after ``latest`` and clear of ``avoid``.
    """
    begin = now.replace(second=0, microsecond=0)
    out = Layout()
    level = soc
    pieces: list[tuple[datetime, datetime]] = []
    for start, kwh in sorted(parts):
        if kwh <= EPSILON or start + HOUR <= begin:
            continue
        # The hour under way begins when the week plan was made (``made``), not at each new minute: a part of an
        # hour ends when it is charged, it does not move on with the clock (2.5.0b94).
        first = (
            max(start, made.replace(second=0, microsecond=0))
            if made is not None and made < begin
            else max(start, begin)
        )
        room = start + HOUR - first
        speed = max(rate(level), 0.1)
        length = min(_quarters(kwh / speed), room)
        if length <= timedelta(0) or first + length <= begin:
            continue
        pieces.append((first, first + length))
        level += kwh
        out.battery_kwh += kwh
    if continuous and pieces:
        whole = sum((end - start for start, end in pieces), timedelta(0))
        one = _one_period(whole, begin, latest or max(end for _s, end in pieces), power, price_at, avoid)
        if one is not None:
            pieces = [one]
    out.segments = _merge(pieces)
    for start, end in out.segments:
        out.grid_kwh += power * (end - start).total_seconds() / 3600
        out.cost += _cost(start, end, power, price_at) or 0.0
    out.grid_kwh, out.battery_kwh, out.cost = round(out.grid_kwh, 3), round(out.battery_kwh, 3), round(out.cost, 2)
    return out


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
