"""The supply guard's currents are EVP's own to the new car recognition (2.5.2b33; model A6, K4).

With "Ny bil-genkendelse" on, the model pauses a charger whose switch ends the session by 0 A on its current. The
supply guard turns the same current: up when there is room, down (or to 0 A) for the house. Before 2.5.2b33 the model
was not told: a step the guard wrote over its 0 A looked like somebody else starting the car, and the guard's own 0 A
like a charger that gave nothing.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest

from custom_components.ev_household_planner.pairing import Recognition

from .conftest import (
    CARPORT,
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

NUMBER = "input_number.carport_maximum_current"
POWER = "sensor.carport_power"


def _kw(hass: HomeAssistant, value: float) -> None:
    hass.states.async_set(POWER, str(value), {"unit_of_measurement": "kW"})


async def _setup(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, monkeypatch: pytest.MonkeyPatch, *, told: bool
) -> Any:
    """A Tesla at an OCPP charger (its "off" ends the session; the pause is 0 A on its current), recognition on."""
    if not told:
        # As before 2.5.2b33: the model is not told of the guard's currents.
        monkeypatch.setattr(Recognition, "guard", lambda *_args, **_kwargs: None)
    switch = (
        er.async_get(hass)
        .async_get_or_create("switch", "ocpp", "cp1_charge_control", suggested_object_id="carport_charge_control")
        .entity_id
    )

    async def record(call: ServiceCall) -> None:
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]), {"min": 0, "max": 16})

    hass.services.async_register("input_number", "set_value", record)
    hass.states.async_set(switch, "on")
    hass.states.async_set(NUMBER, "16", {"min": 0, "max": 16})
    hass.states.async_set(CHARGER_CAR, "on")
    _kw(hass, 0)
    set_prices(hass, now, NIGHT)
    set_tesla(hass, cable=True)
    entry = entry_with(
        charger_sub(
            carport_data(switch_entity=switch, current_entity=NUMBER, connected_entity=CHARGER_CAR, power_entity=POWER)
        ),
        vehicle_sub(TESLA, "Tesla", tesla_data(control="charger", control_entity=None)),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    household = entry.runtime_data
    await household.async_update_settings({"recognition": True})
    await settle(hass, freezer)
    for _ in range(4):
        await move(hass, freezer, dt_util.now() + timedelta(seconds=30))
    return household


def _amps(hass: HomeAssistant) -> float:
    return float(hass.states.get(NUMBER).state)


@pytest.mark.parametrize("told", [True, False])
async def test_a_guard_step_over_the_models_0_a_pause_is_evps_own_and_the_pause_is_sent_again(
    hass: HomeAssistant,
    now: datetime,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    monkeypatch: pytest.MonkeyPatch,
    told: bool,
) -> None:
    household = await _setup(hass, now, freezer, monkeypatch, told=told)
    charger = household.chargers[CARPORT]
    model = household.recognition.model
    # The plan waits for the night: the model holds the charger at 0 A.
    assert charger.occupant == TESLA or household.recognition.charger(CARPORT).get("occupant") == TESLA
    assert model.sent.get((CARPORT, "pause")) == "off" and charger.held and _amps(hass) == 0.0
    # The guard turns the same current up (it has room): EVP's own lever, not somebody starting the car.
    supply = household.supply
    await supply._async_set(NUMBER, 10.0, dt_util.now(), "raise", "Tesla", "car")
    _kw(hass, 6.9)
    for _ in range(6):
        await move(hass, freezer, dt_util.now() + timedelta(seconds=20))
    if told:
        assert any(cmd[1] == (CARPORT, "guard") and cmd[2] == "on" for cmd in model.cmds)
        # The pause EVP holds is sent again (K4): the charger is at 0 A, still the Tesla's, nothing handed back.
        assert _amps(hass) == 0.0
        assert model.sent.get((CARPORT, "pause")) == "off"
        assert household.recognition.charger(CARPORT).get("hands_off") is not True
    else:
        # Before: the model did not know; it took the energy for somebody else's start and gave its pause back, and
        # the car charged against its plan.
        assert _amps(hass) > 0


async def test_the_guards_0_a_is_no_charger_that_gives_nothing(
    hass: HomeAssistant,
    now: datetime,
    freezer: FrozenDateTimeFactory,
    switches: SwitchCalls,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The car charges now (charge now). The guard holds the charger at 0 A for the house for a while: the model takes
    that as EVP's own stop. The Tesla stays the car in the charger, and its plan (charge) is not handed back."""
    household = await _setup(hass, now, freezer, monkeypatch, told=True)
    await household.async_set_vehicle(TESLA, {"mode": "charge_now"})
    for _ in range(4):
        await move(hass, freezer, dt_util.now() + timedelta(seconds=30))
    model = household.recognition.model
    assert _amps(hass) >= 6
    _kw(hass, 11.0)
    for _ in range(4):
        await move(hass, freezer, dt_util.now() + timedelta(seconds=30))
    occupant = household.recognition.charger(CARPORT).get("occupant")
    assert occupant == TESLA
    # Today's 0 A before the recognition was turned on was lifted by EVP's start: no stale "EVP holds off".
    assert model.guard.get(CARPORT) != 0 and not model._evp_off(CARPORT)
    await household.supply._async_set(NUMBER, 0.0, dt_util.now(), "cut", "Tesla", "car")
    _kw(hass, 0.0)
    for _ in range(10):
        await move(hass, freezer, dt_util.now() + timedelta(seconds=30))
    assert model.guard.get(CARPORT) == 0.0
    assert model._evp_off(CARPORT)
    assert household.recognition.charger(CARPORT).get("occupant") == TESLA
    assert household.recognition.charger(CARPORT).get("hands_off") is not True
    # The guard lifts it: EVP's own start again.
    await household.supply._async_set(NUMBER, 16.0, dt_util.now(), "rest", "Tesla", "car")
    assert model.guard.get(CARPORT) is None
    assert any(cmd[1] == (CARPORT, "guard") and cmd[2] == "on" for cmd in model.cmds)
