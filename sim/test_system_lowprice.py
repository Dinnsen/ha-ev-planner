"""The nights of system_lowprice.py, for a report only (SIM_LOWPRICE=1)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest

from .supply_nights import run_supply_night
from .system_lowprice import lowprice_nights

NIGHTS = lowprice_nights() if os.environ.get("SIM_LOWPRICE") else []
if only := os.environ.get("SIM_LOWPRICE_ONLY"):
    NIGHTS = [night for night in NIGHTS if night.name in only.split(",")]


@pytest.mark.parametrize("night", NIGHTS, ids=[night.name for night in NIGHTS])
async def test_lowprice_night(hass: HomeAssistant, freezer: FrozenDateTimeFactory, night) -> None:
    run = await run_supply_night(hass, freezer, night)
    row = {
        "name": night.name,
        "ready": all(run.ready.get(car.key) for car in night.cars),
        "short": round(sum(max(0.0, car.target - run.soc_at_deadline.get(car.key, 0.0)) for car in night.cars), 1),
        "interruptions": run.interruptions,
        "moved": run.moved,
        "cost": round(run.result.cost, 3),
        "energy": round(run.result.energy, 3),
        "commands": run.result.commands,
        "steered": run.steered,
        "low": run.low,
        "low_wrong": run.low_wrong,
        "low_steered": run.low_steered,
        "low_kwh": run.low_kwh,
        "targets": run.targets,
        "at_deadline": {k: round(v, 1) for k, v in run.soc_at_deadline.items()},
    }
    if os.environ.get("SIM_LOWPRICE_ONLY"):
        print(f"\n##### {night.name}: at the ready-by time {run.soc_at_deadline}, ready {run.ready}, {row}")
        for line in run.log[:80]:
            print("   ", line)
    out = os.environ.get("SIM_LOWPRICE_OUT")
    if out:
        with Path(out).open("a", encoding="utf-8") as file:
            file.write(json.dumps(row) + "\n")
