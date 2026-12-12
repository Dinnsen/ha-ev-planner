"""A full system test of a change: every combination of what a household can have, before and after.

Supply: none, a limit EV Planner plans under, or a limit with the guard (and a house that draws in bursts).
Cars: one (52 kWh, three phases) or two (with a plug-in hybrid on one phase, both behind the same fuse).
Insight: off, on (it learns and shows), or its week plan steers. A charger that is only switched, or one whose
current EV Planner sets. The car charging as fast as planned, faster (1.4x) or slower (0.8x). The plan's kind and
three nights of prices.
"""

from __future__ import annotations

from datetime import date

from .running_supply import MODES, _prices
from .supply_nights import SupplyCar, SupplyNight, _spiky_evening

SUPPLY = ("none", "limit", "guard")
CARS = (1, 2)
INSIGHT = ("off", "on", "steer")
CURRENT = ("switch", "current")
RATIOS = (1.0, 1.4, 0.8)
PRICES = ("falling", "valley", "random")


def system_nights() -> list[SupplyNight]:
    day = date(2026, 12, 7)
    prices = _prices()
    nights: list[SupplyNight] = []
    for supply in SUPPLY:
        for count in CARS:
            for insight in INSIGHT:
                for current in CURRENT if supply != "none" else ("switch",):
                    for mode, settings in MODES.items():
                        for ratio in RATIOS:
                            for shape in PRICES:
                                adjustable = current == "current"
                                cars = [
                                    SupplyCar(
                                        "a",
                                        22,
                                        90,
                                        capacity=52,
                                        max_amps=16,
                                        adjustable=adjustable,
                                        settings=dict(settings),
                                        planned_capacity=round(52 * ratio, 2),
                                        soc_every=10,
                                    )
                                ]
                                if count == 2:
                                    cars.append(
                                        SupplyCar(
                                            "b",
                                            10,
                                            100,
                                            capacity=8,
                                            max_amps=16,
                                            phases=1,
                                            phase=0,
                                            efficiency=0.95,
                                            adjustable=adjustable,
                                            settings={**settings, "phases": "1"},
                                            planned_capacity=round(8 * ratio, 2),
                                            soc_every=6,
                                        )
                                    )
                                nights.append(
                                    SupplyNight(
                                        f"{supply}-{count}car-{insight}-{current}-{mode}-x{ratio}-{shape}",
                                        day,
                                        cars,
                                        fuse=25,
                                        limit=0 if supply == "none" else 25,
                                        house=_spiky_evening(4) if supply == "guard" else (lambda local: 0.0),
                                        equalizer=False,
                                        guard=supply == "guard",
                                        plug_in="21:30",
                                        ready_by="07:00",
                                        price=prices[shape],  # type: ignore[arg-type]
                                        insight=insight,
                                        tags=["system"],
                                    )
                                )
    return nights
