"""Warmth from the charger while the car preconditions (PLANREGLER.md, rule 26; 2.5.2b29, GitHub #57).

The owner's night 12/12: the week plan's target 67 %, the Tesla's own limit 100 %. At the target the charger was
switched off (the car would charge on to 100 %), so the preconditioning at 07.45 ran on the battery.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall

from .conftest import (
    CABLE,
    CHARGE_SWITCH,
    NIGHT,
    TESLA,
    SwitchCalls,
    charger_sub,
    entry_with,
    set_prices,
    set_tesla,
    settle,
    tesla_data,
    vehicle_sub,
)

LIMIT = "input_number.tesla_limit"
CLIMATE = "input_boolean.tesla_climate"


async def _setup(
    hass: HomeAssistant,
    now: datetime,
    freezer: FrozenDateTimeFactory,
    *,
    soc: float = 70,
    limit: float = 100,
    limit_entity: str = LIMIT,
    settable: bool = True,
) -> tuple[Any, Any, list[float]]:
    sent: list[float] = []

    async def record(call: ServiceCall) -> None:
        sent.append(call.data["value"])
        hass.states.async_set(call.data["entity_id"], str(call.data["value"]), {"min": 50, "max": 100, "step": 1})

    if settable:
        hass.services.async_register("input_number", "set_value", record)
        hass.states.async_set(limit_entity, str(limit), {"min": 50, "max": 100, "step": 1})
    else:
        hass.states.async_set(limit_entity, str(limit))
    set_prices(hass, now, NIGHT)
    set_tesla(hass, soc=soc)
    hass.states.async_set(CLIMATE, "off")
    entry = entry_with(
        charger_sub(), vehicle_sub(TESLA, "Tesla", tesla_data(target_entity=limit_entity, climate_entity=CLIMATE))
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    tesla = household.vehicles[TESLA]
    # The week plan's 67 % as the owner had it: a target under the car's own limit (here a trip's, without Insight).
    await household.async_set_trip(TESLA, "morning", target=soc)
    await household.async_set_vehicle(TESLA, {"preheat_grid": True})
    await settle(hass, freezer)
    return household, tesla, sent


def _on(switches: SwitchCalls) -> bool | None:
    mine = [call for call in switches.calls if call[1] == CHARGE_SWITCH]
    return mine[-1][0] == "turn_on" if mine else None


async def test_preconditioning_at_the_target_under_the_cars_limit_sets_it_down_and_back(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    household, tesla, sent = await _setup(hass, now, freezer)
    assert tesla.target == 70 and tesla.decision.reason == "full" and _on(switches) is not True
    assert sent == []
    # The climate starts (in the app, by a schedule or by EV Planner): the limit at its level, the charger on.
    hass.states.async_set(CLIMATE, "on")
    await settle(hass, freezer)
    assert tesla.decision.reason == "preheat" and _on(switches) is True
    assert sent == [70] and tesla.settings["preheat_limit_from"] == {"from": 100, "to": 70}
    # The car's limit is not taken for a new target, and the target is the same.
    assert tesla.target == 70 and tesla.car_limit == 100
    # Once more: nothing sent again.
    await settle(hass, freezer)
    assert sent == [70]
    # The climate stops: the charger off as before, the limit back.
    hass.states.async_set(CLIMATE, "off")
    await settle(hass, freezer)
    assert tesla.decision.reason == "full" and _on(switches) is False
    assert sent == [70, 100] and tesla.settings.get("preheat_limit_from") is None
    # Off: the battery warms it, and the percent it takes does not start the car while it does.
    await household.async_set_vehicle(TESLA, {"preheat_grid": False})
    hass.states.async_set(CLIMATE, "on")
    await settle(hass, freezer)
    assert tesla.decision.reason == "full" and sent == [70, 100]
    hass.states.async_set("sensor.tesla_battery", "69", {"unit_of_measurement": "%"})
    await settle(hass, freezer)
    assert tesla.decision.control == "pause"


async def test_a_limit_changed_in_the_car_while_it_preconditions_stays(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    household, tesla, sent = await _setup(hass, now, freezer)
    hass.states.async_set(CLIMATE, "on")
    await settle(hass, freezer)
    assert sent == [70]
    # Set to 90 % in the app meanwhile: not set down again, and not put back afterwards.
    hass.states.async_set(LIMIT, "90", {"min": 50, "max": 100, "step": 1})
    await settle(hass, freezer)
    assert sent == [70] and tesla.decision.reason == "full"
    hass.states.async_set(CLIMATE, "off")
    await settle(hass, freezer)
    assert sent == [70] and tesla.settings.get("preheat_limit_from") is None
    assert household.hass.states.get(LIMIT).state == "90"


async def test_a_car_whose_limit_cannot_be_set_charges_only_when_allowed(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    household, tesla, sent = await _setup(hass, now, freezer, limit_entity="sensor.tesla_limit", settable=False)
    hass.states.async_set(CLIMATE, "on")
    await settle(hass, freezer)
    # It would charge on to 100 %: the battery warms it, as before.
    assert tesla.decision.reason == "full" and _on(switches) is not True
    await household.async_set_vehicle(TESLA, {"preheat_charge": True})
    await settle(hass, freezer)
    assert tesla.decision.reason == "preheat" and _on(switches) is True
    # A car at its own limit takes only the warmth, without the permission.
    hass.states.async_set("sensor.tesla_limit", "70")
    await settle(hass, freezer)
    await household.async_set_vehicle(TESLA, {"preheat_charge": False})
    await settle(hass, freezer)
    assert tesla.decision.reason in ("preheat", "keep_on") and _on(switches) is True
    assert sent == []


async def test_the_limit_goes_back_when_the_car_is_unplugged_mid_preconditioning(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    _household, tesla, sent = await _setup(hass, now, freezer)
    hass.states.async_set(CLIMATE, "on")
    await settle(hass, freezer)
    assert sent == [70]
    hass.states.async_set(CABLE, "off")
    await settle(hass, freezer)
    assert tesla.decision.reason == "unplugged"
    assert sent == [70, 100] and tesla.settings.get("preheat_limit_from") is None
