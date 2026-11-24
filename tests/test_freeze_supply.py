"""With a supply limit nothing changes: the joint plan under the limit and the current it sets, frozen (2.5.0b92).

The shared supply (load balancing) is planned together under the limit, each car's share is its plan, and a car with a
current setting is told its amps in each slot. This was made by 2.5.0b91, before the week plan was made the one planner
in quarters (2.5.0b92). Without Insight steering every later version must give the same (PLANREGLER.md, rule 0). With
Insight steering the plan may differ, but the supply's limit always holds, for the house first.

When a situation is added, its line is missing from the file: the test then fails with the line to add (made by the
code as it is), and the line is checked by hand before it goes in.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
import json
from pathlib import Path
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest

from custom_components.ev_household_planner.websocket import vehicle_state

from .conftest import NIGHT, TESLA, SwitchCalls, move, set_prices, set_tesla
from .test_supply_ha import SKODA, _entry, _setup, _skoda

GOLDEN = Path(__file__).parent / "golden" / "with_supply.json"
KEYS = ("status", "reason", "control", "target", "deadline", "plan_error")

Step = Callable[[HomeAssistant, Any], Awaitable[None]]


def car(vehicle_id: str, changes: dict[str, Any]) -> Step:
    async def step(_hass: HomeAssistant, household: Any) -> None:
        await household.async_set_vehicle(vehicle_id, changes)

    return step


def house(changes: dict[str, Any]) -> Step:
    async def step(_hass: HomeAssistant, household: Any) -> None:
        await household.async_update_settings(changes)

    return step


def snapshot(household: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for vehicle_id in (TESLA, SKODA):
        state = vehicle_state(household, household.vehicles[vehicle_id])
        plan = state.get("plan") or {}
        out[vehicle_id] = {
            **{key: state.get(key) for key in KEYS},
            "segments": [[str(seg["start"]), str(seg["end"])] for seg in plan.get("segments") or []],
        }
    joint = household.supply.plan
    out["amps"] = (
        {vid: [[str(s), str(e), round(a, 2)] for s, e, a in per] for vid, per in sorted(joint.amps.items())}
        if joint is not None
        else None
    )
    return json.loads(json.dumps(out, default=str))


def under_the_limit(household: Any) -> None:
    joint = household.supply.plan
    if joint is None:
        return
    for start, _end, limit, house_amps in joint.capacity:
        used = sum(amps for per in joint.amps.values() for s, _e, amps in per if s == start)
        assert used + house_amps <= limit + 1e-6


SITUATIONS: dict[str, list[Step]] = {
    "plain": [],
    "tesla_first": [car(TESLA, {"priority": "first"})],
    "skoda_full": [car(SKODA, {"target_soc": 100.0})],
    "price_ceiling": [
        car(TESLA, {"price_ceiling_enabled": True, "price_ceiling": 1.0, "price_ceiling_relative": False})
    ],
    "insight_not_steering": [house({"insight": True, "insight_use": False})],
}


async def _run(hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, steps: list[Step]) -> tuple:
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=20)
    _skoda(hass, soc=20)
    entry = _entry()
    calls = await _setup(hass, freezer, entry)
    household = entry.runtime_data
    for step in steps:
        await step(hass, household)
    await move(hass, freezer, now + timedelta(minutes=2))
    found = {"evening": snapshot(household)}
    under_the_limit(household)
    await move(hass, freezer, now + timedelta(hours=6))
    under_the_limit(household)
    found["night"] = snapshot(household)
    found["current"] = [[str(call.data["entity_id"]), call.data["value"]] for call in calls]
    return household, found


@pytest.mark.parametrize("name", list(SITUATIONS))
async def test_with_a_supply_limit_nothing_changes(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls, name: str
) -> None:
    household, found = await _run(hass, now, freezer, SITUATIONS[name])
    assert not (household.settings.get("insight") and household.settings.get("insight_use")), "Insight steers"
    # A command sent again (its echo came late) is the same command: the order is what counts.
    found["commands"] = [list(call) for i, call in enumerate(switches.calls) if i == 0 or call != switches.calls[i - 1]]
    golden = json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}
    if name not in golden:
        pytest.fail(f"GOLDEN {name} {json.dumps(found, sort_keys=True)}")
    assert found == golden[name]


async def test_with_insight_steering_the_supply_limit_still_holds(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    household, _found = await _run(hass, now, freezer, [house({"insight": True, "insight_use": True})])
    under_the_limit(household)
