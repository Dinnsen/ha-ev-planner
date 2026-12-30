"""Cars at their own chargers behind one supply limit, when Insight's week plan steers (rule 0's supply paragraph).

Before, each charger's week plan gave its car its full power: two cars behind 16 A both chose the same cheapest night
at 11 kW, the joint plan under the limit could only give each about half, and the rest spilled into dear hours (a week
with Insight: 1.00 kr/kWh against 0.79 without, and each car 17 kWh short on a long Saturday).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
import random
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util
import pytest

from custom_components.ev_household_planner import share
from custom_components.ev_household_planner.insight_model import STYLES
from custom_components.ev_household_planner.quarters import lay_out
from custom_components.ev_household_planner.supply import amps_for, hour_shares, kw
from custom_components.ev_household_planner.weekplan import Hour, WeekCar, plan_week

from .conftest import CABLE, CHARGE_SWITCH, CHARGING, LIMIT, PRICE_ENTITY, SOC, TESLA, move, settle
from .test_supply_ha import AMPS, GARAGE, METER, SKODA, _entry

SKODA_AMPS = "input_number.skoda_amps"
CAP = 60.0
KWH_100 = 17.0
LEAVE = {TESLA: (7, 0), SKODA: (7, 30)}
KM = 45  # each day: 7.65 kWh


def test_the_room_is_shared_evenly_and_a_car_that_takes_less_leaves_the_rest() -> None:
    # 16 A, the house's 6 A: 10 A for two cars of 16 A: 5 A each, on average (they take turns at 6 A or more).
    assert hour_shares(10, [(16, 3), (16, 3)]) == pytest.approx([kw(5, 3), kw(5, 3)])
    # One car alone has all the room, up to its own most.
    assert hour_shares(10, [(16, 3)]) == pytest.approx([kw(10, 3)])
    assert hour_shares(25, [(16, 3)]) == pytest.approx([kw(16, 3)])
    # A car of 6 A leaves the rest to the other.
    assert hour_shares(20, [(16, 3), (6, 3)]) == pytest.approx([kw(14, 3), kw(6, 3)])
    # A plug-in hybrid on one phase counts its amps on that phase, and charges a third of the kWh.
    assert hour_shares(20, [(16, 3), (16, 1)]) == pytest.approx([kw(10, 3), kw(10, 1)])
    # Room for less than the least a charger gives: no car charges.
    assert hour_shares(5, [(16, 3), (16, 3)]) == [0.0, 0.0]


def test_a_cars_share_of_the_supply_caps_what_each_hour_gives_it() -> None:
    start = datetime(2026, 1, 5, 18, tzinfo=dt_util.UTC)
    hours = [Hour(start + timedelta(hours=h), 1.0 if 4 <= h < 10 else 3.0) for h in range(24)]
    day_of = [(hour.start.date() - start.date()).days for hour in hours]
    car = WeekCar(
        vehicle_id="a",
        capacity=60.0,
        soc=20.0,
        power=11.0,
        minimum=0.0,
        preferred=[48.0] * 24,
        hard=[0.0, 20.0],
        typical=[0.0, 20.0],
        reserve=0.0,
        home=[h < 13 for h in range(24)],  # leaves at 07.00
        fill=True,
    )
    alone = plan_week([car], hours, day_of)["a"]
    shared = plan_week([replace(car, supply=[3.45] * 24)], hours, day_of)["a"]
    # Without a share: 28 kWh in the cheapest hours at 11 kW; with its share of 3.45 kW, no hour gives more.
    assert max(alone.charge) == pytest.approx(11.0)
    assert max(shared.charge) <= 3.45 + 1e-6
    assert sum(shared.charge) == pytest.approx(sum(alone.charge), abs=0.05)
    # Left out, the plan is as before (rule 0).
    assert plan_week([replace(car, supply=None)], hours, day_of)["a"].charge == alone.charge


# A winter week's hourly prices in DK1 (kr/kWh, Monday first): the cheapest nights differ from night to night.
WINTER = [
    [
        0.86,
        0.8,
        0.8,
        0.76,
        0.8,
        0.9,
        1.58,
        1.89,
        1.92,
        1.78,
        1.63,
        1.59,
        1.56,
        1.53,
        1.6,
        1.72,
        1.91,
        3.28,
        3.34,
        3.17,
        2.89,
        1.6,
        1.45,
        1.32,
    ],
    [
        0.63,
        0.59,
        0.6,
        0.57,
        0.6,
        0.65,
        1.2,
        1.36,
        1.38,
        1.31,
        1.21,
        1.2,
        1.18,
        1.17,
        1.19,
        1.25,
        1.38,
        2.61,
        2.67,
        2.56,
        2.42,
        1.19,
        1.1,
        1.05,
    ],
    [
        0.98,
        0.93,
        0.9,
        0.88,
        0.91,
        1.03,
        1.81,
        2.18,
        2.24,
        2.04,
        1.88,
        1.8,
        1.79,
        1.75,
        1.81,
        1.96,
        2.22,
        3.63,
        3.72,
        3.49,
        3.17,
        1.81,
        1.62,
        1.48,
    ],
    [
        1.06,
        1.01,
        0.97,
        0.95,
        0.98,
        1.12,
        1.95,
        2.36,
        2.44,
        2.2,
        2.02,
        1.93,
        1.89,
        1.88,
        1.92,
        2.12,
        2.38,
        3.85,
        3.93,
        3.67,
        3.34,
        1.92,
        1.73,
        1.55,
    ],
    [
        0.75,
        0.71,
        0.69,
        0.7,
        0.69,
        0.79,
        1.41,
        1.66,
        1.68,
        1.57,
        1.47,
        1.42,
        1.39,
        1.39,
        1.4,
        1.52,
        1.67,
        2.99,
        3.04,
        2.88,
        2.71,
        1.4,
        1.3,
        1.2,
    ],
    [
        0.66,
        0.62,
        0.6,
        0.62,
        0.6,
        0.68,
        1.24,
        1.43,
        1.44,
        1.34,
        1.29,
        1.22,
        1.23,
        1.21,
        1.24,
        1.31,
        1.42,
        2.71,
        2.72,
        2.63,
        2.47,
        1.23,
        1.14,
        1.06,
    ],
    [
        0.58,
        0.53,
        0.54,
        0.53,
        0.54,
        0.58,
        1.09,
        1.25,
        1.27,
        1.19,
        1.15,
        1.1,
        1.11,
        1.09,
        1.11,
        1.16,
        1.24,
        2.5,
        2.5,
        2.44,
        2.32,
        1.11,
        1.04,
        0.98,
    ],
]


def _adjustable(**options: Any) -> Any:
    """Two cars at their own chargers, both with a current EV Planner can set."""
    from . import test_supply_ha as tsh

    plain = tsh.tesla_data

    def data(**extra: Any) -> dict[str, Any]:
        if extra.get("soc_entity") == "sensor.skoda_battery":
            extra["current_entity"] = SKODA_AMPS
        return plain(**extra)

    with patch.object(tsh, "tesla_data", data):
        return _entry(**options)


def _price(local: datetime) -> float:
    return WINTER[local.weekday()][local.hour]


def _publish(hass: HomeAssistant, now: datetime) -> None:
    local = dt_util.as_local(now)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)

    def rows(start: datetime, count: int) -> list[dict[str, Any]]:
        return [
            {"hour": (start + timedelta(hours=h)).isoformat(), "price": _price(start + timedelta(hours=h))}
            for h in range(count)
        ]

    tomorrow = local.hour >= 13
    published = 48 if tomorrow else 24
    hass.states.async_set(
        PRICE_ENTITY,
        str(_price(local)),
        {
            "raw_today": rows(midnight, 24),
            "raw_tomorrow": rows(midnight + timedelta(days=1), 24) if tomorrow else [],
            "forecast": rows(midnight + timedelta(hours=published), 24 * 7),
        },
    )


def _home(vid: str, local: datetime) -> bool:
    hour, minute = LEAVE[vid]
    return not (
        local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        <= local
        < local.replace(hour=16, minute=0, second=0, microsecond=0)
    )


async def _days(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, now: datetime, *, steer: bool, days: int, metered: bool
) -> dict[str, Any]:
    """The household's days, a quarter at a time: what each car charged, at what price, and how short it came home."""
    soc = {TESLA: 45.0, SKODA: 45.0}
    switch_on = {CHARGE_SWITCH: False, "switch.skoda_charge": False}
    amps = {AMPS: 16.0, SKODA_AMPS: 16.0}

    def sensors() -> None:
        local = dt_util.as_local(dt_util.now())
        hass.states.async_set(SOC, str(round(soc[TESLA], 1)), {"unit_of_measurement": "%"})
        hass.states.async_set("sensor.skoda_battery", str(round(soc[SKODA], 1)), {"unit_of_measurement": "%"})
        hass.states.async_set(CABLE, "on" if _home(TESLA, local) else "off")
        hass.states.async_set("binary_sensor.skoda_cable", "on" if _home(SKODA, local) else "off")
        hass.states.async_set(LIMIT, "80", {"min": 50, "max": 100})
        for entity, on in switch_on.items():
            hass.states.async_set(entity, "on" if on else "off")

    commands = [0]

    async def record(call: ServiceCall) -> None:
        commands[0] += 1
        amps[call.data["entity_id"]] = float(call.data["value"])
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]), {"min": 0, "max": 16})

    async def switch(_household: Any, entity: str, on: bool, **_k: Any) -> str | None:
        if entity in switch_on:
            commands[0] += switch_on[entity] != on
            switch_on[entity] = on
            hass.states.async_set(entity, "on" if on else "off")
        return None

    hass.services.async_register("input_number", "set_value", record)
    for entity in amps:
        hass.states.async_set(entity, "16", {"min": 0, "max": 16})
    _publish(hass, now)
    sensors()
    hass.states.async_set(CHARGING, "off")
    hass.states.async_set("binary_sensor.skoda_charging", "off")
    if metered:
        hass.states.async_set(METER, "2", {"unit_of_measurement": "A"})
    extra: dict[str, Any] = {"supply_meter": [METER], "supply_guard": True} if metered else {}
    entry = _adjustable(supply_limit=16, supply_reserve=6, supply_margin=1, **extra)
    entry.add_to_hass(hass)
    with patch("custom_components.ev_household_planner.household.Household._async_switch", switch):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        household = entry.runtime_data
        insight = household.insight
        today = dt_util.as_local(now).date()
        for vid in (TESLA, SKODA):
            insight.data["days"][vid] = {
                (today - timedelta(days=ago)).isoformat(): {
                    "km": None,
                    "used": KM * KWH_100 / 100,
                    "charged": 5.0,
                    "temp": None,
                    "out": None,
                }
                for ago in range(1, 41)
            }
            await household.async_set_vehicle(
                vid, {"target_soc": 80, "ready_by": "07:00" if vid == TESLA else "07:30", "use_ready_by": True}
            )
        await household.async_update_settings({"insight": True, "insight_use": steer})
        insight._styles = (today, list(STYLES))
        await settle(hass, freezer)
        out: dict[str, Any] = {"cost": 0.0, "kwh": 0.0, "short": 0.0, "over": 0, "commands": 0}
        was = dict.fromkeys(soc, True)
        moment = now
        while moment < now + timedelta(days=days):
            local = dt_util.as_local(moment)
            for vid in soc:
                here = _home(vid, local)
                if here and not was[vid]:
                    used = KM * KWH_100 / 100 / CAP * 100
                    out["short"] += max(0.0, used - soc[vid]) / 100 * CAP
                    soc[vid] = max(0.0, soc[vid] - used)
                was[vid] = here
            entity_of = {TESLA: (CHARGE_SWITCH, AMPS), SKODA: ("switch.skoda_charge", SKODA_AMPS)}
            draw = {}
            for vid, (on, current) in entity_of.items():
                value = amps[current] if _home(vid, local) and switch_on[on] and soc[vid] < 80 - 0.05 else 0.0
                draw[vid] = value if value >= 6 else 0.0
            house = 2.0 if local.hour < 17 or local.hour >= 21 else 5.0
            if sum(draw.values()) + (house if metered else 6.0) > 16.5:
                out["over"] += 1
            if metered:
                hass.states.async_set(METER, str(house + sum(draw.values())), {"unit_of_measurement": "A"})
            for vid, value in draw.items():
                energy = min(kw(value, 3) * 0.25, max(0.0, (80 - soc[vid]) / 100 * CAP))
                soc[vid] += energy / CAP * 100
                out["kwh"] += energy
                out["cost"] += energy * _price(local)
            hass.states.async_set(CHARGING, "on" if draw[TESLA] > 0 else "off")
            hass.states.async_set("binary_sensor.skoda_charging", "on" if draw[SKODA] > 0 else "off")
            moment += timedelta(minutes=15)
            _publish(hass, moment)
            sensors()
            await move(hass, freezer, moment)
        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
    out["commands"] = commands[0]
    return out


async def test_two_cars_behind_16_a_with_insight_cost_no_more_per_kwh_and_are_not_short(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """Rule 0's supply paragraph: with Insight the limit holds, and each car's week plan counts its share of it."""
    # From Thursday evening: Saturday's night is the week's cheapest, and too short for both cars at full power.
    start = now + timedelta(days=3)
    freezer.move_to(start)
    without = await _days(hass, freezer, start, steer=False, days=3, metered=False)
    # A week later (the same prices): the command guard sees each household's own commands.
    freezer.move_to(start + timedelta(days=7))
    with_insight = await _days(hass, freezer, start + timedelta(days=7), steer=True, days=3, metered=False)
    assert without["kwh"] > 20 and with_insight["kwh"] > 20
    assert with_insight["short"] == 0.0 and without["short"] == 0.0
    assert with_insight["over"] == 0
    assert with_insight["cost"] / with_insight["kwh"] <= without["cost"] / without["kwh"] + 0.005
    # About the commands to the chargers without Insight: no more than a tenth more (the command guard fails the test
    # on a fight). Insight charges in more, cheaper nights than the car's own planner; each start and stop is one.
    assert with_insight["commands"] <= without["commands"] * 1.1, (with_insight, without)


def _car(vid: str, home: list[bool]) -> WeekCar:
    return WeekCar(
        vehicle_id=vid,
        capacity=60.0,
        soc=30.0,
        power=11.0,
        minimum=0.0,
        preferred=[48.0] * len(home),
        hard=[0.0, 0.0],
        typical=[0.0, 0.0],
        reserve=0.0,
        home=home,
    )


def _caps(insight: Any, built: list[list[WeekCar]], hours: list[Hour], now: datetime, charging: Any = None) -> Any:
    """Each car's share as the week plan has it (Insight._supply_rooms, share.caps); {} without a limit."""
    out: dict[str, list[float]] = {}
    for indices, room, sharers in insight._supply_rooms(built, hours, now):
        cars = {car.vehicle_id: car for i in indices for car in built[i]}
        out.update(share.caps(cars, sharers, room, charging))
    return out


async def test_each_cars_share_counts_the_cars_at_home_or_charging_the_house_the_margin_and_a_guest(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    entry = _adjustable(supply_limit=16, supply_reserve=6, supply_margin=1)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    household = entry.runtime_data
    insight = household.insight
    hours = [Hour(now + timedelta(hours=h), 1.0) for h in range(4)]
    tesla, skoda = _car(TESLA, [True] * 4), _car(SKODA, [True, True, False, True])
    # Without the week plan steering, nothing is shared: the plan is as before (rule 0).
    await household.async_update_settings({"insight": True, "insight_use": False})
    assert _caps(insight, [[tesla], [skoda]], hours, now) == {}
    await household.async_update_settings({"insight": True, "insight_use": True})
    # One charger for both: one car at a time, with the room to itself (10 A, not its 16 A).
    caps = _caps(insight, [[tesla, skoda]], hours, now)
    assert caps[TESLA] == pytest.approx([kw(10, 3)] * 4)
    # 16 A less the house's reserve of 6 A: 5 A each; the other car away, all 10 A (not more than the car's own).
    caps = _caps(insight, [[tesla], [skoda]], hours, now)
    assert caps[TESLA] == pytest.approx([kw(5, 3), kw(5, 3), kw(10, 3), kw(5, 3)])
    assert caps[SKODA][:2] == pytest.approx([kw(5, 3), kw(5, 3)])
    # The second round counts only a car that charges then: the other one is full, so this one has all the room.
    caps = _caps(insight, [[tesla], [skoda]], hours, now, {TESLA: [True] * 4, SKODA: [True, False, False, False]})
    assert caps[TESLA] == pytest.approx([kw(5, 3), kw(10, 3), kw(10, 3), kw(10, 3)])
    # A guest charging at the second charger in the first hour takes its amps from the room first: 10 A of 10.
    household.guest.inputs["charger"] = GARAGE
    household.guest.inputs["charger_power"] = kw(8, 3)
    household.guest.segments = [{"start": now, "end": now + timedelta(hours=1)}]
    caps = _caps(insight, [[tesla], [skoda]], hours, now)
    assert caps[TESLA][0] == pytest.approx(0.0) and caps[TESLA][1] == pytest.approx(kw(5, 3))
    household.guest.segments = []
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_a_car_alone_on_one_phase_behind_16_a_is_planned_at_the_room_it_has(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """A car of 16 A on one phase behind 16 A with the house's 6 A: 10 A on its phase (2.3 kW), not 3.7 kW."""
    entry = _entry(supply_limit=16, supply_reserve=6, supply_margin=1)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    household = entry.runtime_data
    await household.async_set_vehicle(TESLA, {"phases": "1"})
    await household.async_update_settings({"insight": True, "insight_use": True})
    hours = [Hour(now + timedelta(hours=h), 1.0) for h in range(2)]
    car = replace(_car(TESLA, [True] * 2), power=kw(16, 1))
    caps = _caps(household.insight, [[car]], hours, now)
    assert caps[TESLA] == pytest.approx([kw(10, 1)] * 2)
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_with_the_guard_the_share_leaves_the_joint_plans_margin(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    hass.states.async_set(METER, "2", {"unit_of_measurement": "A"})
    entry = _adjustable(supply_limit=16, supply_reserve=6, supply_margin=1, supply_meter=[METER], supply_guard=True)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    household = entry.runtime_data
    await household.async_update_settings({"insight": True, "insight_use": True})
    hours = [Hour(now + timedelta(hours=h), 1.0) for h in range(2)]
    supply = household.supply
    house = supply.house_fallback(now)
    caps = _caps(household.insight, [[_car(TESLA, [True] * 2)], [_car(SKODA, [True] * 2)]], hours, now)
    # The limit, less the 2 A the joint plan leaves with the guard, less the house as the joint plan has it.
    assert caps[TESLA][0] == pytest.approx(kw((16 - 2 - house) / 2, 3))
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


def _night(count: int = 16) -> tuple[list[Hour], list[int]]:
    """From 18.00: dear evening, cheap night 22-06 (cheapest 01-04), dear morning."""
    start = datetime(2026, 1, 5, 17, tzinfo=dt_util.UTC)
    prices = [2.5, 2.5, 2.0, 1.6, 0.9, 0.8, 0.6, 0.5, 0.5, 0.5, 0.7, 0.9, 1.8, 2.2, 2.2, 2.2]
    hours = [Hour(start + timedelta(hours=h), prices[h % len(prices)]) for h in range(count)]
    return hours, [(hour.start.date() - start.date()).days for hour in hours]


def _leaving(vid: str, leave: int, need: float, *, power: float = 11.0, soc: float = 10.0, **extra: Any) -> WeekCar:
    hours, _days_of = _night()
    return WeekCar(
        vehicle_id=vid,
        capacity=60.0,
        soc=soc,
        power=power,
        minimum=0.0,
        preferred=[48.0] * len(hours),
        hard=[0.0, need],
        typical=[0.0, need],
        reserve=0.0,
        home=[h < leave for h in range(len(hours))],
        **extra,
    )


def test_the_share_is_from_the_grid_and_the_battery_gets_it_at_the_cars_rate() -> None:
    """S1: 3.45 kW from the grid is 3.1 kWh in a battery that takes 90 % of what the charger gives."""
    hours, day_of = _night()
    car = _leaving("a", 13, 20.0, rate=lambda _level: 9.9, supply=[3.45] * 16)
    week = plan_week([car], hours, day_of)["a"]
    assert max(week.charge) == pytest.approx(3.45 * 0.9)


def test_each_hours_part_is_laid_out_at_that_hours_share() -> None:
    """S2: a car with 6.9 kW in one hour and 3.45 kW in the next takes half an hour in the first, the whole second."""
    start = datetime(2026, 1, 5, 1, tzinfo=dt_util.UTC)
    shares = {start: 6.9, start + timedelta(hours=1): 3.45}
    laid = lay_out(
        [(start, 3.45), (start + timedelta(hours=1), 3.45)],
        start - timedelta(hours=2),
        soc=20.0,
        power=11.0,
        rate=lambda _level: 11.0,
        price_at=lambda _moment: 1.0,
        power_at=lambda moment: shares[moment],
    )
    assert laid.segments == [
        (start, start + timedelta(minutes=30)),
        (start + timedelta(hours=1), start + timedelta(hours=2)),
    ]
    assert laid.grid_kwh == pytest.approx(3.45 * 2)
    # Without it, as before: both hours at the car's power.
    plain = lay_out(
        [(start, 3.45), (start + timedelta(hours=1), 3.45)],
        start - timedelta(hours=2),
        soc=20.0,
        power=11.0,
        rate=lambda _level: 11.0,
        price_at=lambda _moment: 1.0,
    )
    assert plain.segments == [
        (start, start + timedelta(minutes=30)),
        (start + timedelta(hours=1), start + timedelta(hours=1, minutes=30)),
    ]


def _shared(cars: list[WeekCar], room: list[float], sharers: dict[str, share.Sharer] | None = None) -> Any:
    hours, day_of = _night(len(room))
    sharers = sharers or {car.vehicle_id: share.Sharer(i, amps_for(car.power, 3), 3) for i, car in enumerate(cars)}

    def plan(at: int, group: list[WeekCar]) -> Any:
        return plan_week(group, hours, day_of)

    weeks, given = share.plan_shared([[car] for car in cars], sharers, room, hours, plan)
    return hours, weeks, given, sharers


def test_the_shares_never_give_an_hour_out_more_than_the_room() -> None:
    """S3: whatever the cars need and when they leave, no hour has more than the room in the plans together."""
    rng = random.Random(7)
    for _trial in range(60):
        cars = [
            _leaving(
                vid,
                rng.choice([10, 11, 12, 13, 14]),
                rng.uniform(5, 40),
                power=rng.choice([11.0, 7.4, 22.0]),
                soc=rng.uniform(5, 30),
                fill=rng.random() < 0.5,
                rate=lambda _level: 9.9,
            )
            for vid in "ab"
        ]
        room = [rng.choice([10.0, 10.0, 8.0, 12.0, 6.5]) for _h in range(16)]
        hours, weeks, _given, sharers = _shared(cars, room)
        assert share.overcommitted({c.vehicle_id: c for c in cars}, sharers, weeks, room, hours) == set()


def test_cars_that_cannot_charge_at_once_take_turns_in_whole_blocks() -> None:
    """S4: two cars of 16 A behind 10 A of room: one car the first hours of the night, the other the hours after,
    not both in every hour (a start and a stop at each hour). The car that leaves first has the first block."""
    cars = [_leaving("early", 12, 12.0, soc=20.0), _leaving("late", 14, 12.0, soc=20.0)]
    hours, weeks, _given, sharers = _shared(cars, [10.0] * 16)
    both = [h for h in range(16) if weeks["early"].charge[h] > 1e-6 and weeks["late"].charge[h] > 1e-6]
    assert both == []
    for vid in ("early", "late"):
        charged = [h for h in range(16) if weeks[vid].charge[h] > 1e-6]
        assert charged == list(range(charged[0], charged[-1] + 1)), (vid, charged)  # one block
        assert weeks[vid].short == []
    first = min(h for h in range(16) if weeks["early"].charge[h] > 1e-6)
    assert first < min(h for h in range(16) if weeks["late"].charge[h] > 1e-6)
    assert share.overcommitted({c.vehicle_id: c for c in cars}, sharers, weeks, [10.0] * 16, hours) == set()


def test_a_charger_that_can_only_be_switched_takes_its_most_or_nothing() -> None:
    """M1: a charger whose current cannot be set takes its 16 A or nothing: behind 10 A of room it gets no share."""
    cars = {"a": _leaving("a", 12, 10.0), "b": _leaving("b", 12, 10.0)}
    sharers = {"a": share.Sharer(0, 16.0, 3, adjustable=False), "b": share.Sharer(1, 16.0, 3)}
    given = share.caps(cars, sharers, [10.0] * 16)
    assert given["a"][0] == 0.0
    assert given["b"][0] == pytest.approx(kw(10, 3))  # the switched charger takes nothing from it
    assert share.caps(cars, sharers, [20.0] * 16)["a"][0] == pytest.approx(kw(10, 3))
