"""A car told to charge that draws nothing gives its share of the supply to the others (2.5.2b38, EVP-ZLBS).

Two cars behind a 25 A fuse, both told to charge at a low price at midnight: 11 A each. One, held at 80 % by the car
itself, drew nothing, yet kept its half all night; the other charged at 11 A (6-7 kW) with room for 16 A.
A pause at 0 A is not sent again every 15 minutes either, while the charger shows it: a Zaptec counts each command.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from itertools import pairwise
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentryDataWithId
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import (
    CHARGING,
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
from .test_finish_begun import GARAGE, GUARD, METER, SKODA, SKODA_CABLE, SKODA_CHARGING, _home, _zaptec


def _amps(hass: HomeAssistant, entity: str) -> float:
    return float(hass.states.get(entity).state)


async def _minutes(hass: HomeAssistant, freezer: FrozenDateTimeFactory, n: int, *, skoda_draws: bool) -> None:
    for _minute in range(n):
        tesla = _amps(hass, "input_number.carport_current") if hass.states.get(CHARGING).state == "on" else 0.0
        skoda = _amps(hass, "input_number.garage_current") if skoda_draws else 0.0
        hass.states.async_set(METER, f"{3 + tesla + skoda:.1f}", {"unit_of_measurement": "A"})
        await move(hass, freezer, dt_util.now() + timedelta(minutes=1))


async def test_a_car_that_draws_nothing_gives_its_share_to_the_other_and_gets_it_back(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await _home(hass, now, freezer)
    household = entry.runtime_data
    hass.states.async_set(SKODA_CABLE, "on")
    await settle(hass, freezer)
    for vid in (TESLA, SKODA):
        await household.async_set_vehicle(vid, {"mode": "charge_now"})
    hass.states.async_set(CHARGING, "on")  # the Tesla charges; the Skoda does not (held by the car itself)
    await settle(hass, freezer)
    await _minutes(hass, freezer, 3, skoda_draws=False)
    shared = _amps(hass, "input_number.carport_current")
    assert shared <= 12, f"shared at first: {shared}"
    await _minutes(hass, freezer, 45, skoda_draws=False)
    supply = household.supply
    assert supply.idle(household.vehicles[SKODA], dt_util.now())
    assert _amps(hass, "input_number.garage_current") == 6, "the idle car is set to its least current, once"
    assert _amps(hass, "input_number.carport_current") == 16, "the other car gets the room (13 A without it)"
    idles = [e for e in household.events.since(now) if e["kind"] == "current" and e.get("why") == "idle"]
    assert len(idles) == 1
    # The Skoda starts after all: at its least current until it has drawn 10 minutes in one go (a car that tops up
    # now and then is not given its share and cut again each time), then the room is shared again.
    hass.states.async_set(SKODA_CHARGING, "on")
    await _minutes(hass, freezer, 2, skoda_draws=True)
    assert supply.idle(household.vehicles[SKODA], dt_util.now())
    await _minutes(hass, freezer, 10, skoda_draws=True)
    assert not supply.idle(household.vehicles[SKODA], dt_util.now())
    await _minutes(hass, freezer, 40, skoda_draws=True)
    total = _amps(hass, "input_number.carport_current") + _amps(hass, "input_number.garage_current")
    assert total + 3 <= 25, "under the fuse"
    assert _amps(hass, "input_number.garage_current") > 6, "it gets its share back"


async def test_one_car_alone_is_never_idle_while_it_draws(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await _home(hass, now, freezer)
    household = entry.runtime_data
    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)
    await _minutes(hass, freezer, 40, skoda_draws=False)
    assert not household.supply.idle(household.vehicles[TESLA], dt_util.now())
    assert not [e for e in household.events.since(now) if e["kind"] == "current" and e.get("why") == "idle"]


async def test_a_pause_at_0_a_shown_is_sent_again_only_once_an_hour(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await _home(hass, now, freezer)
    household = entry.runtime_data
    await _minutes(hass, freezer, 180, skoda_draws=False)
    pauses = [
        e
        for e in household.events.since(now)
        if e["kind"] == "current" and e.get("why") == "pause" and e.get("vehicle") == "Tesla"
    ]
    assert household.chargers[
        "carport_id" if "carport_id" in household.chargers else next(iter(household.chargers))
    ].held
    assert 1 <= len(pauses) <= 4, f"{len(pauses)} times 0 A in three hours"


async def test_a_car_that_tops_up_now_and_then_is_left_alone(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """The review of 2.5.2b38: drawing 5 minutes in every 30 gave both chargers a command each time."""
    entry = await _home(hass, now, freezer)
    household = entry.runtime_data
    hass.states.async_set(SKODA_CABLE, "on")
    await settle(hass, freezer)
    for vid in (TESLA, SKODA):
        await household.async_set_vehicle(vid, {"mode": "charge_now"})
    hass.states.async_set(CHARGING, "on")
    await settle(hass, freezer)
    await _minutes(hass, freezer, 50, skoda_draws=False)
    sent = len([e for e in household.events.since(now) if e["kind"] == "current"])
    for _cycle in range(6):
        hass.states.async_set(SKODA_CHARGING, "on")
        await _minutes(hass, freezer, 5, skoda_draws=True)
        hass.states.async_set(SKODA_CHARGING, "off")
        await _minutes(hass, freezer, 25, skoda_draws=False)
    later = [e for e in household.events.since(now) if e["kind"] == "current"][sent:]
    assert len(later) <= 2, [(e["vehicle"], e["amps"], e["why"]) for e in later]


async def test_plugged_in_again_it_starts_afresh(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await _home(hass, now, freezer)
    household = entry.runtime_data
    supply = household.supply
    hass.states.async_set(SKODA_CABLE, "on")
    await settle(hass, freezer)
    for vid in (TESLA, SKODA):
        await household.async_set_vehicle(vid, {"mode": "charge_now"})
    hass.states.async_set(CHARGING, "on")
    await _minutes(hass, freezer, 25, skoda_draws=False)
    assert supply.idle(household.vehicles[SKODA], dt_util.now())
    await household.async_set_vehicle(SKODA, {"mode": "smart"})
    hass.states.async_set(SKODA_CABLE, "off")
    await _minutes(hass, freezer, 2, skoda_draws=False)
    hass.states.async_set(SKODA_CABLE, "on")
    await household.async_set_vehicle(SKODA, {"mode": "charge_now"})
    await _minutes(hass, freezer, 1, skoda_draws=False)
    assert not supply.idle(household.vehicles[SKODA], dt_util.now()), "a fresh chance to start"


async def test_asked_to_start_while_idle_leaves_the_others_alone(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """The review of 2.5.2b38: the start path shared the room again for a car that tops up now and then."""
    entry = await _home(hass, now, freezer)
    household = entry.runtime_data
    supply = household.supply
    hass.states.async_set(SKODA_CABLE, "on")
    await settle(hass, freezer)
    for vid in (TESLA, SKODA):
        await household.async_set_vehicle(vid, {"mode": "charge_now"})
    hass.states.async_set(CHARGING, "on")
    await _minutes(hass, freezer, 50, skoda_draws=False)
    skoda = household.vehicles[SKODA]
    assert supply.idle(skoda, dt_util.now())
    sent = len([e for e in household.events.since(now) if e["kind"] == "current"])
    await supply.async_before_start(skoda, dt_util.now())
    later = [e for e in household.events.since(now) if e["kind"] == "current"][sent:]
    assert not [e for e in later if e["vehicle"] == "Tesla"], "the other car keeps its room"


async def test_two_cars_starting_at_once_each_start_at_their_share(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """2.5.2b39, the twin of a tester's household: two cars told to charge in the same minute. The first was started at
    16 A and turned down to its share a moment later, when the second started: a command too many for a Zaptec, and
    a moment over the share. Each now starts at its share."""
    entry = await _home(hass, now, freezer)
    household = entry.runtime_data
    hass.states.async_set(SKODA_CABLE, "on")
    await settle(hass, freezer)
    for entity in ("input_number.carport_current", "input_number.garage_current"):
        hass.states.async_set(entity, "0", {"min": 0, "max": 16})
    start = dt_util.now()
    real = household.async_recalculate

    async def later(**_kwargs: object) -> None:
        return None

    household.async_recalculate = later  # type: ignore[method-assign]
    for vid in (TESLA, SKODA):  # both in the same minute (as a plan's period starting for both)
        await household.async_set_vehicle(vid, {"mode": "charge_now"})
    household.async_recalculate = real  # type: ignore[method-assign]
    await household.async_recalculate(force=True)
    await settle(hass, freezer)
    sets = [
        (e.get("entity"), e.get("amps"))
        for e in household.events.since(start)
        if e["kind"] == "current" and e.get("amps") is not None
    ]
    for entity in ("input_number.carport_current", "input_number.garage_current"):
        values = [float(v) for ent, v in sets if ent == entity]
        assert values, f"{entity} was not started: {sets}"
        assert values[0] < 16, f"{entity} started at its full current: {sets}"
        assert all(b >= a for a, b in pairwise(values)), f"{entity} turned down after start: {sets}"


async def _metered_home(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, options: dict[str, Any] | None = None
) -> MockConfigEntry:
    """Two Zaptecs with their own power sensors (at 0 kW until a car draws), a 25 A fuse, the meter and the guard."""

    async def record(call: ServiceCall) -> None:
        hass.states.async_set(call.data[ATTR_ENTITY_ID], str(call.data["value"]), {"min": 0, "max": 16})

    hass.services.async_register("input_number", "set_value", record)
    cs, cc = _zaptec(hass, "carport")
    gs, gc = _zaptec(hass, "garage")
    for p in ("sensor.carport_power", "sensor.garage_power"):
        hass.states.async_set(p, "0", {"unit_of_measurement": "kW"})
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
        charger_sub(carport_data(switch_entity=cs, current_entity=cc, power_entity="sensor.carport_power")),
        ConfigSubentryDataWithId(
            data=carport_data(switch_entity=gs, current_entity=gc, power_entity="sensor.garage_power"),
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


@pytest.mark.parametrize(("house", "both"), [(3, True), (9, True), (14, False), (18, False)])
async def test_two_cars_at_once_with_room_for_one_the_second_waits(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls, house: float, both: bool
) -> None:
    """The review of 2.5.2b40: every car decided first, the second did not see the first start and both started at
    6 A into room for one (12 A in 10). Decided one at a time, the second waits when there is room only for one."""
    entry = await _metered_home(hass, now, freezer)
    household = entry.runtime_data
    hass.states.async_set(SKODA_CABLE, "on")
    hass.states.async_set(METER, str(house), {"unit_of_measurement": "A"})
    await settle(hass, freezer)
    for entity in ("input_number.carport_current", "input_number.garage_current"):
        hass.states.async_set(entity, "0", {"min": 0, "max": 16})
    real = household.async_recalculate

    async def later(**_kwargs: object) -> None:
        return None

    household.async_recalculate = later  # type: ignore[method-assign]
    for vid in (TESLA, SKODA):
        await household.async_set_vehicle(vid, {"mode": "charge_now"})
    household.async_recalculate = real  # type: ignore[method-assign]
    await household.async_recalculate(force=True)
    await settle(hass, freezer)
    told = [v for v in household.vehicles.values() if v.decision.control == "charge"]
    assert len(told) == (2 if both else 1), [(v.name, v.decision) for v in household.vehicles.values()]
    knob = {TESLA: "input_number.carport_current", SKODA: "input_number.garage_current"}
    amps = sum(float(hass.states.get(knob[v.vehicle_id]).state) for v in told)
    assert amps + house <= 25, f"over the fuse: {amps} A for the cars with {house} A in the house"


async def test_a_car_started_a_moment_ago_is_not_taken_off_the_meter_as_the_house(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """Rule 0 (the owner's approval 30/12, 2.5.2b44): the first car has just been started and draws nothing on
    the meter yet. Its current was taken off the meter's 3 A as the house's (0 A), and the two cars' shares were laid
    out on 25 A with no house: over the fuse until the guard turned them down (29/12: 14 A beside 10 A, 26 A on 25 A
    with Insight). The house is the reading less the chargers that draw."""
    entry = await _metered_home(hass, now, freezer)
    household = entry.runtime_data
    supply = household.supply
    hass.states.async_set(SKODA_CABLE, "on")
    await settle(hass, freezer)
    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    await settle(hass, freezer)
    hass.states.async_set("input_number.carport_current", "10", {"min": 0, "max": 16})
    hass.states.async_set("input_number.garage_current", "0", {"min": 0, "max": 16})
    hass.states.async_set(METER, "3", {"unit_of_measurement": "A"})
    for power in ("sensor.carport_power", "sensor.garage_power"):
        hass.states.async_set(power, "unavailable")  # no charger meter: a car is counted at its setting
    tesla, skoda = household.vehicles[TESLA], household.vehicles[SKODA]
    moment = dt_util.now()
    first = next(channel for channel in supply.channels(moment) if channel.vehicle is tesla)
    assert not supply._charges(tesla) and first.draw == first.value  # started, and not drawing on the meter yet
    found = supply._start_shares(skoda, moment)
    assert found is not None
    order, shares = found
    assert order[-1].vehicle is skoda and shares[-1] >= 6
    # Each is turned to its share as the second starts: with the house's 3 A they fit the 25 A (less the margin).
    assert 3 + sum(shares) <= 25, f"{shares} A for the cars with 3 A in the house"
