"""Commands to the chargers behind one supply limit with Insight's week plan steering (2.5.2b44).

A charger that counts its commands (a tester's household had faults from too many) gets no more with Insight than
without. The causes, each with a test: the joint plan rounded a steered car's need up to whole quarters at its full
power and aimed an hour before the ready-by time, so the week's hours never held it, and the rest went at 6 A into an
hour the week gave the other car (a stop, a start and a current each time it moved back); the car was turned down a
step each quarter as what was left fell; and a car charging in such an hour was stopped there and started again in the
week's next hour. Without Insight steering nothing is changed (rule 0; the golden files).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util

from custom_components.ev_household_planner.insight_model import STYLES
from custom_components.ev_household_planner.planner import PriceSlot
from custom_components.ev_household_planner.supply import SharedCar, kw, plan_supply

from .conftest import CABLE, CHARGE_SWITCH, CHARGING, LIMIT, SOC, TESLA, move, settle
from .test_shared_fuse import CAP, KWH_100, LEAVE, SKODA_AMPS, _adjustable, _price, _publish
from .test_supply_ha import AMPS, SKODA

# Much driving: 80 km on weekdays, 200 km on Saturday (34 kWh), 30 km on Sunday.
KM = [80, 80, 80, 80, 80, 200, 30]
EFF = 0.9  # what reaches the battery of what the charger gives


def _home(vid: str, local: datetime) -> bool:
    hour, minute = LEAVE[vid]
    return not (
        local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        <= local
        < local.replace(hour=16, minute=0, second=0, microsecond=0)
    )


async def _days(hass: HomeAssistant, freezer: FrozenDateTimeFactory, now: datetime, *, steer: bool) -> dict[str, Any]:
    """Three days of two cars at their own chargers behind 16 A (no meter, 6 A for the house), a quarter at a time: the
    commands to the chargers (each current set, each start and stop), what was charged and at what price."""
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
    entry = _adjustable(supply_limit=16, supply_reserve=6, supply_margin=1)
    entry.add_to_hass(hass)
    with patch("custom_components.ev_household_planner.household.Household._async_switch", switch):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        household = entry.runtime_data
        insight = household.insight
        today = dt_util.as_local(now).date()
        for vid in (TESLA, SKODA):
            insight.data["days"][vid] = {
                (day := today - timedelta(days=ago)).isoformat(): {
                    "km": None,
                    "used": KM[day.weekday()] * KWH_100 / 100,
                    "charged": 5.0,
                    "temp": None,
                    "out": None,
                }
                for ago in range(1, 41)
            }
            await household.async_set_vehicle(
                vid, {"target_soc": 80, "ready_by": "{:02d}:{:02d}".format(*LEAVE[vid]), "use_ready_by": True}
            )
        await household.async_update_settings({"insight": True, "insight_use": steer})
        insight._styles = (today, list(STYLES))
        await settle(hass, freezer)
        out: dict[str, Any] = {"cost": 0.0, "kwh": 0.0, "short": 0.0, "over": 0, "commands": 0}
        was = dict.fromkeys(soc, True)
        moment = now
        entity_of = {TESLA: (CHARGE_SWITCH, AMPS), SKODA: ("switch.skoda_charge", SKODA_AMPS)}
        while moment < now + timedelta(days=3):
            local = dt_util.as_local(moment)
            for vid in soc:
                here = _home(vid, local)
                if here and not was[vid]:
                    used = KM[(local - timedelta(hours=10)).weekday()] * KWH_100 / 100 / CAP * 100
                    out["short"] += max(0.0, used - soc[vid]) / 100 * CAP
                    soc[vid] = max(0.0, soc[vid] - used)
                was[vid] = here
            draw = {}
            for vid, (on, current) in entity_of.items():
                value = amps[current] if _home(vid, local) and switch_on[on] and soc[vid] < 80 - 0.05 else 0.0
                draw[vid] = value if value >= 6 else 0.0
            if sum(draw.values()) + 6.0 > 16.5:
                out["over"] += 1
            for vid, value in draw.items():
                grid = kw(value, 3) * 0.25
                energy = min(grid * EFF, max(0.0, (80 - soc[vid]) / 100 * CAP))
                soc[vid] += energy / CAP * 100
                out["kwh"] += energy / EFF
                out["cost"] += energy / EFF * _price(local)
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


async def test_two_cars_behind_16_a_with_insight_send_no_more_commands_than_without(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """Much driving, from Thursday evening. Before: 63 commands with Insight against 48 without (the share spread the
    cars over more, cheaper hours, and the joint plan cut them into pieces)."""
    start = now + timedelta(days=3)
    freezer.move_to(start)
    without = await _days(hass, freezer, start, steer=False)
    # A week later (the same prices): the command guard sees each household's own commands.
    freezer.move_to(start + timedelta(days=7))
    with_insight = await _days(hass, freezer, start + timedelta(days=7), steer=True)
    assert with_insight["short"] == 0.0 and without["short"] == 0.0
    assert with_insight["over"] == 0
    assert with_insight["cost"] / with_insight["kwh"] <= without["cost"] / without["kwh"]
    assert with_insight["commands"] <= without["commands"], (with_insight, without)


def _slots(start: datetime, prices: list[float]) -> list[PriceSlot]:
    return [
        PriceSlot(start + timedelta(hours=h), start + timedelta(hours=h + 1), price) for h, price in enumerate(prices)
    ]


def test_a_steered_cars_rest_goes_next_to_its_own_hours_not_into_a_new_time(now: datetime) -> None:
    """The week gave the car 22-00; what it needs besides goes into 00 (next to them), not into 18, which is cheaper
    but a new start and stop. A car the week plan does not steer is as before (rule 0)."""
    start = now.replace(hour=18, minute=0, second=0, microsecond=0)
    slots = _slots(start, [1.5, 3.0, 3.0, 3.0, 1.0, 1.0, 2.0, 2.5])  # 18 ... 01
    week = {start + timedelta(hours=4), start + timedelta(hours=5)}

    def plan(steady: bool) -> list[datetime]:
        car = SharedCar(
            TESLA,
            must_kwh=15.0,
            want_kwh=15.0,
            max_amps=10.0,
            deadline=start + timedelta(hours=8),
            avoid=lambda slot: slot.start not in week,
            steady=steady,
        )
        made = plan_supply(slots, [car], start, limit=10.0, house=lambda _slot: 0.0)
        return [begin for begin, _end, value in made.amps[TESLA] if value > 0]

    assert plan(True) == [start + timedelta(hours=h) for h in (4, 5, 6)]
    assert plan(False) == [start + timedelta(hours=h) for h in (0, 4, 5)]


def test_a_steered_car_charging_keeps_its_current_in_the_slot_until_it_is_done(now: datetime) -> None:
    """Charging at 10 A with a little left: it keeps 10 A in the slot (done sooner), not turned down to what is left
    over the rest of the hour each quarter (9, 8, 7, 6 A). Not steered, as before."""
    start = now.replace(hour=2, minute=0, second=0, microsecond=0)
    slots = _slots(start, [1.0, 1.0])
    moment = start + timedelta(minutes=30)

    def amps(steady: bool) -> float:
        car = SharedCar(
            TESLA,
            must_kwh=2.0,
            want_kwh=2.0,
            max_amps=10.0,
            deadline=start + timedelta(hours=2),
            running=((start, start + timedelta(hours=1), 10.0),),
            steady=steady,
        )
        made = plan_supply(slots, [car], moment, limit=10.0, house=lambda _slot: 0.0)
        return made.amps_at(TESLA, moment) or 0.0

    assert amps(True) == 10.0
    assert amps(False) < 6.5


def test_a_steered_car_gets_the_part_of_an_hour_the_week_gave_it(now: datetime) -> None:
    """Rule 41 (29/12, three cars behind 16 A with the meter). The week plan shared the cheap hours between two cars
    (6 A at 00, 6.5 A at 05). The joint plan gave the first car in the queue all 13 A in the cheapest of them, and the
    other car's hours went elsewhere at full current (in the probe: 23-01 moved to 05-07; the week plan was made again
    at 04 and the car got 5 of its 14 kWh). Now each steered car first gets its own part of its week hours, and both
    charge at 05 as the week said. Without the week's parts, as before."""
    start = now.replace(hour=23, minute=0, second=0, microsecond=0)
    slots = _slots(start, [1.6, 1.0, 0.4, 0.4, 0.4, 0.6, 0.5, 1.8])  # 23 ... 06

    def week(parts: dict[int, float]):
        def grid(slot: PriceSlot) -> float:
            return sum(kwh for h, kwh in parts.items() if slot.start == start + timedelta(hours=h))

        return grid

    first = {1: kw(6, 3), 5: kw(9.5, 3), 6: kw(6.5, 3)}  # 13 A of room: 6.5 A each at 05
    second = {0: kw(6, 3), 1: kw(6, 3), 6: kw(6.5, 3), 7: kw(3, 3)}

    def plan(steered: bool) -> dict[str, dict[int, float]]:
        cars = [
            SharedCar(
                vid,
                must_kwh=sum(parts.values()),
                want_kwh=sum(parts.values()),
                max_amps=16.0,
                deadline=start + timedelta(hours=8),
                avoid=lambda slot, parts=parts: (slot.start - start) // timedelta(hours=1) not in parts,
                steady=True,
                week=week(parts) if steered else None,
                whole=True,
            )
            for vid, parts in (("first", first), ("second", second))
        ]
        made = plan_supply(slots, cars, start, limit=13.0, house=lambda _slot: 0.0)
        return {
            vid: {(begin - start) // timedelta(hours=1): value for begin, _end, value in rows if value > 0}
            for vid, rows in made.amps.items()
        }

    before = plan(False)
    assert before["first"][6] == 13.0 and 6 not in before["second"]  # as it was
    after = plan(True)
    assert after["first"][1] == 6.0 and after["second"][1] >= 6.0
    assert after["first"][6] >= 6.0 and after["second"][6] >= 6.0
    assert set(after["second"]) <= set(second)  # in its own week hours
    # The chargers are set in whole amps: rounded, the cars never take more than the room in a slot (9.5 A each on
    # 19 A were set to 10 A each, over the limit).
    for hour in range(8):
        assert sum(int(row.get(hour, 0.0) + 0.5) for row in after.values()) <= 13
