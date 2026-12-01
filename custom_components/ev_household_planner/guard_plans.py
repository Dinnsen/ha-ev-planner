"""The guard over the plans (PLANREGLER.md; 2.5.0b82): when the week plan steers, every car's own plan must agree.

After every planning the cars the week plan steers are looked at against it:

- ``other_car``: a charge in an hour that is the other car's (it charges then, or has the night the cable is not
  moved in). Rule 2.
- ``outside_week``: for the week plan's own target, a charge in an hour the week plan did not give the car. Rule 1.
- ``target``: the car aims at another level than the week plan handed on. Rule 1.

Nothing is looked at for a car the week plan does not steer (Insight off, or not steering): rule 0. Nor for a car
that is not plugged in (2.5.1b1): it charges nothing, and both plans are made again when it is. Chosen while the car
is out, a trip's own target was set against the week plan's hold for a stay it was not in yet (1/12).
A disagreement is shown as a card on Forside, written in the timeline once, and kept for the support file.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from .household import Household

# Less than this outside the week's hours is the rounding of quarters, not a second plan.
SLACK = timedelta(minutes=1)
TARGET_SLACK = 0.05


@dataclass(frozen=True, slots=True)
class PlanView:
    """What the guard needs of a car: its plan and target, and what the week plan handed on."""

    vehicle_id: str
    name: str
    segments: Sequence[tuple[datetime, datetime]]
    target: float
    week_target: float | None
    own_target: bool
    plugged: bool = True


def _spans(items: Iterable[Any]) -> list[tuple[datetime, datetime]]:
    out = []
    for item in items:
        start, end = (item.get("start"), item.get("end")) if isinstance(item, Mapping) else (item[0], item[1])
        begin, finish = dt_util.parse_datetime(str(start)), dt_util.parse_datetime(str(end))
        if begin is not None and finish is not None and finish > begin:
            out.append((begin, finish))
    return sorted(out)


def _outside(start: datetime, end: datetime, inside: Sequence[tuple[datetime, datetime]]) -> timedelta:
    """How much of [start, end) is not covered by ``inside``."""
    left = end - start
    for begin, finish in inside:
        overlap = min(end, finish) - max(start, begin)
        if overlap > timedelta(0):
            left -= overlap
    return left


def disagreements(week_cars: Mapping[str, Any], cars: Iterable[PlanView], now: datetime) -> list[dict[str, Any]]:
    """Where a car's own plan does not agree with the week plan; empty when they agree."""
    found: list[dict[str, Any]] = []
    for car in cars:
        if car.week_target is None or not car.plugged:
            continue
        week = week_cars.get(car.vehicle_id) or {}
        taken = _spans(week.get("taken") or [])
        given = _spans(week.get("charges") or [])
        ahead = [(max(start, now), end) for start, end in car.segments if end > now]
        for start, end in ahead:
            if any(min(end, finish) - max(start, begin) > SLACK for begin, finish in taken):
                found.append({"key": "other_car", "vehicle": car.vehicle_id, "car": car.name, "at": start.isoformat()})
                break
        if car.own_target:
            continue
        for start, end in ahead:
            if _outside(start, end, given) > SLACK:
                found.append(
                    {"key": "outside_week", "vehicle": car.vehicle_id, "car": car.name, "at": start.isoformat()}
                )
                break
        if abs(car.target - car.week_target) > TARGET_SLACK:
            found.append(
                {
                    "key": "target",
                    "vehicle": car.vehicle_id,
                    "car": car.name,
                    "target": round(car.target, 1),
                    "week": round(car.week_target, 1),
                }
            )
    return found


class PlanGuard:
    """Looks after every planning; tells a disagreement once (and again when it changes)."""

    def __init__(self, household: Household) -> None:
        self.household = household
        self.problems: list[dict[str, Any]] = []
        self.history: list[dict[str, Any]] = []
        self._told: tuple[tuple[str, str], ...] = ()

    def views(self) -> list[PlanView]:
        insight = self.household.insight
        out = []
        for vehicle in self.household.vehicles.values():
            if not insight.steers(vehicle):
                continue
            plan = vehicle.plan
            segments = [(seg["start"], seg["end"]) for seg in (plan.segments if plan is not None else [])]
            out.append(
                PlanView(
                    vehicle_id=vehicle.vehicle_id,
                    name=vehicle.name,
                    segments=segments,
                    target=vehicle.target,
                    week_target=vehicle.week_target,
                    # One period may lie anywhere in the stay (GitHub #33; 2.5.0b92): a trip is in the week plan now.
                    own_target=vehicle.plan_continuous,
                    # Not looked at while it is out of the plug; unknown counts as plugged in (2.5.1b1).
                    plugged=vehicle.connected is not False,
                )
            )
        return out

    def check(self, now: datetime) -> list[dict[str, Any]]:
        try:
            week = self.household.insight.week or {}
            self.problems = disagreements(week.get("cars") or {}, self.views(), now)
        except Exception:  # the guard must never stop the charging
            self.problems = []
        told = tuple(sorted((item["key"], item["vehicle"]) for item in self.problems))
        if told != self._told:
            self._told = told
            if told:
                self.history = [*self.history, {"at": now.isoformat(), "problems": self.problems}][-20:]
                self.household.events.add(
                    now, "plans_disagree", problems=[f"{item['car']}: {item['key']}" for item in self.problems]
                )
        return self.problems

    def findings(self, now: datetime) -> list[dict[str, Any]]:
        """For Forside: one card while the plans disagree (only to know; the guard has already said it)."""
        from .checks import finding

        if not self.problems:
            return []
        names = sorted({item["car"] for item in self.problems})
        return [finding("plans_disagree", None, {"cars": ", ".join(names)})]
