"""The nights of running_supply.py, for a report only (SIM_RUNNING=1)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest

from .running_supply import running_supply_nights
from .supply_nights import run_supply_night

NIGHTS = running_supply_nights() if os.environ.get("SIM_RUNNING") else []


@pytest.mark.parametrize("night", NIGHTS, ids=[night.name for night in NIGHTS])
async def test_running_supply_night(hass: HomeAssistant, freezer: FrozenDateTimeFactory, night) -> None:
    run = await run_supply_night(hass, freezer, night)
    out = os.environ.get("SIM_SUPPLY_OUT")
    if not out:
        return
    car = night.cars[0]
    row = {
        "name": night.name,
        "on_time": run.ready.get(car.key),
        "soc_at_deadline": round(run.soc_at_deadline.get(car.key, 0.0), 1),
        "interruptions": run.interruptions,
        "paused_minutes": run.paused_minutes,
        "over": None,
        "cost": round(run.result.cost, 3),
        "commands": run.result.commands,
        "violations": ["moved"] * (1 if run.moved else 0),
        "moved": run.moved,
        "changes_log": [line for line in run.log if "switched" in line][:8],
    }
    with Path(out).open("a", encoding="utf-8") as file:
        file.write(json.dumps(row) + "\n")
