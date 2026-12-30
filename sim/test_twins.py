"""The households' twins: what went wrong for each household must not happen again (sim/twins.py)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest

from .twins import Twin, run_twin, twins

TWINS = twins()


@pytest.mark.parametrize("twin", TWINS, ids=[twin.name for twin in TWINS])
async def test_twin(hass: HomeAssistant, freezer: FrozenDateTimeFactory, twin: Twin) -> None:
    run = await run_twin(hass, freezer, twin)
    if out := os.environ.get("TWIN_TRACE_DIR"):  # the night for the page (scripts/build_site.py)
        Path(out).mkdir(parents=True, exist_ok=True)
        trace = run.trace | {"log": run.log, "commands": run.commands, "soc_end": run.soc}
        (Path(out) / f"{twin.name}.json").write_text(json.dumps(trace, separators=(",", ":")), encoding="utf-8")
    broken: list[str] = []
    for car, ready in run.ready.items():
        if not ready:
            broken.append(f"{car} not ready: {run.soc[car]} %")
    for car, kwh in run.evening.items():
        if kwh > 0.5 and not twin.mode_sets:
            broken.append(f"{car} charged {kwh} kWh at an evening price (the night was cheaper)")
    for entity, count in run.most_per_hour.items():
        if count > 6:
            broken.append(f"{entity}: changed {count} times in one hour")
    for charger, count in run.stops.items():
        if count > 4:
            broken.append(f"{charger}: {count} stops with a car in it (a Zaptec counts them)")
    for charger, count in run.commands.items():
        if count > 30:
            broken.append(f"{charger}: {count} commands in a night")
    if run.over_fuse > 2:
        broken.append(f"over the fuse for {run.over_fuse} minutes")
    if twin.name == "both-charge-now":
        # Car 2, held at 80 % by the car itself, draws nothing: car 1 gets the room (2.5.2b38).
        if run.peak_amps["car1"] < 15:
            broken.append(f"car 1 got at most {run.peak_amps['car1']:g} A while car 2 drew nothing")
        if run.starts_to["gavl"] > 8:
            broken.append(f"car 2 was started {run.starts_to['gavl']} times")
    if twin.name in ("two-cars-26-december", "sunday-90"):
        # Sunday at 90 % above car 1's own 80 %: raised (2.5.2b37) and car 1 is at 90 by 06.00.
        if 90 not in run.limit_writes["car1"]:
            broken.append(f"car 1's limit was not raised to 90: {run.limit_writes['car1']}")
        if run.soc["car1"] < 89:
            broken.append(f"car 1 ended at {run.soc['car1']} %")
        if run.limit_at_end["car1"] != 80:
            broken.append(f"car 1's own limit was left at {run.limit_at_end['car1']:g} %, not put back to 80")
    if twin.name == "one-car-found" and run.soc["car1"] < 79:
        broken.append(f"car 1, found at the gable, ended at {run.soc['car1']} %")
    if os.environ.get("SIM_REPORT_ONLY"):
        return  # an older version, for the report
    assert not broken, "\n".join([*broken, "--- log", *run.log[-60:], "--- EV Planner", *run.events[-40:]])


# Cars that start by their plans in the same minute (not "Lad nu" pressed for one car and then the other: then the
# first is turned down to make room for the second, as it should be).
SHARED = [
    twin
    for twin in TWINS
    if any(charger.zaptec for charger in twin.chargers) and len(twin.cars) > 1 and not twin.mode_sets
]


@pytest.mark.parametrize("twin", SHARED, ids=[twin.name for twin in SHARED])
async def test_twin_starts_at_its_share(hass: HomeAssistant, freezer: FrozenDateTimeFactory, twin: Twin) -> None:
    run = await run_twin(hass, freezer, twin)
    assert not run.start_then_down, "\n".join(run.start_then_down)
