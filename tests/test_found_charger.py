"""A car whose charger is found each time, at a charger it shares (30/12, 2.5.2bNN; PLANREGLER.md, rule 2).

A household with three cars and two chargers: one car has its own, one has the other, and the third has no charger of
its own ("found each time") and uses the second car's. Steered by the week plan, the third car was planned as if it had
a charger of its own, so rule 2 and the evening question did not apply to it: its reminder at 18 took the cable from
the car in the charger every evening, and the week plan had that car charge in a night it never got (a week: 80 kWh
short, against 52 without Insight). The car is now at the charger it was found at the most in its last plug-ins.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentryDataWithId
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.const import CHARGER_AUTO, FOUND_AT_KEPT
from custom_components.ev_household_planner.vehicle import Vehicle

from .conftest import (
    CARPORT,
    MERCEDES,
    TESLA,
    NotifyCalls,
    carport_data,
    charger_sub,
    entry_with,
    mercedes_data,
    move,
    set_tesla,
    tesla_data,
    vehicle_sub,
)
from .test_insight import insight_of, night_prices, seed

GARAGE = "garage"


def found_car() -> Vehicle:
    return Vehicle("v3", "Bil 3", {"battery_capacity": 60, "charger": CHARGER_AUTO})


def test_the_charger_found_counts_once_for_each_plug_in_and_is_kept_over_a_restart() -> None:
    """The charger a car found each time was found at is counted once for each plug-in, and kept (the stored
    ``at_charger`` says the plug-in under way is counted already). A car with a charger of its own counts nothing."""
    car = found_car()
    car.connected, car.at_charger = True, CARPORT
    assert car.note_found()
    assert not car.note_found()  # the same plug-in
    car.connected, car.at_charger = False, None
    assert not car.note_found()
    car.connected, car.at_charger = True, CARPORT
    assert car.note_found()
    assert car.found_at == [CARPORT, CARPORT]
    again = found_car()
    again.load(car.to_store())
    assert again.found_at == [CARPORT, CARPORT]
    assert not again.note_found()  # the stored plug-in is not counted twice
    for _ in range(FOUND_AT_KEPT + 3):
        car.connected, car.at_charger = False, None
        car.note_found()
        car.connected, car.at_charger = True, GARAGE
        car.note_found()
    assert len(car.found_at) == FOUND_AT_KEPT
    own = Vehicle("v1", "Bil 1", {"charger": GARAGE})
    own.connected = True
    assert not own.note_found()
    assert own.found_at == []


def test_the_charger_it_uses_is_the_one_it_was_found_at_the_most() -> None:
    """The charger it uses: found at the most in its last plug-ins, the latest on a tie; a charger that is gone does
    not count. A car from before, with none counted: its last charges at home, by the charger's name. Nothing known (a
    new car): None, as before."""
    named = {CARPORT: SimpleNamespace(name="Carport"), GARAGE: SimpleNamespace(name="Garage")}
    car = found_car()
    assert car.usual_charger(named) is None
    car.found_at = [CARPORT, CARPORT, GARAGE, CARPORT, GARAGE]
    assert car.usual_charger(named) == CARPORT  # two days at the Garage while its car was away
    car.found_at = [CARPORT, GARAGE]
    assert car.usual_charger(named) == GARAGE  # a tie: the latest
    car.found_at = ["gone", "gone", CARPORT]
    assert car.usual_charger(named) == CARPORT
    car.found_at = []
    car.history = [
        {"charger": "Carport"},
        {"charger": None},
        {"charger": "Garage", "elsewhere": True},
        {"charger": "Carport"},
        {"charger": "Garage"},
    ]
    assert car.usual_charger(named) == CARPORT
    assert Vehicle("v1", "Bil 1", {"charger": GARAGE}).usual_charger(named) is None


def entry_found_each_time() -> MockConfigEntry:
    """The Tesla has the Carport; the Mercedes has no charger of its own and is found each time."""
    return entry_with(
        charger_sub(),
        vehicle_sub(TESLA, "Tesla", tesla_data()),
        vehicle_sub(MERCEDES, "Mercedes", mercedes_data(charger=CHARGER_AUTO)),
    )


async def start(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_steered_a_car_found_each_time_shares_the_charger_it_uses(
    hass: HomeAssistant, now: datetime, notify: NotifyCalls
) -> None:
    """Rule 2 (30/12, 2.5.2bNN). Steered by the week plan, a car whose charger is found each time shares the charger it
    uses with that charger's own car: the car in the charger keeps it, its reminder does not take the cable from that
    car (``plug_needed``), and the evening asks about the swap as at any shared charger. Without the week plan
    steering, and for a new car nobody knows the charger of, it is a charger of its own, as before (rule 0)."""
    entry = entry_found_each_time()
    night_prices(hass, now, 1.0, 3.0)
    set_tesla(hass, soc=80, cable=True)
    await start(hass, entry)
    planner = entry.runtime_data
    insight = insight_of(entry)
    mercedes = planner.vehicles[MERCEDES]
    await planner.async_update_settings(
        {"insight": True, "insight_notify": True, "insight_use": True, "phones": ["notify.mobile_app_phone"]}
    )
    seed(insight, now, kwh=20.0)
    await planner.async_set_vehicle(MERCEDES, {"manual_soc": 10})
    await hass.async_block_till_done()

    def groups() -> list[list[str]]:
        return sorted(sorted(vehicle.vehicle_id for vehicle in group) for group in insight.groups())

    # A new car: nobody knows which charger it uses yet. As before.
    assert groups() == [[MERCEDES], [TESLA]]
    assert planner.week_charger(mercedes) is None
    # Found at the Carport in its last plug-ins: it shares the Carport with the Tesla.
    mercedes.found_at = [CARPORT, CARPORT]
    assert planner.week_charger(mercedes) == CARPORT
    assert groups() == [sorted([MERCEDES, TESLA])]
    notify.calls.clear()
    await insight._async_decide(now, tell=True)
    # The Tesla is in the charger: no reminder to take the cable from it; the evening asks about the swap.
    assert not planner.plug_needed(mercedes, now)
    asked = [call for call in notify.calls if (call.get("data") or {}).get("actions")]
    assert asked
    assert [action["action"] for action in asked[-1]["data"]["actions"]] == [
        f"EV_PLANNER_SWAP_NIGHT_{MERCEDES}",
        f"EV_PLANNER_KEEP_NIGHT_{TESLA}",
    ]
    # Unanswered, the Tesla keeps the night (rule 2): the Mercedes is not planned in it.
    assert insight._night_kwh(MERCEDES, now) <= 0.5
    # Answered "I'll plug the Mercedes in": the night is the Mercedes'.
    await insight.async_swap_night(MERCEDES, now)
    assert insight._night_kwh(MERCEDES, now) > 0.5
    # Without the week plan steering: a charger of its own, as before (rule 0).
    insight.data.pop("swap", None)
    await planner.async_update_settings({"insight_use": False})
    assert planner.week_charger(mercedes) is None
    assert groups() == [[MERCEDES], [TESLA]]


async def test_steered_a_car_at_another_charger_now_is_planned_at_that_one(hass: HomeAssistant) -> None:
    """The charger it is at now goes first (30/12, 2.5.2bNN): a car found each time that is plugged in at the Garage
    (its own car away) is planned at the Garage, not with the car at the Carport it usually uses."""
    entry = entry_with(
        charger_sub(),
        ConfigSubentryDataWithId(
            data=carport_data(), subentry_id=GARAGE, subentry_type="charger", title="Garage", unique_id=None
        ),
        vehicle_sub(TESLA, "Tesla", tesla_data()),
        vehicle_sub(MERCEDES, "Mercedes", mercedes_data(charger=CHARGER_AUTO)),
    )
    set_tesla(hass, soc=80, cable=True)
    await start(hass, entry)
    planner = entry.runtime_data
    insight = insight_of(entry)
    await planner.async_update_settings({"insight": True, "insight_use": True})
    mercedes = planner.vehicles[MERCEDES]
    mercedes.found_at = [CARPORT, CARPORT, CARPORT]

    def groups() -> list[list[str]]:
        return sorted(sorted(vehicle.vehicle_id for vehicle in group) for group in insight.groups())

    assert groups() == [sorted([MERCEDES, TESLA])]
    mercedes.at_charger = GARAGE
    assert planner.week_charger(mercedes) == GARAGE
    assert groups() == [[MERCEDES], [TESLA]]
    mercedes.at_charger = None
    assert groups() == [sorted([MERCEDES, TESLA])]


async def test_the_household_counts_the_charger_a_car_found_each_time_is_found_at_and_keeps_it(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, hass_storage: dict[str, Any]
) -> None:
    """The household counts the charger the car was found at once for each plug-in, and stores it (30/12, 2.5.2bNN):
    the Tesla, found each time, plugged in with the Carport free, is found there; unplugged and plugged in again, it
    counts twice. Nothing else is changed by it (rule 0)."""
    entry = entry_with(
        charger_sub(),
        vehicle_sub(TESLA, "Tesla", tesla_data(charger=CHARGER_AUTO)),
        vehicle_sub(MERCEDES, "Mercedes", mercedes_data()),
    )
    set_tesla(hass, soc=50, cable=False)
    await start(hass, entry)
    planner = entry.runtime_data
    tesla = planner.vehicles[TESLA]
    moment = now
    for _ in range(2):
        set_tesla(hass, soc=50, cable=True)
        for _minute in range(6):
            moment += timedelta(minutes=1)
            await move(hass, freezer, moment)
        assert tesla.at_charger == CARPORT
        set_tesla(hass, soc=50, cable=False)
        for _minute in range(3):
            moment += timedelta(minutes=1)
            await move(hass, freezer, moment)
        assert tesla.at_charger is None
    assert tesla.found_at == [CARPORT, CARPORT]
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    stored = [
        value["data"]["vehicles"][TESLA]
        for value in hass_storage.values()
        if isinstance(value.get("data"), dict) and TESLA in (value["data"].get("vehicles") or {})
    ]
    assert stored
    assert stored[0]["found_at"] == [CARPORT, CARPORT]
