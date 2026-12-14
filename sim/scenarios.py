"""Scenarios for 2.5.2b29-b33, before and after: warmth from the charger, "away" for a moment, two cars taking turns.

Preheat: the owner's Tesla 12/12 (a trip's 67 % under the car's own 100 %, the climate at 06.50-07.20), with
"Varme fra laderen" off, on, and on with "Må lade imens"; and a car whose own limit is its target (keep-on ground).
Flicker: "at home" falls off for 7 seconds seven times in the night while the car is plugged in.
"""

from __future__ import annotations

from datetime import date

from .running_supply import MODES, _prices
from .supply_nights import SupplyCar, SupplyNight

PRICES = ("falling", "valley", "random")
WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
FLICKER = ["22:05", "23:10", "00:15", "01:20", "02:25", "03:30", "04:35"]


def scenario_nights() -> list[SupplyNight]:
    day = date(2026, 12, 7)
    prices = _prices()
    nights: list[SupplyNight] = []
    for supply in ("none", "limit"):
        for shape in PRICES:
            for preheat, extra in (("off", {"preheat_grid": False}), ("on", {"preheat_grid": True}), ("charge", {"preheat_grid": True, "preheat_charge": True})):
                for kind in ("under-limit", "at-limit"):
                    car = SupplyCar(
                        "a",
                        40,
                        100 if kind == "under-limit" else 67,
                        capacity=60,
                        max_amps=16,
                        # The week plan's 67 % under the car's own 100 % (the owner, 12/12).
                        settings={**extra, **({"day_targets": dict.fromkeys(WEEK, 67)} if kind == "under-limit" else {})},
                        climate=("06:50", "07:20"),
                    )
                    nights.append(
                        SupplyNight(
                            f"preheat-{supply}-{kind}-{preheat}-{shape}",
                            day,
                            [car],
                            fuse=25,
                            limit=0 if supply == "none" else 25,
                            house=lambda local: 0.0,
                            equalizer=False,
                            plug_in="21:30",
                            ready_by="07:30",
                            price=prices[shape],  # type: ignore[arg-type]
                            tags=["scenario"],
                        )
                    )
        for count in (1, 2):
            for mode, settings in MODES.items():
                for shape in PRICES:
                    cars = [
                        SupplyCar("a", 22, 90, capacity=52, max_amps=16, settings=dict(settings), home_flicker=FLICKER)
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
                                efficiency=0.95,
                                settings={**settings, "phases": "1"},
                                home_flicker=FLICKER,
                            )
                        )
                    nights.append(
                        SupplyNight(
                            f"flicker-{supply}-{count}car-{mode}-{shape}",
                            day,
                            cars,
                            fuse=25,
                            limit=0 if supply == "none" else 25,
                            house=lambda local: 0.0,
                            equalizer=False,
                            plug_in="21:30",
                            ready_by="07:00",
                            price=prices[shape],  # type: ignore[arg-type]
                            tags=["scenario"],
                        )
                    )
    return nights
