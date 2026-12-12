"""The nights of running.py, for a report only (SIM_RUNNING=1); left out of the usual run."""

from __future__ import annotations

import json
import os
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest

from .running import running_nights
from .runner import run_night

NIGHTS = running_nights() if os.environ.get("SIM_RUNNING") else []


@pytest.mark.parametrize("night", NIGHTS, ids=[night.name for night in NIGHTS])
async def test_running_night(hass: HomeAssistant, freezer: FrozenDateTimeFactory, night) -> None:
    results = await run_night(hass, freezer, night)
    out = os.environ.get("SIM_OUT")
    if out:
        with Path(out).open("a", encoding="utf-8") as file:
            for result in results:
                file.write(json.dumps(result.to_dict()) + "\n")
