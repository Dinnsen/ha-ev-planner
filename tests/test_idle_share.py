"""A car told to charge that draws nothing gives its share of the supply to the others (2.5.2b38, Frank EVP-ZLBS).

Two cars behind a 25 A fuse, both told to charge at a low price at midnight: 11 A each. The Epiq, held at 80 % by the
car itself, drew nothing, yet kept its half all night; the Elroq charged at 11 A (6-7 kW) with room for 16 A.
A pause at 0 A is not sent again every 15 minutes either, while the charger shows it: a Zaptec counts each command.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .conftest import CHARGING, TESLA, SwitchCalls, move, settle
from .test_finish_begun import METER, SKODA, SKODA_CABLE, SKODA_CHARGING, _home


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
    # The Skoda starts after all: no longer idle, at once, and the room is shared again.
    hass.states.async_set(SKODA_CHARGING, "on")
    await _minutes(hass, freezer, 2, skoda_draws=True)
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
