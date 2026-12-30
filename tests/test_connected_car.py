"""Which car is at which charger, for dashboards (2.5.2b34; a tester): the charger's "Connected car" and the car's status.

Only shown: both read the same answer the plans use, so they never say anything else than what is steered by.
The household with two cars that find their charger is in test_pairing.py.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.const import DOMAIN
from custom_components.ev_household_planner.websocket import panel_state

from .conftest import (
    CABLE,
    CHARGER_CAR,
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

CARPORT_CAR = "sensor.carport_connected_car"


def agrees(hass: HomeAssistant, household: Any) -> None:
    """The sensors say what the panel (and the plans) say, and no car is at two chargers."""
    state = panel_state(hass, household)
    seen: list[str] = []
    for charger in state["chargers"]:
        entity = f"sensor.{household.chargers[charger['id']].name.lower()}_connected_car"
        sensor = hass.states.get(entity)
        assert sensor is not None, entity
        occupant = charger["occupant"]
        if occupant in household.vehicles:
            assert sensor.state == household.vehicles[occupant].name
            assert sensor.attributes["vehicle_id"] == occupant
            seen.append(occupant)
    assert len(seen) == len(set(seen)), "a car at two chargers"
    for vehicle_id, vehicle in household.vehicles.items():
        status = hass.states.get(f"sensor.{vehicle.name.lower()}_status")
        at = [cid for cid, c in household.chargers.items() if household.pairing.occupant(c) == vehicle_id]
        assert status.attributes["charger_id"] == (at[0] if at else None)


async def test_a_car_at_a_charger_ev_planner_does_not_know_is_at_another_charger(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    set_prices(hass, now, NIGHT)
    set_tesla(hass, cable=False)
    hass.states.async_set(CHARGER_CAR, "off")
    entry = entry_with(
        charger_sub(carport_data(connected_entity=CHARGER_CAR)), vehicle_sub(TESLA, "Tesla", tesla_data())
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    hass.states.async_set(CABLE, "on")
    for _minute in range(6):
        await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert household.vehicles[TESLA].elsewhere is True
    status = hass.states.get("sensor.tesla_status")
    assert status.attributes["charger"] == "other" and status.attributes["charger_id"] is None
    assert hass.states.get(CARPORT_CAR).state == "none"
    # A car plugged in at the Carport now is another car: the Tesla's cable has not been out.
    hass.states.async_set(CHARGER_CAR, "on")
    await settle(hass, freezer)
    assert hass.states.get(CARPORT_CAR).state == "unknown_car"
    assert hass.states.get("sensor.tesla_status").attributes["charger"] == "other"
    agrees(hass, household)


async def test_only_shown_nothing_is_sent(
    hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """The Carport has no plug sensor: the Tesla is there by its own cable, and showing it sends no command."""
    household = init_integration.runtime_data
    before = list(switches.calls)
    sensor = hass.states.get(CARPORT_CAR)
    assert sensor is not None and sensor.state == "Tesla"
    await move(hass, freezer, dt_util.now() + timedelta(minutes=5))
    assert switches.calls == before
    agrees(hass, household)


async def test_a_charger_added_later_has_it_and_the_names_follow_the_language(
    hass: HomeAssistant, init_integration: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    hass.config_entries.async_add_subentry(
        init_integration,
        ConfigSubentry(data={"power": 3.7}, subentry_type="charger", title="Garage", unique_id=None),
    )
    await hass.async_block_till_done()
    await settle(hass, freezer)
    assert hass.states.get("sensor.garage_connected_car") is not None
    # The entity ids of what was there are kept.
    assert hass.states.get("sensor.carport_charger_control") is not None
    assert hass.states.get("sensor.tesla_status") is not None
    for language, expected in (
        ("da", ("Tilsluttet bil", "Ingen", "Anden lader")),
        ("en", ("Connected car", "None", "Other charger")),
    ):
        strings = await async_get_translations(hass, language, "entity", [DOMAIN])
        prefix = f"component.{DOMAIN}.entity.sensor."
        assert strings[f"{prefix}connected_car.name"] == expected[0]
        assert strings[f"{prefix}connected_car.state.none"] == expected[1]
        assert strings[f"{prefix}status.state_attributes.charger.state.other"] == expected[2]
