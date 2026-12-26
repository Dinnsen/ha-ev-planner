"""A car set to one charger, plugged in at another at the same place (2.5.2b35, Frank EVP-UXAM).

Frank got a second Zaptec; both cars were still set to the first ("Garagelader"). The Elroq was plugged in at the new
one ("Gavllader"): EV Planner steered the empty Garagelader and left the Gavllader alone. EV Planner now says so on
Forside and in "Test opsætning", with "Find selv" as the one-tap fix, and steers the right charger after it.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentry, ConfigSubentryDataWithId
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ev_household_planner.selftest import check_chargers

from .conftest import (
    CABLE,
    CARPORT,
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

GABLE = "gable_id"
CARPORT_CAR = "binary_sensor.carport_car"
GABLE_CAR = "binary_sensor.gable_car"
GABLE_SWITCH = "switch.gable"


async def _two_chargers(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, charger: str
) -> MockConfigEntry:
    set_prices(hass, now, NIGHT)
    set_tesla(hass, cable=False)
    for entity in (CARPORT_CAR, GABLE_CAR):
        hass.states.async_set(entity, "off")
    hass.states.async_set("switch.carport", "on")
    hass.states.async_set(GABLE_SWITCH, "on")
    entry = entry_with(
        charger_sub(carport_data(connected_entity=CARPORT_CAR, switch_entity="switch.carport")),
        ConfigSubentryDataWithId(
            data=carport_data(connected_entity=GABLE_CAR, switch_entity=GABLE_SWITCH),
            subentry_id=GABLE,
            subentry_type="charger",
            title="Gavl",
            unique_id=None,
        ),
        vehicle_sub(TESLA, "Tesla", tesla_data(control="charger", control_entity=None, charger=charger)),
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await settle(hass, freezer)
    return entry


async def _plug_in_at_the_gable(hass: HomeAssistant, freezer: FrozenDateTimeFactory, car_first: bool) -> None:
    first, second = (CABLE, GABLE_CAR) if car_first else (GABLE_CAR, CABLE)
    hass.states.async_set(first, "on")
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=4))  # the car's cloud, a few minutes late
    hass.states.async_set(second, "on")
    await settle(hass, freezer)
    # Shown once it has stood ten minutes: a charger that reports late has caught up by then.
    await move(hass, freezer, dt_util.now() + timedelta(minutes=11))


async def test_set_to_the_carport_and_plugged_in_at_the_gable_says_so_and_find_it_fixes_it(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await _two_chargers(hass, now, freezer, CARPORT)
    household = entry.runtime_data
    await _plug_in_at_the_gable(hass, freezer, car_first=True)
    finding_id = f"fixed_charger:{TESLA}"
    found = [item for item in household.checks.shown() if item["id"] == finding_id]
    assert found, household.checks.shown()
    assert found[0]["vars"] == {"car": "Tesla", "charger": "Carport", "other": "Gavl"}
    assert found[0]["fix"] == {"kind": "car_setup", "changes": {"charger": "auto"}}
    row = next(row for row in check_chargers(household, dt_util.now()) if row["key"] == "fixed_charger")
    assert row["state"] == "warn" and row["vars"]["finding"] == finding_id
    noted = [e for e in household.events.since(now) if e["kind"] == "wrong_charger"]
    assert noted and noted[0]["other"] == "Gavl" and noted[0]["charger"] == "Carport"
    # As set, the plans still steer the Carport: nothing changes until the person taps.
    assert household.vehicles[TESLA].charger_id == CARPORT

    assert await household.checks.async_fix(finding_id) is True
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    assert entry.subentries[TESLA].data["charger"] == "auto"
    assert entry.subentries[TESLA].data["soc_entity"], "nothing else changed"
    # Plugged in again at the Gable, it is found there, and only the Gable is steered.
    hass.states.async_set(CABLE, "off")
    hass.states.async_set(GABLE_CAR, "off")
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=10))
    switches.calls.clear()
    await _plug_in_at_the_gable(hass, freezer, car_first=False)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert household.vehicles[TESLA].charger_id == GABLE
    assert not [item for item in household.checks.shown() if item["key"] == "fixed_charger"]
    assert hass.states.get("sensor.gavl_connected_car").state == "Tesla"
    assert hass.states.get("sensor.carport_connected_car").state == "none"
    assert all(entity != "switch.carport" for _service, entity in switches.calls)


async def test_the_charger_reporting_first_is_found_as_well(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await _two_chargers(hass, now, freezer, CARPORT)
    await _plug_in_at_the_gable(hass, freezer, car_first=False)
    assert [item for item in entry.runtime_data.checks.shown() if item["key"] == "fixed_charger"]


async def test_no_finding_without_clear_evidence(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await _two_chargers(hass, now, freezer, CARPORT)
    household = entry.runtime_data
    # At its own charger: no finding.
    hass.states.async_set(CABLE, "on")
    hass.states.async_set(CARPORT_CAR, "on")
    await settle(hass, freezer)
    assert not [item for item in household.checks.shown() if item["key"] == "fixed_charger"]
    # Another car at the Gable an hour later: not this one.
    await move(hass, freezer, dt_util.now() + timedelta(hours=1))
    hass.states.async_set(GABLE_CAR, "on")
    await settle(hass, freezer)
    assert not [item for item in household.checks.shown() if item["key"] == "fixed_charger"]
    assert household.vehicles[TESLA].wrong_charger is None


async def test_its_own_charger_without_a_plug_sensor_is_no_evidence(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await _two_chargers(hass, now, freezer, CARPORT)
    household = entry.runtime_data
    household.chargers[CARPORT].connected = None  # it cannot say
    await _plug_in_at_the_gable(hass, freezer, car_first=True)
    assert household.vehicles[TESLA].wrong_charger is None


async def test_found_each_time_from_the_start_it_is_at_the_gable(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await _two_chargers(hass, now, freezer, "auto")
    household = entry.runtime_data
    switches.calls.clear()
    await _plug_in_at_the_gable(hass, freezer, car_first=True)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert household.vehicles[TESLA].charger_id == GABLE
    assert hass.states.get("sensor.gavl_connected_car").state == "Tesla"
    assert all(entity != "switch.carport" for _service, entity in switches.calls)
    assert not [item for item in household.checks.shown() if item["key"] == "fixed_charger"]


async def test_not_while_its_own_charger_reports_late(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """Someone else at the Gable; the Tesla at its own Carport, the car's cloud a minute before the charger."""
    entry = await _two_chargers(hass, now, freezer, CARPORT)
    household = entry.runtime_data
    hass.states.async_set(GABLE_CAR, "on")
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=5))
    hass.states.async_set(CABLE, "on")
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    hass.states.async_set(CARPORT_CAR, "on")
    await settle(hass, freezer)
    for _minute in range(15):
        await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
        assert not [item for item in household.checks.shown() if item["key"] == "fixed_charger"]
    assert household.vehicles[TESLA].wrong_charger is None


async def test_gone_when_the_car_is_unplugged(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    entry = await _two_chargers(hass, now, freezer, CARPORT)
    household = entry.runtime_data
    await _plug_in_at_the_gable(hass, freezer, car_first=True)
    assert [item for item in household.checks.shown() if item["key"] == "fixed_charger"]
    hass.states.async_set(CABLE, "off")
    hass.states.async_set(GABLE_CAR, "off")
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(hours=2))
    assert not [item for item in household.checks.shown() if item["key"] == "fixed_charger"]


async def test_not_when_another_car_of_the_household_has_that_charger(
    hass: HomeAssistant, now: datetime, freezer: FrozenDateTimeFactory, switches: SwitchCalls
) -> None:
    """Two cars, each set to its own charger, home within minutes of each other: neither is at the wrong one."""
    entry = await _two_chargers(hass, now, freezer, CARPORT)
    hass.states.async_set("binary_sensor.other_cable", "off")
    subentry = ConfigSubentryDataWithId(
        data=tesla_data(
            control="charger",
            control_entity=None,
            charger=GABLE,
            soc_entity="sensor.other_battery",
            connected_entity="binary_sensor.other_cable",
            charging_entity="binary_sensor.other_charging",
            target_entity=None,
        ),
        subentry_id="other_id",
        subentry_type="vehicle",
        title="Other",
        unique_id=None,
    )
    hass.states.async_set("sensor.other_battery", "50", {"unit_of_measurement": "%"})
    hass.config_entries.async_add_subentry(entry, ConfigSubentry(**subentry))
    await hass.async_block_till_done()
    await settle(hass, freezer)
    household = entry.runtime_data
    hass.states.async_set("binary_sensor.other_cable", "on")
    hass.states.async_set(GABLE_CAR, "on")
    await settle(hass, freezer)
    await move(hass, freezer, dt_util.now() + timedelta(minutes=3))
    hass.states.async_set(CABLE, "on")  # the Tesla's cloud first; its Carport reports late
    await settle(hass, freezer)
    for _minute in range(12):
        await move(hass, freezer, dt_util.now() + timedelta(minutes=1))
    assert not [item for item in household.checks.shown() if item["key"] == "fixed_charger"]
