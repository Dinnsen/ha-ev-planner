"""A full system test of "Lad ved lav pris" in bands (rule 18, 2.5.2b24), before and after.

Low price: off, one step the old way (0 % = the target), the owner's three steps (2 kr. to 20 %, 1.2 kr. to 50 %,
0.75 kr. to 100 %), and steps all at or over the target. Insight off, on, or steering. One car or two (a plug-in hybrid
as the second). Charge level at plug-in 15, 41 or 70 %. Three nights of prices, one of them the owner's own 12-13
December. The plan split, or in one go.
"""

from __future__ import annotations

from datetime import date, datetime

from .nights import SHAPE
from .supply_nights import SupplyCar, SupplyNight

# 12 December 2026 from noon and 13 December to noon, by the hour (kr/kWh with tariffs, the owner's price sensor).
EVENING = [2.046, 2.021, 2.104, 2.193, 2.267, 2.592, 2.584, 2.469, 2.344, 1.962, 1.958, 1.861]
MORNING = [1.716, 1.588, 1.424, 1.291, 1.179, 1.21, 1.329, 1.365, 1.636, 1.871, 1.875, 1.895]

LOW = {
    "none": {"low_price_charging": False},
    "one": {"low_price_charging": True, "low_price_level": 2.0, "low_price_soc": 0},
    "bands": {
        "low_price_charging": True,
        "low_price_level": 2.0,
        "low_price_soc": 20,
        "low_price_steps": [[1.2, 50], [0.75, 100]],
    },
    "high": {"low_price_charging": True, "low_price_level": 1.5, "low_price_soc": 0, "low_price_steps": [[0.9, 100]]},
}
INSIGHT = ("off", "on", "steer")
CARS = (1, 2)
SOCS = (15, 41, 70)
MODES = {"split": {}, "one-go": {"join_period": True, "join_within": 0.05, "prefer_early": True, "early_within": 0.1}}


def _prices() -> dict[str, object]:
    def tonight(local: datetime) -> float:
        return EVENING[local.hour - 12] if local.hour >= 12 else MORNING[local.hour]

    def dip(local: datetime) -> float:
        # Under 2 kr. in the evening, 1.1 kr. after midnight, 0.7 kr. at dawn.
        hour = local.hour
        if 19 <= hour <= 23:
            return 1.9
        if 0 <= hour < 4:
            return 1.1
        if 4 <= hour < 6:
            return 0.7
        return SHAPE[hour]

    def valley(local: datetime) -> float:
        return round(SHAPE[local.hour] * 0.85, 3)

    return {"tonight": tonight, "dip": dip, "valley": valley}


def lowprice_nights() -> list[SupplyNight]:
    day = date(2026, 12, 7)
    prices = _prices()
    nights: list[SupplyNight] = []
    for low, low_settings in LOW.items():
        for insight in INSIGHT:
            for count in CARS:
                for soc in SOCS:
                    for mode, mode_settings in MODES.items():
                        for shape, price in prices.items():
                            settings = {**mode_settings, **low_settings}
                            cars = [
                                SupplyCar(
                                    "a", soc, 100, capacity=75, max_amps=16, settings=dict(settings), soc_every=5
                                )
                            ]
                            if count == 2:
                                cars.append(
                                    SupplyCar(
                                        "b",
                                        30,
                                        100,
                                        capacity=8,
                                        max_amps=16,
                                        phases=1,
                                        phase=0,
                                        efficiency=0.95,
                                        settings=dict(settings),
                                        soc_every=5,
                                    )
                                )
                            nights.append(
                                SupplyNight(
                                    f"{low}-{insight}-{count}car-{soc}-{mode}-{shape}",
                                    day,
                                    cars,
                                    fuse=35,
                                    limit=0,
                                    house=lambda local: 0.0,
                                    equalizer=False,
                                    plug_in="17:30",
                                    ready_by="07:00",
                                    price=price,  # type: ignore[arg-type]
                                    insight=insight,
                                    tags=["lowprice"],
                                )
                            )
    return nights
