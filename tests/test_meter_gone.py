"""Two cars at their own chargers behind 25 A with the meter and the guard, Insight steering, a 200 km Saturday.

A probe of this household (7 days) left one car 13.8 kWh short on the Saturday with Insight and none without. The cause
was the probe's meter: it reported once a quarter, the guard counts a meter silent for 5 minutes as gone
(METER_STALE) and holds every charger at its least current until it is back (``_async_blind``), so the cars charged
the night at 6 A while the week plan and the joint plan had them at their share (8.5 A). Without Insight the cars
charge every night to 80 %, and 6 A was enough; with Insight the exact need left no slack. With a meter that reports,
nobody is short. A meter that really stops the night before the long day did the same in the product: the joint plan
now counts a steered car at its least current while the guard has no reading (rule 41).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import PropertyMock, patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util
import pytest

from custom_components.ev_household_planner.insight_model import STYLES
from custom_components.ev_household_planner.supply import kw

from .conftest import CABLE, CHARGE_SWITCH, CHARGING, LIMIT, SOC, TESLA, move, settle
from .test_shared_fuse import SKODA_AMPS, _adjustable, _publish
from .test_supply_ha import AMPS, METER, SKODA

CAP = 60.0
KWH_100 = 17.0
LEAVE = {TESLA: (7, 0), SKODA: (7, 30)}
KM = {0: 80, 1: 80, 2: 80, 3: 80, 4: 80, 5: 200, 6: 30}  # a long Saturday every week


def _home(vid: str, local: datetime) -> bool:
    hour, minute = LEAVE[vid]
    return not (
        local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        <= local
        < local.replace(hour=16, minute=0, second=0, microsecond=0)
    )


def _house(local: datetime) -> float:
    """The house on its busiest phase: more in the evening."""
    if 17 <= local.hour < 20:
        return 7.0
    if 7 <= local.hour < 23:
        return 3.5
    return 2.0


async def _friday_night(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    start: datetime,
    *,
    steer: bool,
    silent: Callable[[datetime], bool],
) -> dict[str, Any]:
    """From Friday 16:00 to Saturday 08:00, a quarter at a time, the meter reporting except when ``silent``: how full
    each car leaves on Saturday, and how many kWh it is short for its 200 km."""
    soc = {TESLA: 8.0, SKODA: 8.0}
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

    async def record(call: ServiceCall) -> None:
        amps[call.data["entity_id"]] = float(call.data["value"])
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]), {"min": 0, "max": 16})

    async def switch(_household: Any, entity: str, on: bool, **_k: Any) -> str | None:
        if entity in switch_on:
            switch_on[entity] = on
            hass.states.async_set(entity, "on" if on else "off")
        return None

    hass.services.async_register("input_number", "set_value", record)
    for entity in amps:
        hass.states.async_set(entity, "16", {"min": 0, "max": 16})
    _publish(hass, start)
    sensors()
    hass.states.async_set(CHARGING, "off")
    hass.states.async_set("binary_sensor.skoda_charging", "off")
    hass.states.async_set(METER, "3.5", {"unit_of_measurement": "A"})
    entry = _adjustable(supply_limit=25, supply_reserve=6, supply_margin=1, supply_meter=[METER], supply_guard=True)
    entry.add_to_hass(hass)
    out: dict[str, Any] = {"leaves": {}, "short": {}, "over": 0}
    with patch("custom_components.ev_household_planner.household.Household._async_switch", switch):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        household = entry.runtime_data
        insight = household.insight
        today = dt_util.as_local(start).date()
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
                vid, {"target_soc": 80, "ready_by": "07:00" if vid == TESLA else "07:30", "use_ready_by": True}
            )
        await household.async_update_settings({"insight": True, "insight_use": steer})
        insight._styles = (today, list(STYLES))
        await settle(hass, freezer)
        moment = start
        entity_of = {TESLA: (CHARGE_SWITCH, AMPS), SKODA: ("switch.skoda_charge", SKODA_AMPS)}
        while moment < start + timedelta(hours=16):
            local = dt_util.as_local(moment)
            for vid in soc:
                if vid not in out["leaves"] and local.weekday() == 5 and not _home(vid, local):
                    out["leaves"][vid] = round(soc[vid], 1)
                    need = KM[5] * KWH_100 / 100
                    out["short"][vid] = round(max(0.0, need - soc[vid] / 100 * CAP), 2)
            draw = {}
            for vid, (on, current) in entity_of.items():
                value = amps[current] if _home(vid, local) and switch_on[on] and soc[vid] < 80 - 0.05 else 0.0
                draw[vid] = value if value >= 6 else 0.0
            reading = _house(local) + sum(draw.values())
            if reading > 25.5:
                out["over"] += 1
            if not silent(local):
                hass.states.async_set(METER, str(reading), {"unit_of_measurement": "A"})
            for vid, value in draw.items():
                energy = min(kw(value, 3) * 0.25, max(0.0, (80 - soc[vid]) / 100 * CAP))
                soc[vid] += energy / CAP * 100
            hass.states.async_set(CHARGING, "on" if draw[TESLA] > 0 else "off")
            hass.states.async_set("binary_sensor.skoda_charging", "on" if draw[SKODA] > 0 else "off")
            moment += timedelta(minutes=15)
            _publish(hass, moment)
            sensors()
            if not silent(local):
                # A meter reports all the time, not once a quarter: its reading again just before the clock moves on.
                freezer.move_to(moment - timedelta(seconds=1))
                hass.states.async_set(METER, str(reading), {"unit_of_measurement": "A"}, force_update=True)
            await move(hass, freezer, moment)
        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
    return out


def _friday(now: datetime) -> datetime:
    """Friday 16:00 after the fixture's Monday 20:00: the cars come home nearly empty."""
    return now + timedelta(days=3, hours=20)


@pytest.mark.parametrize(
    "silent",
    [
        pytest.param(lambda _local: False, id="meter_reports"),
        pytest.param(lambda local: local.weekday() == 5 or local.hour >= 20, id="meter_gone_from_20"),
    ],
)
async def test_two_cars_behind_25_a_with_the_meter_are_ready_for_a_long_saturday(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, silent: Callable[[datetime], bool]
) -> None:
    """Rule 41: with Insight steering, both cars leave with enough for their 200 km Saturday, also when the meter has
    stopped for the night and the guard holds the chargers at their least current."""
    start = _friday(now)
    freezer.move_to(start)
    result = await _friday_night(hass, freezer, start, steer=True, silent=silent)
    assert set(result["leaves"]) == {TESLA, SKODA}
    assert result["short"] == {TESLA: 0.0, SKODA: 0.0}, result
    assert result["over"] == 0


async def test_a_meter_counts_as_gone_after_five_silent_minutes_and_for_half_an_hour_after(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """Rule 41: the joint plan counts a steered car at its least current only while the guard's meter is gone (silent
    for 5 minutes or more), and for half an hour after it was last seen so, so that a meter that reports once a quarter
    does not move the plan back and forth. A meter with no state yet (Home Assistant starting) is not gone."""
    entry = _adjustable(supply_limit=25, supply_reserve=6, supply_margin=1, supply_meter=[METER], supply_guard=True)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    supply = entry.runtime_data.supply
    assert hass.states.get(METER) is None
    assert not supply.meter_gone(now)  # starting: no state yet
    hass.states.async_set(METER, "3", {"unit_of_measurement": "A"})
    assert not supply.meter_gone(now)
    freezer.move_to(now + timedelta(minutes=4))
    assert not supply.meter_gone(dt_util.utcnow())
    freezer.move_to(now + timedelta(minutes=6))
    assert supply.meter_gone(dt_util.utcnow())
    hass.states.async_set(METER, "3", {"unit_of_measurement": "A"}, force_update=True)  # back
    freezer.move_to(now + timedelta(minutes=30))
    hass.states.async_set(METER, "3", {"unit_of_measurement": "A"}, force_update=True)
    assert supply.meter_gone(dt_util.utcnow())  # 24 minutes after it was last seen gone
    freezer.move_to(now + timedelta(minutes=37))
    hass.states.async_set(METER, "3", {"unit_of_measurement": "A"}, force_update=True)
    assert not supply.meter_gone(dt_util.utcnow())
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("steered", "gone", "hours_left", "sent"),
    [
        (True, True, 5, False),  # waits for the meter
        (True, False, 5, True),  # the meter is back and the plan made with it is still short
        (True, True, 0.75, True),  # an hour before the departure it goes all the same
        (False, True, 5, True),  # without Insight as before (rule 0)
    ],
)
async def test_cannot_reach_waits_for_a_silent_meter(
    hass: HomeAssistant, now: datetime, steered: bool, gone: bool, hours_left: float, sent: bool
) -> None:
    """Rule 41 (30/12, 2.5.2bNN): while the guard's meter is silent, a steered car is planned at its least current, and
    a "cannot reach" from that plan waits for the meter, at most until an hour before the departure. A meter that
    reports every quarter gave five such messages at night, two of them for cars that left at their target."""
    entry = _adjustable(supply_limit=25, supply_reserve=6, supply_margin=1, supply_meter=[METER], supply_guard=True)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    household = entry.runtime_data
    vehicle = household.vehicles[TESLA]
    vehicle.connected = True
    deadline = dt_util.utcnow() + timedelta(hours=hours_left)
    plan = SimpleNamespace(short=True, end_soc=60.0)
    with (
        patch.object(type(vehicle), "deadline", new_callable=PropertyMock, return_value=deadline),
        patch.object(type(vehicle), "target", new_callable=PropertyMock, return_value=80.0),
        patch.object(vehicle, "plan", plan),
        patch.object(type(household.insight), "steers", lambda _self, _vehicle: steered),
        patch.object(type(household.supply), "meter_gone", lambda _self, _now: gone),
    ):
        await household._async_warn_short(vehicle)
        assert (vehicle.warned_for == deadline.isoformat()) is sent
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
