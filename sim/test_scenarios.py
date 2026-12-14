"""The nights of scenarios.py, for a report only (SIM_SCENARIOS=1)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest

from .scenarios import scenario_nights
from .supply_nights import run_supply_night

NIGHTS = scenario_nights() if os.environ.get("SIM_SCENARIOS") else []
if only := os.environ.get("SIM_SCENARIOS_ONLY"):
    NIGHTS = [night for night in NIGHTS if night.name in only.split(",")]


@pytest.mark.parametrize("night", NIGHTS, ids=[night.name for night in NIGHTS])
async def test_scenario_night(hass: HomeAssistant, freezer: FrozenDateTimeFactory, night) -> None:
    run = await run_supply_night(hass, freezer, night)
    row = {
        "name": night.name,
        "ready": all(run.ready.get(car.key) for car in night.cars),
        "interruptions": run.interruptions,
        "paused": run.paused_minutes,
        "cost": round(run.result.cost, 3),
        "commands": run.result.commands,
        "over_limit": run.over_limit,
        "over_fuse": run.over_fuse,
        "battery_heat": run.battery_heat,
        "grid_heat": run.grid_heat,
        "limits_sent": run.limits_sent,
        "final_soc": run.final_soc,
        "at_deadline": {k: round(v, 1) for k, v in run.soc_at_deadline.items()},
    }
    if os.environ.get("SIM_SCENARIOS_ONLY"):
        print(f"\n##### {night.name}")
        for line in run.log:
            print("   ", line)
        print("   ROW", json.dumps(row))
    out = os.environ.get("SIM_SCENARIOS_OUT")
    if out:
        with Path(out).open("a", encoding="utf-8") as file:
            file.write(json.dumps(row) + "\n")
