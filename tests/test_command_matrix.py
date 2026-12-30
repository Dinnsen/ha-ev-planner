"""Every kind of charger lever, with and without a fuse limit and the guard, through a night (2.5.2b35).

A tester, EVP-UXAM: two parts of EV Planner set a Zaptec's current 0 A and 16 A in turn for eight hours. No test had a
Zaptec at a place with a fuse limit. Here every lever meets every supply setting and both kinds of car control, and a
small world answers what EV Planner sends: the car charges when its charger and its own switch let it, its charger's
meter shows it, its battery fills, the house switches a kettle on. ``command_guard`` (conftest) fails a run that sends
one entity back and forth; each run also checks that the car ends the night charged and that nothing was logged as an
error.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import (
    CABLE,
    CARPORT,
    CHARGE_SWITCH,
    CHARGING,
    NIGHT,
    SOC,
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

METER = "sensor.house_current"
POWER = "sensor.carport_power"
CURRENT = "input_number.carport_current"
SUPPLY = {
    "none": {},
    "limit": {"supply_limit": 25, "supply_phases": "3"},
    "guard": {"supply_limit": 25, "supply_phases": "3", "supply_meter": [METER], "supply_guard": True},
}
LEVERS = ["switch", "zaptec", "ocpp", "easee", "current"]


class World:
    """What the car, its charger and the house do with what EV Planner sends."""

    def __init__(self, hass: HomeAssistant, lever: str, car_switch: bool) -> None:
        self.hass = hass
        self.lever = lever
        self.car_switch = car_switch
        self.soc = 40.0
        self.cable = True
        self.kettle = False
        self.switch: str | None = None
        self.current: str | None = None
        reg = er.async_get(hass)
        if lever == "switch":
            self.switch = "switch.carport"
        elif lever == "zaptec":
            self.switch = reg.async_get_or_create(
                "switch", "zaptec", "z1_mode", suggested_object_id="carport_z"
            ).entity_id
            self.current = CURRENT
        elif lever == "ocpp":
            self.switch = reg.async_get_or_create(
                "switch", "ocpp", "cp1_cc", suggested_object_id="carport_cc"
            ).entity_id
            self.current = CURRENT
        elif lever == "easee":
            self.switch = "switch.carport"
            entry = MockConfigEntry(domain="easee")
            entry.add_to_hass(hass)
            device = dr.async_get(hass).async_get_or_create(
                config_entry_id=entry.entry_id, identifiers={("easee", "E1")}
            )
            self.easee_device = device.id
            self.current = reg.async_get_or_create(
                "sensor",
                "easee",
                "E1_dynamic_charger_limit",
                device_id=device.id,
                config_entry=entry,
                suggested_object_id="carport_dynamic_charger_limit",
            ).entity_id
            hass.services.async_register("easee", "set_charger_dynamic_limit", self._easee)
        elif lever == "current":
            self.current = CURRENT
        if self.switch:
            hass.states.async_set(self.switch, "on")
        if self.current:
            hass.states.async_set(self.current, "16", {"min": 0, "max": 16})
        hass.services.async_register("input_number", "set_value", self._number)

    async def _number(self, call: ServiceCall) -> None:
        self.hass.states.async_set(call.data[ATTR_ENTITY_ID], str(call.data["value"]), {"min": 0, "max": 16})

    async def _easee(self, call: ServiceCall) -> None:
        assert self.current is not None
        self.hass.states.async_set(self.current, str(call.data["current"]))

    def charger_data(self) -> dict[str, Any]:
        data: dict[str, Any] = {"power_entity": POWER}
        if self.switch:
            data["switch_entity"] = self.switch
        if self.current:
            data["current_entity"] = self.current
        return carport_data(**data)

    def car_data(self) -> dict[str, Any]:
        return tesla_data(
            control="charger",
            control_entity=CHARGE_SWITCH if self.car_switch else None,
        )

    def amps(self) -> float:
        if not self.cable or self.soc >= 80:
            return 0.0
        if self.switch and self.hass.states.get(self.switch).state != "on":
            return 0.0
        if self.car_switch and self.hass.states.get(CHARGE_SWITCH).state != "on":
            return 0.0
        if self.current:
            try:
                amps = float(self.hass.states.get(self.current).state)
            except ValueError:
                amps = 16.0
            return amps if amps >= 6 else 0.0
        return 16.0

    def step(self, minutes: float) -> None:
        """The car charges at what it is let, its battery fills, and the sensors say so."""
        amps = self.amps()
        kw = amps * 3 * 230 / 1000
        self.soc = min(80.0, self.soc + kw * minutes / 60 * 0.9 / 60 * 100)
        house = 3.0 + (12.0 if self.kettle else 0.0)
        self.hass.states.async_set(SOC, f"{self.soc:.1f}", {"unit_of_measurement": "%"})
        self.hass.states.async_set(CABLE, "on" if self.cable else "off")
        self.hass.states.async_set(CHARGING, "on" if amps else "off")
        self.hass.states.async_set(POWER, f"{kw:.2f}", {"unit_of_measurement": "kW"})
        self.hass.states.async_set(METER, f"{house + amps:.1f}", {"unit_of_measurement": "A"})


async def _night(
    hass: HomeAssistant,
    now: datetime,
    freezer: FrozenDateTimeFactory,
    lever: str,
    supply: str,
    car_switch: bool,
    recognition: bool = False,
) -> tuple[MockConfigEntry, World]:
    world = World(hass, lever, car_switch)
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=40, switch=True)
    world.step(0)
    options: dict[str, Any] = dict(SUPPLY[supply])
    entry = entry_with(
        charger_sub(world.charger_data()), vehicle_sub(TESLA, "Tesla", world.car_data()), options=options
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    if lever == "easee":
        await entry.runtime_data.async_update_settings({"pause_by_current": [CARPORT]})
    if recognition:
        await entry.runtime_data.async_update_settings({"recognition": True})
    await settle(hass, freezer)
    household = entry.runtime_data
    start = dt_util.now()
    for step in range(0, 12 * 60, 3):
        moment = start + timedelta(minutes=step)
        world.kettle = step % 90 in range(30, 39)  # the kettle, now and then
        if step == 40:
            await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
        if step == 70:
            await household.async_set_vehicle(TESLA, {"mode": "smart"})
        if step == 100:
            world.cable = False  # out for an errand
        if step == 130:
            world.cable = True
        world.step(3)
        await move(hass, freezer, moment)
    return entry, world


@pytest.mark.parametrize("recognition", [False, True], ids=["today", "recognition"])
@pytest.mark.parametrize("car_switch", [False, True], ids=["no_car_switch", "car_switch"])
@pytest.mark.parametrize("supply", list(SUPPLY))
@pytest.mark.parametrize("lever", LEVERS)
async def test_a_night_with_every_lever_and_supply(
    hass: HomeAssistant,
    now: datetime,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    caplog: pytest.LogCaptureFixture,
    lever: str,
    supply: str,
    car_switch: bool,
    recognition: bool,
) -> None:
    caplog.set_level(logging.WARNING, logger="custom_components.ev_household_planner")
    entry, world = await _night(hass, now, freezer, lever, supply, car_switch, recognition)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    errors = [r for r in caplog.records if r.levelno >= logging.ERROR and r.name.startswith("custom_components")]
    assert not errors, [r.getMessage() for r in errors]
    pauseable = not (lever in ("zaptec", "ocpp") and not world.current and not car_switch)
    if pauseable:
        assert world.soc >= 79.5, f"not charged by morning: {world.soc:.0f} % ({tesla.decision})"
    # Nothing is left held at 0 A once the car is full and the night is over.
    if world.current and world.soc >= 79.5 and tesla.decision.control != "pause":
        assert not household.chargers[CARPORT].held
