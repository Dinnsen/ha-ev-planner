"""Nights where the car charges faster or slower than EV Planner planned (GitHub #55, #56).

A grid: the car's real speed against the planned (0.8, 1.0, 1.25, 1.4), how often the car reports its level,
the night's prices, and the plan's kind (cheapest quarters, one period, finish in one go). Two cars: one like
#56 (52 kWh, 11 kW, 22 -> 90 %), and a plug-in hybrid like #55 (8 kWh, 3.6 kW, 4 -> 100 %, a level every 6 min).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
import random

from .model import CarSpec, Night
from .nights import SHAPE, at, day_prices

QUARTER = timedelta(minutes=15)
RATIOS = (0.8, 1.0, 1.25, 1.4)
MODES = {
    "split": {},
    "one-period": {"continuous": True},
    "one-go": {"join_period": True, "join_within": 0.05},
}


def _shapes(day: date) -> dict[str, object]:
    rng = random.Random(56)
    noise = {index: rng.uniform(-0.3, 0.3) for index in range(48 * 4)}

    def hours(local: datetime) -> float:
        # Hours from 18:00 on the first day.
        base = datetime(day.year, day.month, day.day, 18, tzinfo=local.tzinfo)
        return (local - base).total_seconds() / 3600

    def falling(local: datetime) -> float:
        # Each quarter a little cheaper towards 05:00 (#56: the next quarter is always a bit cheaper).
        h = hours(local)
        return 2.6 - 0.09 * h if 0 <= h <= 11 else SHAPE[local.hour]

    def rising(local: datetime) -> float:
        h = hours(local)
        return 1.6 + 0.09 * h if 0 <= h <= 11 else SHAPE[local.hour]

    def valley(local: datetime) -> float:
        return SHAPE[local.hour] + 0.02 * (local.minute // 15)

    def flat(local: datetime) -> float:
        h = hours(local)
        index = int(h * 4) % 7
        return 2.0 + (0.004 * index if 0 <= h <= 13 else 0.5)

    def noisy(local: datetime) -> float:
        index = int(hours(local) * 4) % len(noise)
        return max(0.1, SHAPE[local.hour] + noise[index])

    return {"falling": falling, "rising": rising, "valley": valley, "flat": flat, "random": noisy}


def running_nights() -> list[Night]:
    day = date(2026, 12, 7)  # a Monday
    nights: list[Night] = []
    for shape, price in _shapes(day).items():
        prices = day_prices(day, 2, step=QUARTER, price=price)  # type: ignore[arg-type]
        for mode, settings in MODES.items():
            for ratio in RATIOS:
                for every in (1, 10):
                    car = CarSpec(
                        capacity=52,
                        power=11.0,
                        soc=22,
                        limit=90,
                        plug_in=at(day, "22:00"),
                        unplug=at(day + timedelta(days=1), "07:30"),
                        soc_every=every,
                        planned_power=round(11.0 / ratio, 2),
                    )
                    nights.append(_night(f"car-{shape}-{mode}-x{ratio}-every{every}", car, prices, settings, "07:00"))
                car = CarSpec(
                    capacity=8,
                    power=3.6,
                    efficiency=0.95,
                    soc=4,
                    limit=100,
                    plug_in=at(day, "21:53"),
                    unplug=at(day + timedelta(days=1), "06:30"),
                    soc_every=6,
                    planned_power=round(3.6 / ratio, 2),
                )
                nights.append(_night(f"phev-{shape}-{mode}-x{ratio}-every6", car, prices, settings, "06:00"))
    return nights


def _night(name: str, car: CarSpec, prices: list[tuple[datetime, float]], settings: dict, ready: str) -> Night:
    assert car.plug_in is not None and car.unplug is not None
    return Night(
        name=name,
        start=car.plug_in - timedelta(minutes=30),
        end=car.unplug + timedelta(minutes=30),
        prices=prices,
        step=QUARTER,
        car=car,
        settings={"ready_by": ready, "use_ready_by": True, **settings},
        tags=["running"],
    )
