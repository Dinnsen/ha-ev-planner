"""The nights of system.py, for a report only (SIM_SYSTEM=1)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest

from .supply_nights import run_supply_night
from .system import system_nights

NIGHTS = system_nights() if os.environ.get("SIM_SYSTEM") else []
if match := os.environ.get("SIM_SYSTEM_MATCH"):
    import re

    NIGHTS = [night for night in NIGHTS if re.search(match, night.name)]
if only := os.environ.get("SIM_SYSTEM_ONLY"):
    NIGHTS = [night for night in NIGHTS if night.name in only.split(",")]


@pytest.mark.parametrize("night", NIGHTS, ids=[night.name for night in NIGHTS])
async def test_system_night(hass: HomeAssistant, freezer: FrozenDateTimeFactory, night) -> None:
    run = await run_supply_night(hass, freezer, night)
    row = {
        "name": night.name,
        "ready": all(run.ready.get(car.key) for car in night.cars),
        "short": round(sum(max(0.0, car.target - run.soc_at_deadline.get(car.key, 0.0)) for car in night.cars), 1),
        "interruptions": run.interruptions,
        "paused": run.paused_minutes,
        "moved": run.moved,
        "cost": round(run.result.cost, 3),
        "commands": run.result.commands,
        "over_limit": run.over_limit,
        "over_fuse": run.over_fuse,
        "longest_over": run.longest_over,
        "steered": run.steered,
    }
    if os.environ.get("SIM_SYSTEM_ONLY"):
        print(f"\n##### {night.name}: at the ready-by time {run.soc_at_deadline}, ready {run.ready}")
        for line in run.log:
            print("   ", line)
        print("   ROW", json.dumps(row))
    out = os.environ.get("SIM_SYSTEM_OUT")
    if out:
        with Path(out).open("a", encoding="utf-8") as file:
            file.write(json.dumps(row) + "\n")
