"""A car in one stretch finishes first only once its own period has begun (PLANREGLER regel 29; 2.5.2b36).

Frank, EVP-V9YY: two cars behind a 25 A fuse, both in one stretch. The Epiq was plugged in at 18.28; the Zaptec started
it at once, EV Planner paused it at 0 A, and the car's cloud went on saying "charging" for a few minutes. At 18.30
the joint plan took that as "charging now with a little left" and let it finish at 1.02 kr. instead of its period at
23.45 (0.44 kr.).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentryDataWithId
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import (
    NIGHT,
    TESLA,
    SwitchCalls,
    carport_data,
    charger_sub,
    entry_with,
    move,
    set_prices,
    set_tesla,
    settle,
    tesla_data,
    vehicle_sub,
)

SKODA = "skoda_id"
GARAGE = "garage_id"
METER = "sensor.house_current"
SKODA_CHARGING = "binary_sensor.skoda_charging"
SKODA_CABLE = "binary_sensor.skoda_cable"


def _zaptec(hass: HomeAssistant, name: str) -> tuple[str, str]:
    switch = (
        er.async_get(hass)
        .async_get_or_create("switch", "zaptec", f"{name}_mode", suggested_object_id=f"{name}_charging")
        .entity_id
    )
    number = f"input_number.{name}_current"
    hass.states.async_set(switch, "on")
    hass.states.async_set(number, "16", {"min": 0, "max": 16})
    return switch, number


GUARD = {"supply_limit": 25, "supply_phases": "3", "supply_meter": [METER], "supply_guard": True}
LIMIT = {"supply_limit": 25, "supply_phases": "3"}


async def _home(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, options: dict[str, Any] | None = None
) -> MockConfigEntry:
    async def record(call: ServiceCall) -> None:
        hass.states.async_set(call.data[ATTR_ENTITY_ID], str(call.data["value"]), {"min": 0, "max": 16})

    hass.services.async_register("input_number", "set_value", record)
    carport_switch, carport_current = _zaptec(hass, "carport")
    garage_switch, garage_current = _zaptec(hass, "garage")
    hass.states.async_set(METER, "3", {"unit_of_measurement": "A"})
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=40)
    hass.states.async_set("sensor.skoda_battery", "76", {"unit_of_measurement": "%"})
    hass.states.async_set(SKODA_CABLE, "off")
    hass.states.async_set(SKODA_CHARGING, "off")
    skoda = tesla_data(
        battery_capacity=55.0,
        soc_entity="sensor.skoda_battery",
        target_entity=None,
        connected_entity=SKODA_CABLE,
        charging_entity=SKODA_CHARGING,
        control="charger",
        control_entity=None,
        charger=GARAGE,
        charge_power=11.0,
    )
    entry = entry_with(
        charger_sub(carport_data(switch_entity=carport_switch, current_entity=carport_current)),
        ConfigSubentryDataWithId(
            data=carport_data(switch_entity=garage_switch, current_entity=garage_current),
            subentry_id=GARAGE,
            subentry_type="charger",
            title="Garage",
            unique_id=None,
        ),
        vehicle_sub(TESLA, "Tesla", tesla_data(control="charger", control_entity=None, charge_power=11.0)),
        vehicle_sub(SKODA, "Skoda", skoda),
        options=options or GUARD,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    household = entry.runtime_data
    for vid in (TESLA, SKODA):
        await household.async_set_vehicle(vid, {"continuous": True, "target_soc": 90})
    await settle(hass, freezer)
    return entry


def _starts(entry: MockConfigEntry, name: str) -> list[Any]:
    return [
        e
        for e in entry.runtime_data.events.since()
        if e["kind"] == "current" and e["vehicle"] == name and e["amps"] >= 6
    ]


@pytest.mark.parametrize("options", [GUARD, LIMIT], ids=["guard", "limit"])
async def test_a_car_the_charger_started_on_plug_in_waits_for_its_own_period(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls, options: dict[str, Any]
) -> None:
    entry = await _home(hass, now, freezer, options)
    household = entry.runtime_data
    skoda = household.vehicles[SKODA]
    # Plugged in: the Zaptec starts it at once, and the car's cloud says "charging" for a few minutes after the pause.
    hass.states.async_set(SKODA_CABLE, "on")
    hass.states.async_set(SKODA_CHARGING, "on")
    await settle(hass, freezer)
    for minute in range(30):
        if minute == 4:
            hass.states.async_set(SKODA_CHARGING, "off")
        await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert skoda.plan is not None and skoda.plan.segments
    first = skoda.plan.segments[0]["start"]
    assert first > now + timedelta(hours=2), f"its period, not now: {skoda.plan.segments}"
    assert skoda.decision.control == "pause"
    assert not _starts(entry, "Skoda"), "not started before its period"
    assert hass.states.get("input_number.garage_current").state in ("0.0", "0")


async def test_a_car_in_its_own_period_still_finishes_first(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """Rule 29 as before: charging in its period with its sensor behind, it is still "charging now"."""
    entry = await _home(hass, now, freezer)
    household = entry.runtime_data
    supply = household.supply
    skoda = household.vehicles[SKODA]
    hass.states.async_set(SKODA_CABLE, "on")
    await settle(hass, freezer)
    assert skoda.plan is not None and skoda.plan.segments
    own = skoda.plan.segments[0]
    # Into its period: the car says it charges, as EV Planner let it.
    hass.states.async_set(SKODA_CHARGING, "on")
    await move(hass, freezer, own["start"] + timedelta(minutes=5))
    shared = supply.shared_car(skoda, dt_util.now())
    assert shared is not None and shared.finishing


async def test_in_the_slot_the_joint_plan_gave_it_the_cars_own_report_still_counts(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """The sensor branch of rule 29: in its joint-plan slot, its decision a moment not "charge", the car charging."""
    entry = await _home(hass, now, freezer)
    household = entry.runtime_data
    skoda = household.vehicles[SKODA]
    hass.states.async_set(SKODA_CABLE, "on")
    await settle(hass, freezer)
    assert skoda.plan is not None and skoda.plan.segments
    await move(hass, freezer, skoda.plan.segments[0]["start"] + timedelta(minutes=5))
    hass.states.async_set(SKODA_CHARGING, "on")
    await hass.async_block_till_done()
    skoda.decision = replace(skoda.decision, control="pause")
    shared = household.supply.shared_car(skoda, dt_util.now())
    assert shared is not None and shared.finishing
