"""#55 and #56 with the place's supply limit (a fuse EV Planner keeps the cars under) and without one.

One car at a time behind a 25 A fuse, a quiet house. The car's real speed against what EV Planner plans (it is told
a bigger or smaller battery: 0.8, 1.0, 1.25, 1.4), prices by the hour, and the plan's kind.
"""

from __future__ import annotations

from datetime import date, datetime
import random

from .nights import SHAPE
from .supply_nights import SupplyCar, SupplyNight

RATIOS = (0.8, 1.0, 1.25, 1.4)
MODES = {
    "split": {},
    "one-period": {"continuous": True},
    "one-go": {"join_period": True, "join_within": 0.05},
}


def _prices() -> dict[str, object]:
    rng = random.Random(55)
    noise = {hour: rng.uniform(-0.3, 0.3) for hour in range(24)}

    def falling(local: datetime) -> float:
        h = (local.hour - 18) % 24
        return 2.6 - 0.09 * h if h <= 11 else SHAPE[local.hour]

    def rising(local: datetime) -> float:
        h = (local.hour - 18) % 24
        return 1.6 + 0.09 * h if h <= 11 else SHAPE[local.hour]

    def valley(local: datetime) -> float:
        return SHAPE[local.hour]

    def flat(local: datetime) -> float:
        h = (local.hour - 18) % 24
        return 2.0 + 0.004 * (h % 7) if h <= 13 else 2.5

    def noisy(local: datetime) -> float:
        return max(0.1, SHAPE[local.hour] + noise[local.hour])

    return {"falling": falling, "rising": rising, "valley": valley, "flat": flat, "random": noisy}


def running_supply_nights() -> list[SupplyNight]:
    day = date(2026, 12, 7)
    nights: list[SupplyNight] = []
    for shape, price in _prices().items():
        for mode, settings in MODES.items():
            for ratio in RATIOS:
                for supply in ("sup", "nosup"):
                    cars = {
                        "phev": (
                            SupplyCar(
                                "a",
                                4,
                                100,
                                capacity=8,
                                max_amps=16,
                                phases=1,
                                phase=0,
                                efficiency=0.95,
                                settings=dict(settings),
                                planned_capacity=round(8 * ratio, 2),
                                soc_every=6,
                            ),
                            "21:53",
                            "06:00",
                            6,
                        ),
                        "car": (
                            SupplyCar(
                                "a",
                                22,
                                90,
                                capacity=52,
                                max_amps=16,
                                settings=dict(settings),
                                planned_capacity=round(52 * ratio, 2),
                                soc_every=10,
                            ),
                            "22:00",
                            "07:00",
                            10,
                        ),
                    }
                    for kind, (car, plug, ready, every) in cars.items():
                        nights.append(
                            SupplyNight(
                                f"{kind}-{shape}-{mode}-x{ratio}-every{every}-{supply}",
                                day,
                                [car],
                                fuse=25,
                                limit=25 if supply == "sup" else 0,
                                house=lambda local: 0.0,
                                equalizer=False,
                                guard=supply == "sup",
                                plug_in=plug,
                                ready_by=ready,
                                price=price,  # type: ignore[arg-type]
                                tags=["running"],
                            )
                        )
    return nights
