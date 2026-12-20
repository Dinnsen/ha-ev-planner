"""The car's phases are learned only from its charger's own starts, three alike (rule 32, GitHub #60, 2.5.2b31).

korsgaard, 16/12 00:01:24: the DEFA charger had given the Nissan Micra a steady 6.5 kW for a long time. At midnight
something in the house started on L1 (+6 A, L2 and L3 flat), while the car's cloud said it began to charge, and the
car's own (low) power reading was taken for what it drew: the car was learned as one phase. The joint plan then gave
it 16 A on one phase (3.7 kW, a third of what it takes), started in the dear hours and said it could not reach 90 %,
and the car's current on L2 and L3 was learned as the house's.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.const import STORAGE_KEY
from custom_components.ev_household_planner.supply import amps_for

from .conftest import (
    CHARGING,
    NIGHT,
    TESLA,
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

L1, L2, L3 = "sensor.house_l1", "sensor.house_l2", "sensor.house_l3"
CHARGER_KW = "sensor.carport_power"
CAR_KW = "sensor.micra_power"
OPTIONS = {
    "supply_limit": 35,
    "supply_phases": "3",
    "supply_meter": [L1, L2, L3],
    "supply_margin": 1,
    "supply_reserve": 6,
}


def _entry(charger_power: float = 11.0, charger_meter: bool = True) -> MockConfigEntry:
    meter = {"power_entity": CHARGER_KW} if charger_meter else {}
    return entry_with(
        charger_sub(carport_data(power=charger_power, **meter)),
        vehicle_sub(TESLA, "Micra", tesla_data(power_entity=CAR_KW, charge_power=11.0, battery_capacity=52.0)),
        options=OPTIONS,
    )


def _meters(hass: HomeAssistant, l1: float, l2: float, l3: float) -> None:
    for entity, value in ((L1, l1), (L2, l2), (L3, l3)):
        hass.states.async_set(entity, str(value), {"unit_of_measurement": "A"})


def _power(hass: HomeAssistant, entity: str, value: float) -> None:
    hass.states.async_set(entity, str(value), {"unit_of_measurement": "kW"})


async def _setup(hass: HomeAssistant, freezer: FrozenDateTimeFactory, entry: MockConfigEntry) -> Any:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    return entry.runtime_data


async def _start(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, supply: Any, kw_value: float, rise: list[float]
) -> None:
    """One start the charger shows: nothing for a while, then all it gives, and the meters up by ``rise``."""
    house = [4.0, 3.0, 2.5]
    _power(hass, CHARGER_KW, 0.0)
    _meters(hass, *house)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    _meters(hass, *house)
    supply._learn_phases(dt_util.now())
    await move(hass, freezer, dt_util.now() + timedelta(seconds=5))
    _power(hass, CHARGER_KW, kw_value)
    _meters(hass, *(h + r for h, r in zip(house, rise, strict=True)))
    supply._learn_phases(dt_util.now())
    await move(hass, freezer, dt_util.now() + timedelta(seconds=70))
    _meters(hass, *(h + r for h, r in zip(house, rise, strict=True)))
    supply._learn_phases(dt_util.now())


@pytest.mark.parametrize("charger_meter", [False, True])
async def test_a_step_in_the_house_while_the_car_charges_on_teaches_no_phases(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, charger_meter: bool
) -> None:
    """korsgaard's midnight: the charger gives 6.5 kW all along (9.4 A on each phase); the car's cloud says it begins
    to charge, its own reading says 2 kW, and L1 goes up 6.2 A from the house. Before 2.5.2b31 the car's 2 kW was the
    power looked for when the charger's meter was not the car's (16 A x 0.6 on one phase is less than 6.2 A): one
    phase on L1, believed at once. It is no start the charger shows: nothing is learned, with the charger's meter or
    without one, and the car is on the place's three phases."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=17, charging=False)
    _power(hass, CHARGER_KW, 6.5)
    _power(hass, CAR_KW, 2.0)
    _meters(hass, 10.2, 9.6, 9.8)
    household = await _setup(hass, freezer, _entry(charger_meter=charger_meter))
    supply = household.supply
    micra = household.vehicles[TESLA]
    for _ in range(3):
        supply._learn_phases(dt_util.now())
        await move(hass, freezer, dt_util.now() + timedelta(seconds=20))
        # The car's cloud says it charges, and the house steps up on L1 at the meters' next reading.
        hass.states.async_set(CHARGING, "on")
        await hass.async_block_till_done()
        _meters(hass, 16.4, 9.6, 9.8)
        await hass.async_block_till_done()
        supply._learn_phases(dt_util.now())
        for _step in range(4):
            await move(hass, freezer, dt_util.now() + timedelta(seconds=30))
            _meters(hass, 16.4, 9.6, 9.8)
            supply._learn_phases(dt_util.now())
        hass.states.async_set(CHARGING, "off")
        _meters(hass, 10.2, 9.6, 9.8)
        await move(hass, freezer, dt_util.now() + timedelta(minutes=20))
    assert micra.phases_seen is None
    assert supply.car_phases(micra) == 3
    assert not any(item["kind"] == "phases_seen" for item in household.events.items)


async def test_three_starts_the_charger_shows_alike_are_believed(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """Three real starts on three phases (11 kW: 16 A on each) give three phases. A car on one phase (a plug-in hybrid,
    3.68 kW, 16 A on L2) is believed to charge on one only at the third start alike: until then the place's three."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=17)
    _power(hass, CHARGER_KW, 0.0)
    _power(hass, CAR_KW, 0.0)
    _meters(hass, 4.0, 3.0, 2.5)
    household = await _setup(hass, freezer, _entry())
    supply = household.supply
    micra = household.vehicles[TESLA]
    for count in (1, 2, 3):
        await _start(hass, freezer, supply, 11.0, [16.0, 15.8, 16.1])
        assert micra.phases_seen == {"phases": 3, "phase": None, "count": count, "by": "charger"}
    assert supply.seen_phases(micra) == micra.phases_seen
    assert supply.car_phases(micra) == 3

    one = amps_for(3.68, 1)
    for count in (1, 2):
        await _start(hass, freezer, supply, 3.68, [0.1, one, 0.0])
        assert micra.phases_seen == {"phases": 1, "phase": 1, "count": count, "by": "charger"}
        assert supply.seen_phases(micra) is None
        assert supply.car_phases(micra) == 3, "not before the third start alike"
    await _start(hass, freezer, supply, 3.68, [0.1, one, 0.0])
    assert supply.car_phases(micra) == 1
    assert supply.car_phase(micra) == 1
    told = [item for item in household.events.items if item["kind"] == "phases_seen"]
    assert [(item["phases"], item.get("phase")) for item in told] == [(3, None), (1, 1)], "said when believed"


async def test_a_car_is_never_given_more_phases_than_its_charger(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """A 3.7 kW charger has one phase: a car set to three, or seen on three at another charger, charges on one there,
    and nothing about the car is learned at it."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=17)
    _power(hass, CHARGER_KW, 0.0)
    _meters(hass, 4.0, 3.0, 2.5)
    household = await _setup(hass, freezer, _entry(charger_power=3.7))
    supply = household.supply
    micra = household.vehicles[TESLA]
    micra.phases_seen = {"phases": 3, "phase": None, "count": 5, "by": "charger"}
    assert supply.car_phases(micra) == 1
    await household.async_set_vehicle(TESLA, {"phases": "3"})
    await settle(hass, freezer)
    assert supply.car_phases(micra) == 1
    await _start(hass, freezer, supply, 3.68, [16.0, 0.0, 0.0])
    assert micra.phases_seen == {"phases": 3, "phase": None, "count": 5, "by": "charger"}, "nothing learned"


async def test_the_house_is_the_meters_less_the_car_on_each_phase_it_charges_on(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory
) -> None:
    """The car's 6.5 kW is 9.4 A on each of L1-L3, and is taken off all three. With the one phase seen before 2.5.2b31
    (L1, once) it was 28 A off L1 alone, and its 9.4 A on L2 and L3 was learned as the house's (15-21 A at night)."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=17, charging=True)
    car = amps_for(6.5, 3)
    house = [4.0, 3.0, 2.5]
    _power(hass, CHARGER_KW, 6.5)
    _power(hass, CAR_KW, 6.5)
    _meters(hass, *(h + car for h in house))
    household = await _setup(hass, freezer, _entry())
    supply = household.supply
    micra = household.vehicles[TESLA]
    # What 2.5.2b28 saw at midnight on 16/12: kept, not believed.
    micra.phases_seen = {"phases": 1, "phase": 0, "count": 1}
    assert supply.car_phases(micra) == 3
    channels = supply.channels(dt_util.now())
    per = supply._house_phases(channels)
    assert per is not None
    loads, drawn = per
    assert [round(value, 1) for value in drawn] == [round(car, 1)] * 3
    assert [round(value, 1) for value in loads] == house
    assert round(supply.house_now(channels), 1) == 4.0
    # The hour learned for the forecast is the house's, not the car's.
    hour = dt_util.now().replace(minute=0, second=0, microsecond=0)
    supply.forecast.samples.clear()
    supply.sample(hour + timedelta(minutes=10))
    supply.sample(hour + timedelta(minutes=40))
    await move(hass, freezer, hour + timedelta(hours=1, seconds=5))
    _meters(hass, *(h + car for h in house))
    supply.sample(dt_util.now())
    learned = [value for values in supply.forecast.samples.values() for value in values]
    assert learned and all(abs(value - 4.0) < 0.2 for value in learned), learned


def _stored(entry: MockConfigEntry, settings: dict[str, Any], seen: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "version": 1,
        "minor_version": 1,
        "key": STORAGE_KEY.format(entry_id=entry.entry_id),
        "data": {
            "settings": {"learning_on": True, "messages_defaults_kept": True, "plug_states_added": True, **settings},
            "vehicles": {TESLA: {"phases_seen": seen}},
            "supply_forecast": {"23n": [15.9, 16.2], "00c": [17.1], "01c": [21.3], "12n": [3.1, 2.9]},
        },
    }


async def test_the_forecast_learned_with_one_phase_too_few_is_cleared_once_and_nothing_else(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, hass_storage: dict[str, Any]
) -> None:
    """A household from before 2.5.2b31 whose car on Auto was seen on one phase: the forecast of the place with a meter
    on each phase is learned anew, once. What was seen, the settings and the car's setup are kept."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=17)
    _power(hass, CHARGER_KW, 0.0)
    _meters(hass, 4.0, 3.0, 2.5)
    old = {"phases": 1, "phase": 0, "count": 1}
    entry = _entry()
    hass_storage[STORAGE_KEY.format(entry_id=entry.entry_id)] = _stored(entry, {"kept_value": 7}, old)
    household = await _setup(hass, freezer, entry)
    assert household.supply.forecast.samples == {}
    assert household.settings["phases_forecast_cleared"] is True
    assert household.settings["kept_value"] == 7
    assert household.vehicles[TESLA].phases_seen == old, "kept, not believed"
    assert household.supply.car_phases(household.vehicles[TESLA]) == 3


async def test_the_forecast_is_kept_once_cleared_and_where_no_car_was_seen_on_one_phase(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, hass_storage: dict[str, Any]
) -> None:
    """Done once: with the marker the forecast is kept. Without a car seen on one phase (or with the phases set by
    hand, so what was seen was never used) there was nothing wrong to clear."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=17)
    _power(hass, CHARGER_KW, 0.0)
    _meters(hass, 4.0, 3.0, 2.5)
    cases: list[tuple[dict[str, Any], dict[str, Any] | None]] = [
        ({"phases_forecast_cleared": True}, {"phases": 1, "phase": 0, "count": 1}),
        ({}, {"phases": 3, "phase": None, "count": 2}),
        ({}, None),
    ]
    for settings, seen in cases:
        entry = _entry()
        hass_storage[STORAGE_KEY.format(entry_id=entry.entry_id)] = _stored(entry, settings, seen)
        household = await _setup(hass, freezer, entry)
        assert household.supply.forecast.samples["23n"] == [15.9, 16.2], (settings, seen)
        assert household.settings["phases_forecast_cleared"] is True
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()


async def test_phases_set_by_hand_keep_the_forecast(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, hass_storage: dict[str, Any]
) -> None:
    """A car with its phases set to 3 never used what was seen: the forecast is kept."""
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=17)
    _power(hass, CHARGER_KW, 0.0)
    _meters(hass, 4.0, 3.0, 2.5)
    entry = _entry()
    stored = _stored(entry, {}, {"phases": 1, "phase": 0, "count": 1})
    stored["data"]["vehicles"][TESLA]["settings"] = {"phases": "3"}
    hass_storage[STORAGE_KEY.format(entry_id=entry.entry_id)] = stored
    household = await _setup(hass, freezer, entry)
    assert household.supply.forecast.samples["23n"] == [15.9, 16.2]
