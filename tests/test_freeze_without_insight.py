"""Without Insight nothing changes: the plans, targets and commands of 2.5.0b81, frozen (2.5.0b82).

PLANREGLER.md, rule 0: a household that does not let Insight's week plan steer keeps every plan it had. These are
the car's own planner's answers for a row of situations, made by 2.5.0b81 before the week plan was made the one plan.
Every later version must give the same. A change here is a change for households without Insight: ask first.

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
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.websocket import vehicle_state

from .conftest import MERCEDES, TESLA, SwitchCalls, move, set_tesla, settle

GOLDEN = Path(__file__).parent / "golden" / "without_insight.json"
KEYS = ("status", "reason", "control", "target", "deadline", "plan_error", "mode")


def snapshot(household: Any) -> dict[str, Any]:
    """What a car's own planner decided, for each car: its state's plan part, nothing that moves by itself."""
    out: dict[str, Any] = {}
    for vehicle_id in (TESLA, MERCEDES):
        vehicle = household.vehicles[vehicle_id]
        state = vehicle_state(household, vehicle)
        plan = state.get("plan") or {}
        out[vehicle_id] = {
            **{key: state.get(key) for key in KEYS},
            "segments": [[str(seg["start"]), str(seg["end"])] for seg in plan.get("segments") or []],
            "end_soc": plan.get("end_soc"),
        }
    return json.loads(json.dumps(out, default=str))


Step = Callable[[HomeAssistant, Any], Awaitable[None]]


def car(changes: dict[str, Any]) -> Step:
    async def step(_hass: HomeAssistant, household: Any) -> None:
        await household.async_set_vehicle(TESLA, changes)

    return step


def house(changes: dict[str, Any]) -> Step:
    async def step(_hass: HomeAssistant, household: Any) -> None:
        await household.async_update_settings(changes)

    return step


def tesla(**states: Any) -> Step:
    async def step(hass: HomeAssistant, _household: Any) -> None:
        set_tesla(hass, **states)

    return step


SITUATIONS: dict[str, list[Step]] = {
    "plain": [],
    "below_minimum": [tesla(soc=19), car({"min_soc": 20})],
    "fixed_tuesday_100": [car({"day_targets": {"tue": 100.0}, "day_fixed": ["tue"]})],
    "tuesday_40": [car({"day_targets": {"tue": 40.0}})],
    "unplugged": [tesla(cable=False)],
    "unplugged_below_minimum": [tesla(soc=19, cable=False), car({"min_soc": 20})],
    "charge_now": [car({"mode": "charge_now"})],
    "full_charge_due": [car({"full_charge": True})],
    "no_departure_tuesday": [car({"schedule": {"tue": "none"}})],
    "low_price": [car({"low_price_charging": True, "low_price_level": 0.5})],
    "price_ceiling": [car({"price_ceiling_enabled": True, "price_ceiling": 1.0, "price_ceiling_relative": False})],
    "continuous": [car({"continuous": True})],
    "car_limit_50": [tesla(limit=50)],
    # Insight on, but not steering: its week plan is only shown.
    "insight_not_steering": [house({"insight": True, "insight_use": False})],
}


@pytest.mark.parametrize("name", list(SITUATIONS))
async def test_without_insight_nothing_changes(
    hass: HomeAssistant,
    now: datetime,
    init_integration: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    name: str,
) -> None:
    household = init_integration.runtime_data
    assert not (household.settings.get("insight") and household.settings.get("insight_use")), "Insight steers"
    for step in SITUATIONS[name]:
        await step(hass, household)
    await settle(hass, freezer)
    found = {"evening": snapshot(household)}
    await move(hass, freezer, now + timedelta(hours=10, minutes=30))  # Tuesday 06:30
    found["morning"] = snapshot(household)
    found["commands"] = [list(call) for call in switches.calls]
    golden = json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}
    if name not in golden:
        pytest.fail(f"GOLDEN {name} {json.dumps(found, sort_keys=True)}")
    assert found == golden[name]
