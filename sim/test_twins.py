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
    if twin.name == "frank-both-charge-now":
        # The Epiq, held at 80 % by the car, draws nothing: the Elroq gets the room (2.5.2b38).
        if run.peak_amps["elroq"] < 15:
            broken.append(f"the Elroq got at most {run.peak_amps['elroq']:g} A while the Epiq drew nothing")
        if run.starts_to["gavl"] > 8:
            broken.append(f"the Epiq was started {run.starts_to['gavl']} times")
    if twin.name in ("frank-26-december", "frank-sunday-90"):
        # Sunday at 90 % above the Elroq's own 80 %: raised (2.5.2b37) and the Elroq is at 90 by 06.00.
        if 90 not in run.limit_writes["elroq"]:
            broken.append(f"the Elroq's limit was not raised to 90: {run.limit_writes['elroq']}")
        if run.soc["elroq"] < 89:
            broken.append(f"the Elroq ended at {run.soc['elroq']} %")
        if run.limit_at_end["elroq"] != 80:
            broken.append(f"the Elroq's own limit was left at {run.limit_at_end['elroq']:g} %, not put back to 80")
    if twin.name == "frank-one-car-found" and run.soc["elroq"] < 79:
        broken.append(f"the Elroq, found at the gable, ended at {run.soc['elroq']} %")
    if os.environ.get("SIM_REPORT_ONLY"):
        return  # an older version, for the report
    assert not broken, "\n".join([*broken, "--- log", *run.log[-60:], "--- EV Planner", *run.events[-40:]])


FRANK = [twin for twin in TWINS if twin.name.startswith("frank") and len(twin.cars) > 1]


@pytest.mark.xfail(
    strict=True,
    reason="Found by the twin (2.5.2b38): two cars that start at once: the first is started at 16 A and turned down"
    " to its share in the same minute (a command too many for the Zaptec, and a moment over the share). A fix needs"
    " the user's approval first.",
)
@pytest.mark.parametrize("twin", FRANK, ids=[twin.name for twin in FRANK])
async def test_twin_starts_at_its_share(hass: HomeAssistant, freezer: FrozenDateTimeFactory, twin: Twin) -> None:
    run = await run_twin(hass, freezer, twin)
    assert not run.start_then_down, "\n".join(run.start_then_down)
