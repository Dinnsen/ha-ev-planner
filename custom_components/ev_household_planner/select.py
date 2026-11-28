"""Selects for EV Planner: each car's mode, opportunistic charging and trip, and the guest's charger."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    GUEST_CHARGER,
    MODES,
    OPPORTUNISTIC_OPTIONS,
    PRIORITY_OPTIONS,
    SET_MODE,
    SET_OPPORTUNISTIC,
    SET_PRIORITY,
    SET_SOLAR,
    SOLAR_OPTIONS,
    TRIP_ONCE,
)
from .departures import departures as household_departures
from .entity import GuestEntity, VehicleEntity
from .household import EVPlannerConfigEntry, Household

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class PlannerSelectDescription(SelectEntityDescription):
    setting: str


VEHICLE_SELECTS: tuple[PlannerSelectDescription, ...] = (
    PlannerSelectDescription(key="mode", setting=SET_MODE, options=MODES),
    PlannerSelectDescription(
        key="opportunistic",
        setting=SET_OPPORTUNISTIC,
        options=OPPORTUNISTIC_OPTIONS,
        entity_category=EntityCategory.CONFIG,
    ),
    PlannerSelectDescription(
        key="priority",
        setting=SET_PRIORITY,
        options=PRIORITY_OPTIONS,
        entity_category=EntityCategory.CONFIG,
    ),
)


# Only with a grid power sensor in the options.
SOLAR_SELECT = PlannerSelectDescription(key="solar", setting=SET_SOLAR, options=SOLAR_OPTIONS)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EVPlannerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    household = entry.runtime_data
    descriptions = VEHICLE_SELECTS + (
        (SOLAR_SELECT,) if any(solar.active for solar in household.solars.values()) else ()
    )
    for vehicle_id in household.vehicles:
        async_add_entities(
            [
                *(VehicleSelect(household, vehicle_id, description) for description in descriptions),
                TripSelect(household, vehicle_id),
            ],
            config_subentry_id=vehicle_id,
        )
    if len(household.chargers) > 1:
        async_add_entities([GuestChargerSelect(household)])


class VehicleSelect(VehicleEntity, SelectEntity):
    entity_description: PlannerSelectDescription

    def __init__(self, household: Household, vehicle_id: str, description: PlannerSelectDescription) -> None:
        super().__init__(household, vehicle_id, description.key)
        self.entity_description = description

    @property
    def current_option(self) -> str | None:
        value = self.vehicle.settings.get(self.entity_description.setting)
        return str(value) if value in self.options else None

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_vehicle(self.vehicle_id, {self.entity_description.setting: option})


# The trip select's option for no trip: the car goes by its week plan.
TRIP_NONE = "none"


class TripSelect(VehicleEntity, SelectEntity):
    """The trip the car is set to, as the dropdown under Charging on its page (2.5.0b108, the tester's wish).

    One option for each of the household's departures (its name when it has one of its own), and "none" for the
    week plan. Choosing one does what choosing it in the panel does (``Household.async_set_trip``); the holiday
    needs its day home, as in the panel, and is set with the ``set_trip`` action and its date.
    """

    def __init__(self, household: Household, vehicle_id: str) -> None:
        super().__init__(household, vehicle_id, "trip")

    def _departures(self) -> list[dict[str, Any]]:
        return household_departures(self.coordinator.settings.get("departures"))

    @staticmethod
    def _option(departure: dict[str, Any]) -> str:
        return str(departure.get("name") or departure["id"])

    def _kind(self) -> str | None:
        """The trip set (a one-off departure moved in the week plan is not one of the list: the panel shows the
        week plan for it too)."""
        trip = self.vehicle.trip
        kind = trip.get("kind") if trip else None
        return str(kind) if kind and kind != TRIP_ONCE else None

    @property
    def options(self) -> list[str]:
        out = [TRIP_NONE]
        for departure in self._departures():
            if (option := self._option(departure)) not in out:
                out.append(option)
        # A trip whose departure was removed, or set by an action with a kind the list does not have.
        if (current := self.current_option) is not None and current not in out:
            out.append(current)
        return out

    @property
    def current_option(self) -> str | None:
        kind = self._kind()
        if kind is None:
            return TRIP_NONE
        found = next((item for item in self._departures() if item["id"] == kind), None)
        return self._option(found) if found is not None else kind

    async def async_select_option(self, option: str) -> None:
        if option == self.current_option:
            return  # as in the panel: the trip that is set is kept, with its day and target
        kind = None
        if option != TRIP_NONE:
            departures = self._departures()
            found = next((item for item in departures if item["id"] == option and not item.get("name")), None)
            found = found or next((item for item in departures if self._option(item) == option), None)
            kind = found["id"] if found is not None else option
        await self.coordinator.async_set_trip(self.vehicle_id, kind)


class GuestChargerSelect(GuestEntity, SelectEntity):
    """Which charger the guest uses, when there are several."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, household: Household) -> None:
        super().__init__(household, "guest_charger")

    @property
    def options(self) -> list[str]:
        return [charger.name for charger in self.coordinator.chargers.values()]

    @property
    def current_option(self) -> str | None:
        charger = self.guest.charger
        return charger.name if charger else None

    async def async_select_option(self, option: str) -> None:
        for charger_id, charger in self.coordinator.chargers.items():
            if charger.name == option:
                await self.guest.async_set_input(GUEST_CHARGER, charger_id)
                return
