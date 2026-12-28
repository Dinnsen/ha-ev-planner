"""The app preview's state: what EV Planner's panel would be sent for the Lab's household at the start.

The shape is the panel's (``websocket.panel_state``; the same as ``tests_frontend/fixtures/*.json``), filled in from
``data/app-template.json`` (a fixture's evening with every personal detail taken out) and the Lab's run.
Everything shown comes from the run: the plans, the joint plan's timeline, the prices.
"""

from __future__ import annotations

import copy
from datetime import datetime, timedelta
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
QUARTER = timedelta(minutes=15)
VOLTS = 230.0
# A drawing for the panel (no brand pictures): the catalog's style by the charger model, else a box.
STYLES = {"slim", "box", "round", "post", "portable", "socket"}
TIME_ZONE = "Europe/Copenhagen"  # the scenarios' times are Danish (+01:00 in winter, +02:00 in summer)


def _template() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((HERE / "data" / "app-template.json").read_text(encoding="utf-8"))
    return data


def _charger_table() -> dict[str, dict[str, Any]]:
    try:
        rows = json.loads((HERE.parent / "chargers.json").read_text(encoding="utf-8"))
    except OSError:
        return {}
    return {row["id"]: row for row in rows if isinstance(row, dict) and "id" in row}


def _kw(amps: float, phases: int) -> float:
    return amps * VOLTS * phases / 1000


def _plan(sc: Any, car: Any, quarters: list[Any], info: dict[str, Any]) -> dict[str, Any] | None:
    """The car's plan for the night as the panel shows it: the quarters it charges in, from the run."""
    end = info.get("deadline") or sc.start + timedelta(hours=18)
    mine = [q for q in quarters if q.t < end and q.planned.get(car.vid, 0) > 0]
    if not mine:
        return None
    segments: list[dict[str, str]] = []
    last: datetime | None = None
    for q in mine:
        if last is not None and q.t == last:
            segments[-1]["end"] = (q.t + QUARTER).isoformat()
        else:
            segments.append({"start": q.t.isoformat(), "end": (q.t + QUARTER).isoformat()})
        last = q.t + QUARTER
    energy = sum(_kw(q.cars.get(car.vid, 0.0), car.use_phases) * 0.25 for q in mine)
    cost = sum(_kw(q.cars.get(car.vid, 0.0), car.use_phases) * 0.25 * q.price for q in mine)
    # Charging the same right away, for the savings figure (as plan_vehicle's charge_now_cost).
    now_cost, left = 0.0, energy
    for q in quarters:
        if left <= 1e-9:
            break
        take = min(left, car.power * 0.25)
        now_cost += take * q.price
        left -= take
    end_soc = min(100.0, car.soc + energy / car.capacity * 100)
    minutes = len(mine) * 15
    return {
        "segments": segments,
        "start": segments[0]["start"],
        "end": segments[-1]["end"],
        "cost": round(cost, 2),
        "energy": round(energy, 2),
        "battery_energy": round(energy, 2),
        "minutes": minutes,
        "mode": "continuous" if len(segments) == 1 else "split",
        "speed": round(car.power / car.capacity * 100, 1),
        "end_soc": round(end_soc, 1),
        "savings": round(max(0.0, now_cost - cost), 2),
        "charge_now_cost": round(now_cost, 2),
        "average_price": round(cost / energy, 3) if energy > 1e-9 else None,
        "ceiling": None,
        "opportunistic": False,
        "limited": False,
        "min_only": False,
        "short": end_soc < float(info.get("target") or car.target) - 1,
        "joined": False,
        "joined_extra": None,
        "early": False,
        "topup": False,
        "fallback": False,
        "kept": False,
    }


def app_state(sc: Any, run: Any, tonight: dict[str, Any]) -> dict[str, Any]:
    """The panel's state at the start for one run (without or with Insight); ``tonight`` is that run's night."""
    state = _template()
    vehicle_template = state.pop("vehicle_template")
    charger_template = state.pop("charger_template")
    start = sc.start
    first = run.quarters[0]
    end = start + timedelta(hours=32)
    state["now"] = start.isoformat()
    # The household's clock: the panel shows the plan's times in Danish time wherever the visitor is.
    state["time_zone"] = TIME_ZONE
    state["prices"] = [
        {
            "start": q.t.isoformat(),
            "end": (q.t + QUARTER).isoformat(),
            "price": round(q.price, 4),
            "forecast": False,
        }
        for q in run.quarters
        if q.t < end
    ]
    table = _charger_table()
    chargers = []
    for charger in sc.chargers:
        row = table.get((charger.model or "").replace("-", "_"), {})
        holder = next((car.name for car in sc.cars if car.vid == run.cable.get(charger.cid)), None)
        item = copy.deepcopy(charger_template)
        style = row.get("style") if row.get("style") in STYLES else "box"
        item.update(
            {
                "id": charger.cid,
                "name": charger.name,
                "power": charger.max_kw,
                "control": "charge"
                if any(first.cars.get(c.vid, 0) > 0 for c in sc.cars if c.charger is charger)
                else "pause",
                "holder": holder,
                "connected": holder is not None,
                "has_meter": False,
                "model": row.get("catalog") or "other",
                "model_title": row.get("name") or charger.name,
                "style": style,
            }
        )
        chargers.append(item)
    state["chargers"] = chargers
    vehicles = []
    for car in sc.cars:
        info = run.tonight_plans.get(car.vid, {})
        cabled = car.plugged and run.cable.get(car.charger.cid) == car.vid
        night = tonight.get(car.vid, {})
        plan = _plan(sc, car, run.quarters, info)
        amps = first.cars.get(car.vid, 0.0)
        charging = amps > 0
        if not cabled:
            status, reason, control = "unplugged", "unplugged", "released"
        elif charging:
            status, reason, control = "charging", "planned", "charge"
        elif plan is not None:
            status, reason, control = "planned", "waiting", "pause"
        elif car.soc >= float(info.get("target") or car.target) - 0.5:
            status, reason, control = "completed", "full", "pause"
        else:
            status, reason, control = "no_plan", "waiting", "released"
        item = copy.deepcopy(vehicle_template)
        target = round(float(info.get("target") or car.target))
        item.update(
            {
                "id": car.vid,
                "name": car.name,
                "status": status,
                "reason": reason,
                "control": control,
                "supply_amps": round(amps) if sc.fuse > 0 else None,
                "has_current": bool(car.charger.control),
                "soc": round(car.soc),
                "target": target,
                "capacity": car.capacity,
                "power": round(car.power, 1),
                "charge_speed": round(car.power / car.capacity * 100, 1),
                "charge_power": round(car.power, 1),
                "connected": cabled,
                "home": True,
                "charging": charging,
                "charger": {"id": car.charger.cid, "name": car.charger.name} if cabled else None,
                "deadline": night.get("deadline"),
                "plan": plan,
                "plan_error": None if plan is not None or status in ("completed", "unplugged") else info.get("error"),
                "month": {"energy": 0, "cost": 0, "sessions": 0},
                "months": {},
                "history": [],
            }
        )
        item["settings"] = {
            **item.get("settings", {}),
            "target_soc": round(car.target),
            "ready_by": car.departure.strftime("%H:%M"),
            "min_soc": round(car.min_soc),
            "priority": "first" if car.first else "normal",
        }
        vehicles.append(item)
    state["vehicles"] = vehicles
    if sc.fuse > 0:
        timeline = []
        hour = start.replace(minute=0)
        until = start.replace(hour=10, minute=0) + timedelta(days=1)
        while hour < until:
            inside = [q for q in run.quarters if hour <= q.t < hour + timedelta(hours=1)]
            if inside:
                cars = {}
                for car in sc.cars:
                    mean = sum(q.cars.get(car.vid, 0.0) for q in inside) / len(inside)
                    if mean > 0.05:
                        cars[car.vid] = round(mean)
                timeline.append(
                    {
                        "start": hour.isoformat(),
                        "end": (hour + timedelta(hours=1)).isoformat(),
                        "limit": sc.fuse,
                        "house": round(sum(q.house for q in inside) / len(inside), 1),
                        "cars": cars,
                    }
                )
            hour += timedelta(hours=1)
        short = {}
        if run.supply_plan is not None:
            short = {vid: kwh for vid, kwh in run.supply_plan.short_kwh.items() if kwh > 0.5}
        state["supply"] = {
            "limit": sc.fuse,
            "phases": sc.phases,
            "meter": sc.meter,
            "house_now": round(first.house, 1) if sc.meter else None,
            "house_expected": round(run.forecast_at.get(start, 6.0), 1),
            "cars": {car.vid: round(first.planned.get(car.vid, 0.0)) for car in sc.cars},
            "short": short,
            "cars_now": {vid: round(a, 1) for vid, a in first.cars.items() if a > 0},
            "guard": sc.guard,
            "timeline": timeline,
            "weather": None,
        }
    else:
        state["supply"] = None
    state["heat_pump"] = {"kw": 2.4, "held": False, "held_until": None, "holds_tonight": 0} if sc.heat_pump else None
    state["home"] = None
    return state
